from typing import Any, Literal

from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str = Field(min_length=6)
    role: Literal["patient"] = "patient"
    age: str | None = None
    gender: str | None = None
    height: str | None = None
    weight: str | None = None


class LoginRequest(BaseModel):
    identifier: str | None = None
    role: Literal["patient", "doctor"] | None = None
    password: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    doctor_profile: dict[str, Any] | None = None


class AgentProgressStep(BaseModel):
    id: str
    agent: str
    status: Literal["waiting", "running", "completed", "failed"]
    message: str
    output: str | None = None


class PredictResponse(BaseModel):
    case_id: str | None = None
    modality: str
    modality_confidence: float
    disease_prediction: str | None = None
    disease_confidence: float | None = None
    top_disease_classes: list[dict[str, Any]] = []
    risk_level: str | None = None
    vlm_explanation: str
    disclaimer: str
    requires_manual_verification: bool = False
    message: str | None = None
    agent_progress: list[AgentProgressStep] = []


class AIChatRequest(BaseModel):
    case_id: str
    question: str


class AIChatResponse(BaseModel):
    answer: str


class DoctorRequestPayload(BaseModel):
    case_id: str
    message: str | None = None
    question: str | None = None


class DoctorReplyPayload(BaseModel):
    consultation_id: str
    reply: str
    close_case: bool = False


class DoctorAcceptPayload(BaseModel):
    consultation_id: str


class DoctorChatSendPayload(BaseModel):
    consultation_id: str
    message: str


class DoctorClosePayload(BaseModel):
    consultation_id: str


class PreScreeningRequest(BaseModel):
    query: str
    age: str | None = None
    gender: str | None = None
    duration: str | None = None
