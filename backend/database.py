from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


DB_PATH = Path(__file__).resolve().parent / "results" / "medical_platform.db"
DISCLAIMER = "This tool is for AI-assisted screening only and not a final diagnosis. Consult a licensed doctor."

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


def new_id() -> str:
    return uuid.uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    doctor_profile: Mapped["Doctor | None"] = relationship(back_populates="user")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), unique=True, nullable=False)
    specialization: Mapped[str] = mapped_column(String, default="General Medicine")
    availability_status: Mapped[str] = mapped_column(String, default="available")
    license_number: Mapped[str] = mapped_column(String, default="")
    experience: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="doctor_profile")


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    patient_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    image_path: Mapped[str] = mapped_column(String, nullable=False)
    symptoms: Mapped[str] = mapped_column(Text, default="")
    report_text: Mapped[str] = mapped_column(Text, default="")
    modality: Mapped[str] = mapped_column(String, nullable=False)
    modality_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    disease_prediction: Mapped[str] = mapped_column(String, nullable=False)
    disease_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    risk_level: Mapped[str] = mapped_column(String, default="Unknown")
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    vlm_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AIChat(Base):
    __tablename__ = "ai_chats"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(String, ForeignKey("cases.id"), nullable=False, index=True)
    patient_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DoctorConsultation(Base):
    __tablename__ = "doctor_consultations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(String, ForeignKey("cases.id"), nullable=False, index=True)
    patient_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    doctor_id: Mapped[str | None] = mapped_column(String, ForeignKey("doctors.id"), nullable=True, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    doctor_reply: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class DoctorChatMessage(Base):
    __tablename__ = "doctor_chat_messages"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    consultation_id: Mapped[str] = mapped_column(String, ForeignKey("doctor_consultations.id"), nullable=False, index=True)
    sender_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    sender_role: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)


class PreScreeningQuery(Base):
    __tablename__ = "pre_screening_queries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    patient_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    age: Mapped[str] = mapped_column(String, default="")
    gender: Mapped[str] = mapped_column(String, default="")
    duration: Mapped[str] = mapped_column(String, default="")
    supported: Mapped[int] = mapped_column(Integer, default=0)
    matched_category: Mapped[str] = mapped_column(String, default="out_of_scope")
    suggested_test: Mapped[str] = mapped_column(String, default="")
    suggested_specialist: Mapped[str] = mapped_column(String, default="")
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(doctor_consultations)")).fetchall()}
        if "accepted_at" not in columns:
            conn.execute(text("ALTER TABLE doctor_consultations ADD COLUMN accepted_at DATETIME"))
        if "closed_at" not in columns:
            conn.execute(text("ALTER TABLE doctor_consultations ADD COLUMN closed_at DATETIME"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def parse_json(value: str) -> dict[str, Any]:
    try:
        return json.loads(value)
    except Exception:
        return {}


def serialize_case(case: Case, include_evidence: bool = True) -> dict[str, Any]:
    evidence = parse_json(case.evidence_json)
    data = {
        "case_id": case.id,
        "id": case.id,
        "patient_id": case.patient_id,
        "image_path": case.image_path,
        "symptoms": case.symptoms,
        "report_text": case.report_text,
        "modality": case.modality,
        "modality_confidence": case.modality_confidence,
        "disease_prediction": case.disease_prediction,
        "disease_confidence": case.disease_confidence,
        "top_disease_classes": evidence.get("top_disease_classes", []),
        "risk_level": case.risk_level,
        "vlm_explanation": case.vlm_explanation,
        "status": case.status,
        "created_at": case.created_at.isoformat(),
        "disclaimer": DISCLAIMER,
    }
    if include_evidence:
        data["evidence"] = evidence
    return data


def serialize_pre_screening(item: PreScreeningQuery) -> dict[str, Any]:
    response = parse_json(item.response_json)
    return {
        "id": item.id,
        "patient_id": item.patient_id,
        "query": item.query,
        "age": item.age,
        "gender": item.gender,
        "duration": item.duration,
        "supported": bool(item.supported),
        "matched_category": item.matched_category,
        "suggested_test": item.suggested_test,
        "suggested_specialist": item.suggested_specialist,
        "response": response,
        "created_at": item.created_at.isoformat(),
    }


def serialize_doctor_message(item: DoctorChatMessage) -> dict[str, Any]:
    return {
        "id": item.id,
        "consultation_id": item.consultation_id,
        "sender_id": item.sender_id,
        "sender_role": item.sender_role,
        "message": item.message,
        "created_at": item.created_at.isoformat(),
        "is_read": bool(item.is_read),
    }


def get_case_for_patient(db: Session, case_id: str, patient_id: str) -> Case | None:
    return db.query(Case).filter(Case.id == case_id, Case.patient_id == patient_id).first()
