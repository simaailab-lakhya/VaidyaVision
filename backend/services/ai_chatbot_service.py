from __future__ import annotations

from sqlalchemy.orm import Session

from backend.database import AIChat, Case, DISCLAIMER
from backend.services.databricks_service import databricks_service
from backend.services.vlm_service import answer_case_question


PRESCRIPTION_TERMS = {
    "medicine",
    "medication",
    "tablet",
    "dose",
    "dosage",
    "prescribe",
    "prescription",
    "antibiotic",
    "treatment guarantee",
    "guarantee",
}


def answer_ai_question(db: Session, case: Case, patient_id: str, question: str) -> dict[str, str]:
    if any(term in question.lower() for term in PRESCRIPTION_TERMS):
        answer = "I cannot prescribe medication or provide a final treatment plan. Please consult a licensed doctor."
    else:
        case_context = {
            "case_id": case.id,
            "modality": case.modality,
            "modality_confidence": case.modality_confidence,
            "disease_prediction": case.disease_prediction,
            "disease_confidence": case.disease_confidence,
            "risk_level": case.risk_level,
            "symptoms": case.symptoms,
            "report_text": case.report_text,
            "evidence_json": case.evidence_json,
            "previous_gemini_explanation": case.vlm_explanation,
            "disclaimer": DISCLAIMER,
        }
        answer = answer_case_question(case_context, question)
    chat = AIChat(case_id=case.id, patient_id=patient_id, question=question, answer=answer)
    db.add(chat)
    db.commit()
    if databricks_service.enabled:
        databricks_service.append_chat_history(
            case.id,
            {"type": "ai_chat", "sender": "patient", "question": question, "answer": answer},
        )
    return {"answer": answer}
