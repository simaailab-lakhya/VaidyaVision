from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from backend.auth import (
    authenticate_databricks_user,
    authenticate_user,
    create_access_token,
    get_current_user,
    get_doctor_profile,
    require_doctor,
    require_patient,
    sync_databricks_user,
)
from backend.database import (
    AIChat,
    Case,
    DISCLAIMER,
    Doctor,
    DoctorConsultation,
    PreScreeningQuery,
    User,
    get_case_for_patient,
    get_db,
    init_db,
    serialize_case,
    serialize_pre_screening,
)
from backend.schemas import (
    AIChatRequest,
    AuthResponse,
    DoctorAcceptPayload,
    DoctorChatSendPayload,
    DoctorClosePayload,
    DoctorReplyPayload,
    DoctorRequestPayload,
    LoginRequest,
    PredictResponse,
    PreScreeningRequest,
    SignupRequest,
)
from backend.services.ai_chatbot_service import answer_ai_question
from backend.services.base_service import infer_risk_level
from backend.services.doctor_consultation_service import (
    accept_consultation,
    close_consultation,
    get_chat_thread,
    get_doctor_case,
    list_patient_consultations,
    list_pending_cases,
    request_doctor_review,
    send_doctor_chat_message,
    submit_doctor_reply,
)
from backend.services.evidence_fusion_service import create_evidence
from backend.services.modality_classifier_service import ModalityClassifierService
from backend.services.model_router import get_router
from backend.services.pre_screening_service import run_pre_screening
from backend.services.vlm_service import explain_with_vlm
from backend.services.databricks_service import databricks_service


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BACKEND_DIR / "uploads"
RESULTS_DIR = BACKEND_DIR / "results"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(REPO_ROOT / ".env")

SUPPORTED_MODALITIES = {"ct", "ecg", "mri", "skin", "xray"}

app = FastAPI(title="Medical AI Screening + Doctor Consultation Platform", version="3.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

modality_classifier: ModalityClassifierService | None = None
init_db()


@app.on_event("startup")
def startup() -> None:
    global modality_classifier
    init_db()
    modality_classifier = ModalityClassifierService(REPO_ROOT)
    get_router(REPO_ROOT)


def _classifier() -> ModalityClassifierService:
    global modality_classifier
    if modality_classifier is None:
        modality_classifier = ModalityClassifierService(REPO_ROOT)
    return modality_classifier


def _threshold() -> float:
    try:
        return float(os.getenv("MODALITY_CONFIDENCE_THRESHOLD", "0.75"))
    except ValueError:
        return 0.75


def _user_payload(user: User, db: Session) -> dict:
    payload = {"id": user.id, "name": user.name, "email": user.email, "role": user.role}
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        payload["doctor_profile"] = {
            "id": doctor.id,
            "specialization": doctor.specialization,
            "availability_status": doctor.availability_status,
            "license_number": doctor.license_number,
            "experience": doctor.experience,
        } if doctor else None
    return payload


def _login_identifier(payload: LoginRequest) -> str:
    value = payload.identifier or ""
    clean = value.strip()
    if not clean:
        raise HTTPException(status_code=422, detail="UserID or DoctorID is required.")
    return clean


def _external_account_id(user: User) -> str:
    marker = "@databricks.local"
    if user.email.endswith(marker) and "-" in user.email:
        return user.email.removesuffix(marker).split("-", 1)[1]
    return user.id


def _save_upload(file: UploadFile) -> tuple[Path, str]:
    suffix = Path(file.filename or "upload.jpg").suffix or ".jpg"
    safe_name = f"{uuid.uuid4().hex}{suffix}"
    image_path = UPLOAD_DIR / safe_name
    with image_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return image_path, safe_name


def _percent(value: float | None) -> str:
    if value is None:
        return "0.0%"
    return f"{float(value) * 100:.1f}%"


def _agent_step(step_id: str, agent: str, status: str, message: str, output: str | None = None) -> dict:
    return {
        "id": step_id,
        "agent": agent,
        "status": status,
        "message": message,
        "output": output,
    }


def _agent_progress(
    *,
    filename: str,
    modality: str | None = None,
    modality_confidence: float | None = None,
    disease_prediction: str | None = None,
    disease_confidence: float | None = None,
    routed_model: str | None = None,
    case_id: str | None = None,
    vlm_ready: bool = False,
    stop_at: str | None = None,
    stop_message: str | None = None,
) -> list[dict]:
    steps = [
        _agent_step("upload", "Upload Agent", "completed", "Image uploaded successfully.", filename),
        _agent_step("preprocess", "Preprocessing Agent", "completed", "Image validated for the AI pipeline.", "Image ready for model preprocessing"),
        _agent_step(
            "modality",
            "Modality Classification Agent",
            "completed" if modality else "waiting",
            "Detected medical image type." if modality else "Waiting for image classification.",
            f"{modality}, confidence {_percent(modality_confidence)}" if modality else None,
        ),
        _agent_step(
            "router",
            "Model Router Agent",
            "completed" if routed_model else "waiting",
            f"Image routed to {routed_model} disease model." if routed_model else "Waiting for modality result.",
            f"models/{routed_model}" if routed_model else None,
        ),
        _agent_step(
            "disease",
            "Disease Detection Agent",
            "completed" if disease_prediction else "waiting",
            "Disease model prediction completed." if disease_prediction else "Waiting for routed disease model.",
            f"{disease_prediction}, confidence {_percent(disease_confidence)}" if disease_prediction else None,
        ),
        _agent_step(
            "fusion",
            "Evidence Fusion Agent",
            "completed" if disease_prediction else "waiting",
            "Evidence JSON created." if disease_prediction else "Waiting for model outputs.",
            "modality + disease + symptoms + report" if disease_prediction else None,
        ),
        _agent_step(
            "vlm",
            "Medical VLM Agent",
            "completed" if vlm_ready else "waiting",
            "Gemini 2.5 Flash generated medical explanation." if vlm_ready else "Waiting for evidence JSON.",
            "AI explanation ready" if vlm_ready else None,
        ),
        _agent_step(
            "result",
            "Result Generation Agent",
            "completed" if case_id else "waiting",
            "Case saved and result generated." if case_id else "Waiting for final result.",
            f"Case ID: {case_id}" if case_id else None,
        ),
    ]
    if stop_at:
        found = False
        for step in steps:
            if step["id"] == stop_at:
                step["status"] = "failed"
                step["message"] = stop_message or step["message"]
                found = True
                continue
            if found:
                step["status"] = "waiting"
                step["message"] = "Stopped before this agent."
                step["output"] = None
    return steps


@app.post("/auth/signup", response_model=AuthResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> dict:
    if payload.role != "patient":
        raise HTTPException(status_code=403, detail="Doctor registration is disabled.")
    account_id = payload.email.strip().lower()
    if not account_id:
        raise HTTPException(status_code=422, detail="UserID/email is required.")
    if databricks_service.enabled:
        try:
            record = databricks_service.create_patient(
                patient_id=account_id,
                name=payload.name.strip(),
                password=payload.password,
            )
            # Patient profile fields are accepted by the API but not written until these columns exist:
            # payload.age -> patient.Age
            # payload.gender -> patient.Gender
            # payload.height -> patient.Height
            # payload.weight -> patient.Weight
            user = sync_databricks_user(db, payload.role, record, payload.password)
            return {"access_token": create_access_token(user), "user": _user_payload(user, db)}
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Databricks signup failed: {exc}") from exc
    raise HTTPException(status_code=503, detail="Databricks is not configured. Registration requires the patient table.")


@app.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    identifier = _login_identifier(payload)
    if databricks_service.enabled:
        try:
            user = authenticate_databricks_user(db, identifier, payload.password, payload.role)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Databricks login failed: {exc}") from exc
    else:
        user = authenticate_user(db, identifier, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    return {"access_token": create_access_token(user), "user": _user_payload(user, db)}


@app.get("/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return _user_payload(user, db)


@app.get("/health")
def health() -> dict:
    router = get_router(REPO_ROOT)
    return {
        "status": "ok",
        "vlm_provider": os.getenv("VLM_PROVIDER", "gemini"),
        "gemini_model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "modality_classifier": _classifier().health(),
        "disease_models": router.health(),
        "databricks": databricks_service.health(),
        "disclaimer": DISCLAIMER,
    }


@app.get("/databricks/test")
def databricks_test() -> dict:
    if not databricks_service.enabled:
        raise HTTPException(status_code=503, detail="Databricks is not configured.")
    try:
        patient_count = databricks_service.execute(
            f"SELECT count(*) AS count FROM {databricks_service.table(databricks_service.patient_table)}"
        )[0]["count"]
        doctor_count = databricks_service.execute(
            f"SELECT count(*) AS count FROM {databricks_service.table(databricks_service.doctor_table)}"
        )[0]["count"]
        chat_count = databricks_service.execute(
            f"SELECT count(*) AS count FROM {databricks_service.table(databricks_service.chat_table)}"
        )[0]["count"]
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Databricks test failed: {exc}") from exc
    return {
        "status": "ok",
        "patient_rows": patient_count,
        "doctor_rows": doctor_count,
        "chat_rows": chat_count,
    }


@app.post("/predict", response_model=PredictResponse)
async def predict(
    file: Annotated[UploadFile, File()],
    symptoms: Annotated[str | None, Form()] = None,
    report_text: Annotated[str | None, Form()] = None,
    manual_modality: Annotated[str | None, Form()] = None,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
) -> dict:
    image_path, safe_name = _save_upload(file)
    modality_result = _classifier().predict(str(image_path))
    detected_modality = str(modality_result.get("modality", "other")).lower()
    modality_confidence = float(modality_result.get("confidence", 0.0))

    if detected_modality == "other" and not manual_modality:
        return {
            "case_id": None,
            "modality": "other",
            "modality_confidence": modality_confidence,
            "disease_prediction": None,
            "disease_confidence": None,
            "top_disease_classes": [],
            "risk_level": None,
            "vlm_explanation": "This image does not look like a supported medical image.",
            "disclaimer": DISCLAIMER,
            "requires_manual_verification": False,
            "message": "This image does not look like a supported medical image.",
            "agent_progress": _agent_progress(
                filename=safe_name,
                modality=detected_modality,
                modality_confidence=modality_confidence,
                stop_at="router",
                stop_message="Stopped because the classifier detected an unsupported image type.",
            ),
        }

    if modality_confidence < _threshold() and not manual_modality:
        return {
            "case_id": None,
            "modality": detected_modality,
            "modality_confidence": modality_confidence,
            "disease_prediction": None,
            "disease_confidence": None,
            "top_disease_classes": [],
            "risk_level": None,
            "vlm_explanation": "The image type confidence is low. Please manually verify the image type before disease analysis.",
            "disclaimer": DISCLAIMER,
            "requires_manual_verification": True,
            "message": "Manual image type verification is required.",
            "agent_progress": _agent_progress(
                filename=safe_name,
                modality=detected_modality,
                modality_confidence=modality_confidence,
                stop_at="router",
                stop_message="Stopped until the patient manually verifies the image type.",
            ),
        }

    routed_modality = (manual_modality or detected_modality).lower()
    if routed_modality not in SUPPORTED_MODALITIES:
        raise HTTPException(status_code=400, detail="Unsupported manual modality selected.")
    if manual_modality:
        modality_result = {**modality_result, "modality": routed_modality, "manual_override_used": True}

    disease_result = get_router(REPO_ROOT).predict(str(image_path), routed_modality)
    disease_prediction = disease_result.get("prediction", "Model unavailable")
    disease_confidence = float(disease_result.get("confidence", 0.0))
    risk_level = infer_risk_level(str(disease_prediction), disease_confidence)
    disease_result["risk_level"] = risk_level

    evidence = create_evidence(
        modality_result=modality_result,
        disease_result=disease_result,
        image_path=str(image_path),
        symptoms=symptoms,
        report_text=report_text,
        manual_modality=manual_modality,
    )
    evidence["risk_level"] = risk_level
    vlm_explanation = explain_with_vlm(evidence, str(image_path))
    case = Case(
        patient_id=patient.id,
        image_path=f"/uploads/{safe_name}",
        symptoms=symptoms or "",
        report_text=report_text or "",
        modality=routed_modality,
        modality_confidence=modality_confidence,
        disease_prediction=str(disease_prediction),
        disease_confidence=disease_confidence,
        risk_level=risk_level,
        evidence_json=json.dumps(evidence),
        vlm_explanation=vlm_explanation,
        status="open",
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    if databricks_service.enabled:
        try:
            databricks_service.create_chat_session(
                session_id=case.id,
                patient_id=_external_account_id(patient),
                history={
                    "events": [
                        {
                            "type": "analysis_created",
                            "modality": case.modality,
                            "disease_prediction": case.disease_prediction,
                            "risk_level": case.risk_level,
                            "created_at": case.created_at.isoformat(),
                        }
                    ]
                },
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Databricks session update failed: {exc}") from exc
    return {
        "case_id": case.id,
        "modality": case.modality,
        "modality_confidence": case.modality_confidence,
        "disease_prediction": case.disease_prediction,
        "disease_confidence": case.disease_confidence,
        "top_disease_classes": disease_result.get("top_classes", []),
        "risk_level": case.risk_level,
        "vlm_explanation": case.vlm_explanation,
        "disclaimer": DISCLAIMER,
        "requires_manual_verification": False,
        "message": disease_result.get("warning"),
        "agent_progress": _agent_progress(
            filename=safe_name,
            modality=case.modality,
            modality_confidence=case.modality_confidence,
            disease_prediction=case.disease_prediction,
            disease_confidence=case.disease_confidence,
            routed_model=routed_modality,
            case_id=case.id,
            vlm_ready=True,
        ),
    }


@app.post("/ai-chat")
def ai_chat(payload: AIChatRequest, db: Session = Depends(get_db), patient: User = Depends(require_patient)) -> dict:
    case = get_case_for_patient(db, payload.case_id, patient.id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return answer_ai_question(db, case, patient.id, payload.question)


@app.post("/pre-screening-query")
def pre_screening_query(
    payload: PreScreeningRequest,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
) -> dict:
    response = run_pre_screening(
        query=payload.query,
        age=payload.age or "",
        gender=payload.gender or "",
        duration=payload.duration or "",
    )
    item = PreScreeningQuery(
        patient_id=patient.id,
        query=payload.query,
        age=payload.age or "",
        gender=payload.gender or "",
        duration=payload.duration or "",
        supported=1 if response.get("supported") else 0,
        matched_category=response.get("matched_category", "out_of_scope"),
        suggested_test=response.get("suggested_test", ""),
        suggested_specialist=response.get("suggested_specialist", ""),
        response_json=json.dumps(response),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return response


@app.post("/chat")
def legacy_chat(payload: AIChatRequest, db: Session = Depends(get_db), patient: User = Depends(require_patient)) -> dict:
    return ai_chat(payload, db, patient)


@app.post("/doctor/request")
def doctor_request(
    payload: DoctorRequestPayload,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
) -> dict:
    case = get_case_for_patient(db, payload.case_id, patient.id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    message = payload.message or payload.question or ""
    return request_doctor_review(db, case, patient.id, message)


@app.post("/doctor/accept")
def doctor_accept(
    payload: DoctorAcceptPayload,
    db: Session = Depends(get_db),
    doctor_user: User = Depends(require_doctor),
) -> dict:
    doctor = get_doctor_profile(db, doctor_user)
    return accept_consultation(db, doctor, payload.consultation_id)


@app.post("/doctor/chat/send")
def doctor_chat_send(
    payload: DoctorChatSendPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    doctor = get_doctor_profile(db, user) if user.role == "doctor" else None
    return send_doctor_chat_message(db, payload.consultation_id, user, doctor, payload.message)


@app.get("/doctor/chat/{consultation_id}")
def doctor_chat_thread(
    consultation_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    doctor = get_doctor_profile(db, user) if user.role == "doctor" else None
    return get_chat_thread(db, consultation_id, user, doctor)


@app.post("/doctor/close")
def doctor_close(
    payload: DoctorClosePayload,
    db: Session = Depends(get_db),
    doctor_user: User = Depends(require_doctor),
) -> dict:
    doctor = get_doctor_profile(db, doctor_user)
    return close_consultation(db, doctor, payload.consultation_id)


@app.get("/doctor/pending-consultations")
def doctor_pending_consultations(db: Session = Depends(get_db), doctor_user: User = Depends(require_doctor)) -> dict:
    return {"consultations": list_pending_cases(db)}


@app.get("/doctor/pending-cases")
def doctor_pending(db: Session = Depends(get_db), doctor_user: User = Depends(require_doctor)) -> dict:
    return doctor_pending_consultations(db, doctor_user)


@app.get("/doctor/case/{case_id}")
def doctor_case(case_id: str, db: Session = Depends(get_db), doctor_user: User = Depends(require_doctor)) -> dict:
    return get_doctor_case(db, case_id)


@app.post("/doctor/reply")
def doctor_reply(
    payload: DoctorReplyPayload,
    db: Session = Depends(get_db),
    doctor_user: User = Depends(require_doctor),
) -> dict:
    doctor = get_doctor_profile(db, doctor_user)
    return submit_doctor_reply(db, doctor, payload.consultation_id, payload.reply, payload.close_case)


@app.get("/patient/consultations")
def patient_consultations(db: Session = Depends(get_db), patient: User = Depends(require_patient)) -> dict:
    return {"consultations": list_patient_consultations(db, patient.id)}


@app.get("/patient/cases")
def patient_cases(db: Session = Depends(get_db), patient: User = Depends(require_patient)) -> dict:
    cases = db.query(Case).filter(Case.patient_id == patient.id).order_by(Case.created_at.desc()).all()
    pre_screenings = (
        db.query(PreScreeningQuery)
        .filter(PreScreeningQuery.patient_id == patient.id)
        .order_by(PreScreeningQuery.created_at.desc())
        .all()
    )
    consultations = (
        list_patient_consultations(db, patient.id)
    )
    return {
        "cases": [serialize_case(case, include_evidence=False) for case in cases],
        "pre_screening_queries": [serialize_pre_screening(item) for item in pre_screenings],
        "doctor_replies": consultations,
        "disclaimer": DISCLAIMER,
    }


@app.get("/patient/case/{case_id}")
def patient_case(case_id: str, db: Session = Depends(get_db), patient: User = Depends(require_patient)) -> dict:
    case = get_case_for_patient(db, case_id, patient.id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    data = serialize_case(case)
    data["ai_chats"] = [
        {
            "id": chat.id,
            "question": chat.question,
            "answer": chat.answer,
            "created_at": chat.created_at.isoformat(),
            "source": "AI Assistant",
        }
        for chat in db.query(AIChat).filter(AIChat.case_id == case.id).order_by(AIChat.created_at.asc()).all()
    ]
    data["doctor_consultations"] = [
        get_chat_thread(db, item.id, patient, None)
        for item in db.query(DoctorConsultation).filter(DoctorConsultation.case_id == case.id).order_by(DoctorConsultation.created_at.asc()).all()
    ]
    return data


@app.get("/cases")
def legacy_cases(db: Session = Depends(get_db), patient: User = Depends(require_patient)) -> dict:
    return patient_cases(db, patient)
