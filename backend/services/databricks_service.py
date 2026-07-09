from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def _clean_host(value: str) -> str:
    return value.rstrip("/")


def _sql(value: Any) -> str:
    if value is None:
        return "NULL"
    return "'" + str(value).replace("'", "''") + "'"


def _identifier(value: str) -> str:
    return "`" + value.replace("`", "``") + "`"


class DatabricksService:
    def __init__(self) -> None:
        self.host = _clean_host(os.getenv("DATABRICKS_HOST", ""))
        self.token = os.getenv("DATABRICKS_TOKEN", "")
        self.warehouse_id = os.getenv("DATABRICKS_WAREHOUSE_ID", "")
        self.catalog = os.getenv("DATABRICKS_CATALOG", "vaidyavision")
        self.schema = os.getenv("DATABRICKS_SCHEMA", "vaidyavision")
        self.patient_table = os.getenv("DATABRICKS_PATIENT_TABLE", "patient")
        self.doctor_table = os.getenv("DATABRICKS_DOCTOR_TABLE", "doctor")
        self.chat_table = os.getenv("DATABRICKS_CHAT_TABLE", "chat")
        self.patient_current_session_col = os.getenv("DATABRICKS_PATIENT_CURRENT_SESSION_COLUMN", "Current SessionID")
        self.patient_past_session_col = os.getenv("DATABRICKS_PATIENT_PAST_SESSION_COLUMN", "Past SessionID")
        self.chat_session_col = os.getenv("DATABRICKS_CHAT_SESSION_COLUMN", "Session ID")

    @property
    def enabled(self) -> bool:
        return bool(self.host and self.token and self.warehouse_id)

    def table(self, name: str) -> str:
        return ".".join(_identifier(part) for part in [self.catalog, self.schema, name])

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def _statement_result(self, statement_id: str) -> dict[str, Any]:
        response = requests.get(
            f"{self.host}/api/2.0/sql/statements/{statement_id}",
            headers=self._headers(),
            timeout=45,
        )
        response.raise_for_status()
        return response.json()

    def _wait_for_result(self, payload: dict[str, Any]) -> dict[str, Any]:
        statement_id = payload.get("statement_id")
        state = payload.get("status", {}).get("state")
        if state == "SUCCEEDED":
            return payload
        if state in {"FAILED", "CANCELED", "CLOSED"}:
            error = payload.get("status", {}).get("error", {})
            raise RuntimeError(error.get("message") or f"Databricks statement {state.lower()}.")
        if not statement_id:
            return payload
        for _ in range(12):
            payload = self._statement_result(statement_id)
            state = payload.get("status", {}).get("state")
            if state == "SUCCEEDED":
                return payload
            if state in {"FAILED", "CANCELED", "CLOSED"}:
                error = payload.get("status", {}).get("error", {})
                raise RuntimeError(error.get("message") or f"Databricks statement {state.lower()}.")
        raise RuntimeError("Databricks statement did not complete within the timeout.")

    def execute(self, statement: str) -> list[dict[str, Any]]:
        if not self.enabled:
            raise RuntimeError("Databricks is not configured.")
        response = requests.post(
            f"{self.host}/api/2.0/sql/statements",
            headers=self._headers(),
            json={
                "warehouse_id": self.warehouse_id,
                "statement": statement,
                "wait_timeout": "30s",
                "disposition": "INLINE",
            },
            timeout=45,
        )
        response.raise_for_status()
        payload = self._wait_for_result(response.json())
        columns = [item["name"] for item in payload.get("manifest", {}).get("schema", {}).get("columns", [])]
        rows = payload.get("result", {}).get("data_array", []) or []
        return [dict(zip(columns, row)) for row in rows]

    def health(self) -> dict[str, Any]:
        return {
            "configured": self.enabled,
            "host": self.host if self.host else None,
            "warehouse_id": self.warehouse_id if self.warehouse_id else None,
            "catalog": self.catalog,
            "schema": self.schema,
            "patient_current_session_column": self.patient_current_session_col,
            "patient_past_session_column": self.patient_past_session_col,
            "chat_session_column": self.chat_session_col,
        }

    def find_patient(self, identifier: str) -> dict[str, Any] | None:
        value = identifier.strip()
        rows = self.execute(
            f"SELECT * FROM {self.table(self.patient_table)} "
            f"WHERE lower(CAST(PatientID AS STRING)) = lower({_sql(value)}) LIMIT 1"
        )
        return rows[0] if rows else None

    def find_doctor(self, identifier: str) -> dict[str, Any] | None:
        value = identifier.strip()
        rows = self.execute(
            f"SELECT * FROM {self.table(self.doctor_table)} "
            f"WHERE lower(CAST(DoctorID AS STRING)) = lower({_sql(value)}) LIMIT 1"
        )
        return rows[0] if rows else None

    def create_patient(self, patient_id: str, name: str, password: str) -> dict[str, Any]:
        existing = self.find_patient(patient_id)
        if existing:
            raise ValueError("UserID already registered.")
        self.execute(
            f"INSERT INTO {self.table(self.patient_table)} "
            f"(PatientID, Name, Password, {_identifier(self.patient_current_session_col)}, {_identifier(self.patient_past_session_col)}) "
            f"VALUES ({_sql(patient_id)}, {_sql(name)}, {_sql(password)}, {_sql('')}, {_sql('[]')})"
        )
        # Future patient profile columns can be added here when they exist in Databricks:
        # Age, Gender, Height, Weight
        # Example after schema update:
        # UPDATE patient SET Age = ..., Gender = ..., Height = ..., Weight = ... WHERE PatientID = ...
        return {"PatientID": patient_id, "Name": name, "Password": password, self.patient_current_session_col: "", self.patient_past_session_col: "[]"}

    def create_doctor(
        self,
        doctor_id: str,
        name: str,
        password: str,
        qualification: str,
        specialization: str,
        status: str = "available",
    ) -> dict[str, Any]:
        self.execute(
            f"INSERT INTO {self.table(self.doctor_table)} "
            f"(DoctorID, Name, Qualification, Specialization, Status, "
            f"{_identifier('Active SessionList')}, {_identifier('Queue SessionList')}, password) "
            f"VALUES ({_sql(doctor_id)}, {_sql(name)}, {_sql(qualification)}, {_sql(specialization)}, {_sql(status)}, "
            f"{_sql('[]')}, {_sql('[]')}, {_sql(password)})"
        )
        return {
            "DoctorID": doctor_id,
            "Name": name,
            "Qualification": qualification,
            "Specialization": specialization,
            "Status": status,
            "password": password,
        }

    def create_chat_session(self, session_id: str, patient_id: str, doctor_id: str = "", history: dict[str, Any] | None = None) -> None:
        history_payload = json.dumps(history or {"events": []}, ensure_ascii=True)
        current_rows = self.execute(
            f"SELECT {_identifier(self.patient_current_session_col)}, {_identifier(self.patient_past_session_col)} "
            f"FROM {self.table(self.patient_table)} "
            f"WHERE lower(CAST(PatientID AS STRING)) = lower({_sql(patient_id)}) LIMIT 1"
        )
        past_sessions: list[str] = []
        if current_rows:
            current_session = current_rows[0].get(self.patient_current_session_col) or ""
            past_value = current_rows[0].get(self.patient_past_session_col) or "[]"
            try:
                parsed = json.loads(past_value)
                past_sessions = parsed if isinstance(parsed, list) else []
            except Exception:
                past_sessions = [past_value] if past_value else []
            if current_session and current_session not in past_sessions:
                past_sessions.append(current_session)
        self.execute(
            f"INSERT INTO {self.table(self.chat_table)} ({_identifier(self.chat_session_col)}, {_identifier('User')}, {_identifier('Doctor')}, History) "
            f"VALUES ({_sql(session_id)}, {_sql(patient_id)}, {_sql(doctor_id)}, {_sql(history_payload)})"
        )
        self.execute(
            f"UPDATE {self.table(self.patient_table)} "
            f"SET {_identifier(self.patient_current_session_col)} = {_sql(session_id)}, "
            f"{_identifier(self.patient_past_session_col)} = {_sql(json.dumps(past_sessions, ensure_ascii=True))} "
            f"WHERE lower(CAST(PatientID AS STRING)) = lower({_sql(patient_id)})"
        )

    def append_chat_history(self, session_id: str, event: dict[str, Any]) -> None:
        rows = self.execute(
            f"SELECT History FROM {self.table(self.chat_table)} "
            f"WHERE CAST({_identifier(self.chat_session_col)} AS STRING) = {_sql(session_id)} LIMIT 1"
        )
        history: dict[str, Any] = {"events": []}
        if rows and rows[0].get("History"):
            try:
                history = json.loads(rows[0]["History"])
            except Exception:
                history = {"events": [{"type": "legacy", "value": rows[0]["History"]}]}
        history.setdefault("events", []).append({"created_at": datetime.utcnow().isoformat(), **event})
        self.execute(
            f"UPDATE {self.table(self.chat_table)} "
            f"SET History = {_sql(json.dumps(history, ensure_ascii=True))} "
            f"WHERE CAST({_identifier(self.chat_session_col)} AS STRING) = {_sql(session_id)}"
        )


databricks_service = DatabricksService()
