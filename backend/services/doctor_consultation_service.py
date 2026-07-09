from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.database import (
    AIChat,
    Case,
    Doctor,
    DoctorChatMessage,
    DoctorConsultation,
    User,
    serialize_case,
    serialize_doctor_message,
)
from backend.services.databricks_service import databricks_service


ACTIVE_STATUSES = ["pending", "accepted", "replied"]


def _active_consultation(db: Session, case_id: str, patient_id: str) -> DoctorConsultation | None:
    return (
        db.query(DoctorConsultation)
        .filter(
            DoctorConsultation.case_id == case_id,
            DoctorConsultation.patient_id == patient_id,
            DoctorConsultation.status != "closed",
        )
        .order_by(DoctorConsultation.created_at.desc())
        .first()
    )


def _first_message(db: Session, consultation_id: str) -> DoctorChatMessage | None:
    return (
        db.query(DoctorChatMessage)
        .filter(DoctorChatMessage.consultation_id == consultation_id)
        .order_by(DoctorChatMessage.created_at.asc())
        .first()
    )


def request_doctor_review(db: Session, case: Case, patient_id: str, message: str) -> dict:
    message = message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message is required.")
    consultation = _active_consultation(db, case.id, patient_id)
    created = False
    if consultation is None:
        consultation = DoctorConsultation(
            case_id=case.id,
            patient_id=patient_id,
            question=message,
            status="pending",
        )
        db.add(consultation)
        db.flush()
        case.status = "doctor_requested"
        created = True
    elif consultation.status == "closed":
        raise HTTPException(status_code=409, detail="Consultation is closed.")
    db.add(
        DoctorChatMessage(
            consultation_id=consultation.id,
            sender_id=patient_id,
            sender_role="patient",
            message=message,
        )
    )
    db.commit()
    db.refresh(consultation)
    if databricks_service.enabled:
        databricks_service.append_chat_history(
            case.id,
            {"type": "doctor_request", "consultation_id": consultation.id, "sender": "patient", "message": message},
        )
    return {
        **serialize_consultation(db, consultation),
        "message": "Doctor consultation request submitted." if created else "Message added to existing doctor consultation thread.",
    }


def list_pending_cases(db: Session) -> list[dict]:
    consultations = (
        db.query(DoctorConsultation)
        .filter(DoctorConsultation.status == "pending")
        .order_by(DoctorConsultation.created_at.desc())
        .all()
    )
    return [serialize_consultation(db, item, include_case=True) for item in consultations]


def list_patient_consultations(db: Session, patient_id: str) -> list[dict]:
    consultations = (
        db.query(DoctorConsultation)
        .filter(DoctorConsultation.patient_id == patient_id)
        .order_by(DoctorConsultation.created_at.desc())
        .all()
    )
    return [serialize_consultation(db, item, include_case=True) for item in consultations]


def accept_consultation(db: Session, doctor: Doctor, consultation_id: str) -> dict:
    consultation = db.query(DoctorConsultation).filter(DoctorConsultation.id == consultation_id).first()
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if consultation.status == "closed":
        raise HTTPException(status_code=409, detail="This consultation is closed.")
    if consultation.doctor_id and consultation.doctor_id != doctor.id:
        raise HTTPException(status_code=409, detail="This consultation is already accepted by another doctor.")
    if consultation.status == "pending":
        consultation.doctor_id = doctor.id
        consultation.status = "accepted"
        consultation.accepted_at = datetime.utcnow()
        db.commit()
        db.refresh(consultation)
    return serialize_consultation(db, consultation, include_case=True)


def send_doctor_chat_message(db: Session, consultation_id: str, user: User, doctor: Doctor | None, message: str) -> dict:
    consultation = db.query(DoctorConsultation).filter(DoctorConsultation.id == consultation_id).first()
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if consultation.status == "closed":
        raise HTTPException(status_code=409, detail="Consultation is closed.")
    if user.role == "patient":
        if consultation.patient_id != user.id:
            raise HTTPException(status_code=403, detail="You do not own this consultation.")
    elif user.role == "doctor":
        if doctor is None or consultation.doctor_id != doctor.id:
            raise HTTPException(status_code=403, detail="Doctor must accept this consultation before chatting.")
        if consultation.status == "accepted":
            consultation.status = "replied"
            consultation.replied_at = datetime.utcnow()
    else:
        raise HTTPException(status_code=403, detail="Unsupported role.")
    clean = message.strip()
    if not clean:
        raise HTTPException(status_code=400, detail="Message is required.")
    db.add(
        DoctorChatMessage(
            consultation_id=consultation.id,
            sender_id=user.id,
            sender_role=user.role,
            message=clean,
        )
    )
    db.commit()
    db.refresh(consultation)
    if databricks_service.enabled:
        databricks_service.append_chat_history(
            consultation.case_id,
            {
                "type": "doctor_chat",
                "consultation_id": consultation.id,
                "sender": user.role,
                "sender_id": user.id,
                "message": clean,
            },
        )
    return get_chat_thread(db, consultation.id, user, doctor)


def close_consultation(db: Session, doctor: Doctor, consultation_id: str) -> dict:
    consultation = db.query(DoctorConsultation).filter(DoctorConsultation.id == consultation_id).first()
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if consultation.doctor_id != doctor.id:
        raise HTTPException(status_code=403, detail="Only the accepting doctor can close this consultation.")
    consultation.status = "closed"
    consultation.closed_at = datetime.utcnow()
    case = db.query(Case).filter(Case.id == consultation.case_id).first()
    if case is not None:
        case.status = "doctor_consultation_closed"
    db.commit()
    db.refresh(consultation)
    return serialize_consultation(db, consultation, include_case=True)


def get_chat_thread(db: Session, consultation_id: str, user: User | None = None, doctor: Doctor | None = None) -> dict:
    consultation = db.query(DoctorConsultation).filter(DoctorConsultation.id == consultation_id).first()
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if user is not None:
        if user.role == "patient" and consultation.patient_id != user.id:
            raise HTTPException(status_code=403, detail="You do not own this consultation.")
        if user.role == "doctor" and consultation.status != "pending" and doctor and consultation.doctor_id != doctor.id:
            raise HTTPException(status_code=403, detail="This consultation belongs to another doctor.")
    messages = (
        db.query(DoctorChatMessage)
        .filter(DoctorChatMessage.consultation_id == consultation.id)
        .order_by(DoctorChatMessage.created_at.asc())
        .all()
    )
    patient = db.query(User).filter(User.id == consultation.patient_id).first()
    doctor_user = None
    if consultation.doctor_id:
        doctor_profile = db.query(Doctor).filter(Doctor.id == consultation.doctor_id).first()
        doctor_user = db.query(User).filter(User.id == doctor_profile.user_id).first() if doctor_profile else None
    return {
        "consultation_id": consultation.id,
        "status": consultation.status,
        "case_id": consultation.case_id,
        "doctor": {"id": doctor_user.id, "name": doctor_user.name} if doctor_user else None,
        "patient": {"id": patient.id, "name": patient.name} if patient else None,
        "messages": [serialize_doctor_message(item) for item in messages],
    }


def get_doctor_case(db: Session, case_id: str) -> dict:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    consultations = db.query(DoctorConsultation).filter(DoctorConsultation.case_id == case_id).all()
    ai_chats = db.query(AIChat).filter(AIChat.case_id == case_id).order_by(AIChat.created_at.asc()).all()
    data = serialize_case(case)
    data["consultations"] = [serialize_consultation(db, item) for item in consultations]
    data["doctor_threads"] = [get_chat_thread(db, item.id) for item in consultations]
    data["ai_chats"] = [
        {
            "id": chat.id,
            "question": chat.question,
            "answer": chat.answer,
            "created_at": chat.created_at.isoformat(),
            "source": "AI Assistant",
        }
        for chat in ai_chats
    ]
    return data


def submit_doctor_reply(db: Session, doctor: Doctor, consultation_id: str, reply: str, close_case: bool = False) -> dict:
    send_doctor_chat_message(
        db=db,
        consultation_id=consultation_id,
        user=db.query(User).filter(User.id == doctor.user_id).first(),
        doctor=doctor,
        message=reply,
    )
    if close_case:
        return close_consultation(db, doctor, consultation_id)
    consultation = db.query(DoctorConsultation).filter(DoctorConsultation.id == consultation_id).first()
    return serialize_consultation(db, consultation, include_case=True)


def serialize_consultation(db: Session, item: DoctorConsultation, include_case: bool = False) -> dict:
    first = _first_message(db, item.id)
    messages = (
        db.query(DoctorChatMessage)
        .filter(DoctorChatMessage.consultation_id == item.id)
        .order_by(DoctorChatMessage.created_at.asc())
        .all()
    )
    latest = messages[-1] if messages else None
    case = db.query(Case).filter(Case.id == item.case_id).first()
    patient = db.query(User).filter(User.id == item.patient_id).first()
    data = {
        "consultation_id": item.id,
        "id": item.id,
        "case_id": item.case_id,
        "patient_id": item.patient_id,
        "patient_name": patient.name if patient else "",
        "doctor_id": item.doctor_id,
        "question": first.message if first else item.question,
        "latest_message": latest.message if latest else "",
        "doctor_reply": "",
        "status": item.status,
        "created_at": item.created_at.isoformat(),
        "accepted_at": item.accepted_at.isoformat() if item.accepted_at else None,
        "closed_at": item.closed_at.isoformat() if item.closed_at else None,
        "replied_at": item.replied_at.isoformat() if item.replied_at else None,
        "source": "Real Doctor",
        "messages": [serialize_doctor_message(message) for message in messages],
    }
    if include_case and case:
        data["case"] = serialize_case(case, include_evidence=False)
        data["modality"] = case.modality
        data["disease_prediction"] = case.disease_prediction
        data["risk_level"] = case.risk_level
    return data
