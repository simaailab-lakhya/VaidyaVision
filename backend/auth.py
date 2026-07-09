from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from backend.database import Doctor, User, get_db
from backend.services.databricks_service import databricks_service


load_dotenv(Path(__file__).resolve().parents[1] / ".env")

JWT_SECRET = os.getenv("JWT_SECRET", "change_this_secret")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 60 * 24

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return pwd_context.verify(password, password_hash)
    except Exception:
        return password == password_hash


def create_access_token(user: User) -> str:
    expires = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_MINUTES)
    payload = {"sub": user.id, "email": user.email, "role": user.role, "exp": expires}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def authenticate_user(db: Session, identifier: str, password: str) -> User | None:
    clean = identifier.strip().lower()
    user = db.query(User).filter(User.email == clean).first()
    if user is None:
        user = db.query(User).filter(User.name.ilike(identifier.strip())).first()
    if not user or not verify_password(password, user.password_hash):
        return None
    return user


def _synthetic_email(role: str, account_id: str) -> str:
    return f"{role}-{account_id.lower()}@databricks.local"


def sync_databricks_user(db: Session, role: str, record: dict, password: str) -> User:
    if role == "doctor":
        account_id = str(record.get("DoctorID") or record.get("doctorid") or record.get("Name"))
        name = str(record.get("Name") or account_id)
        specialization = str(record.get("Specialization") or record.get("specialization") or "General Medicine")
        status_value = str(record.get("Status") or record.get("status") or "available")
    else:
        account_id = str(record.get("PatientID") or record.get("patientid") or record.get("Name"))
        name = str(record.get("Name") or account_id)
        specialization = "Patient"
        status_value = "active"
    email = _synthetic_email(role, account_id)
    local_user_id = f"{role}-{account_id}"
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            id=local_user_id,
            name=name,
            email=email,
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.flush()
    else:
        user.name = name
        user.password_hash = hash_password(password)
        user.role = role
    if role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if doctor is None:
            doctor = Doctor(
                id=f"doctor-profile-{account_id}",
                user_id=user.id,
                specialization=specialization,
                availability_status=status_value,
                license_number=str(record.get("Qualification") or ""),
                experience="",
            )
            db.add(doctor)
        else:
            doctor.specialization = specialization
            doctor.availability_status = status_value
            doctor.license_number = str(record.get("Qualification") or doctor.license_number or "")
    db.commit()
    db.refresh(user)
    return user


def authenticate_databricks_user(db: Session, identifier: str, password: str, role: str | None) -> User | None:
    if not databricks_service.enabled:
        return None
    roles = [role] if role else ["patient", "doctor"]
    for candidate in roles:
        record = databricks_service.find_patient(identifier) if candidate == "patient" else databricks_service.find_doctor(identifier)
        if not record:
            continue
        stored = record.get("Password") if candidate == "patient" else record.get("password")
        if verify_password(password, str(stored or "")):
            return sync_databricks_user(db, candidate, record, password)
    return None


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_error
    except JWTError as exc:
        raise credentials_error from exc
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_error
    return user


def require_patient(user: User = Depends(get_current_user)) -> User:
    if user.role != "patient":
        raise HTTPException(status_code=403, detail="Patient role required.")
    return user


def require_doctor(user: User = Depends(get_current_user)) -> User:
    if user.role != "doctor":
        raise HTTPException(status_code=403, detail="Doctor role required.")
    return user


def get_doctor_profile(db: Session, user: User) -> Doctor:
    doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    if doctor is None:
        raise HTTPException(status_code=403, detail="Doctor profile not found.")
    return doctor
