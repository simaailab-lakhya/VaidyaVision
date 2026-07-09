from __future__ import annotations

import json
import re
from typing import Any

from backend.database import DISCLAIMER
from backend.services.vlm_service import generate_pre_screening_guidance


PRE_SCREENING_DISCLAIMER = "This is AI-assisted guidance only and not a final diagnosis. Consult a licensed doctor."
OUT_OF_SCOPE_MESSAGE = "This concern is outside the supported scope of VaidyaVision. Please consult a licensed doctor for proper evaluation."


SUPPORTED_KEYWORDS = {
    "xray": ["cough", "breath", "breathing", "chest congestion", "wheezing", "rib", "fracture", "chest injury", "pneumonia"],
    "ecg": ["chest pain", "palpitation", "palpitations", "irregular heartbeat", "heart rhythm", "fainting", "syncope"],
    "mri": ["seizure", "weakness", "neurological", "numbness", "brain", "severe headache", "vision loss"],
    "ct": ["head injury", "trauma", "lung nodule", "suspected tumor", "stroke symptoms", "sudden weakness"],
    "skin": ["mole", "skin lesion", "bleeding mole", "changing mole", "irregular mole", "melanoma", "skin cancer"],
}


OUT_OF_SCOPE_KEYWORDS = [
    "abdominal",
    "stomach",
    "eye",
    "dental",
    "pregnancy",
    "kidney",
    "liver",
    "ear",
    "throat",
    "mental",
    "anxiety",
    "depression",
]


def _local_scope_check(text: str) -> tuple[bool, str]:
    lowered = text.lower()
    if any(re.search(rf"\b{re.escape(word)}\b", lowered) for word in OUT_OF_SCOPE_KEYWORDS):
        return False, "out_of_scope"
    matches = [category for category, words in SUPPORTED_KEYWORDS.items() if any(word in lowered for word in words)]
    if "xray" in matches and "ecg" in matches:
        return True, "xray/ecg"
    if "mri" in matches and "ct" in matches:
        return True, "mri/ct"
    if matches:
        return True, matches[0]
    return False, "out_of_scope"


def _extract_json(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def _template_response(query: str, age: str = "", gender: str = "", duration: str = "") -> dict[str, Any]:
    supported, category = _local_scope_check(query)
    if not supported:
        return {
            "supported": False,
            "matched_category": "out_of_scope",
            "message": OUT_OF_SCOPE_MESSAGE,
            "disclaimer": PRE_SCREENING_DISCLAIMER,
        }
    suggestions = {
        "xray": ("Chest X-ray", "Pulmonologist or radiologist"),
        "ecg": ("ECG", "Cardiologist"),
        "xray/ecg": ("Chest X-ray and/or ECG", "Pulmonologist or cardiologist"),
        "mri": ("MRI", "Neurologist"),
        "ct": ("CT scan", "Radiologist or relevant specialist"),
        "mri/ct": ("MRI and/or CT scan", "Neurologist or emergency physician"),
        "skin": ("Skin lesion / skin cancer image evaluation", "Dermatologist"),
    }
    test, specialist = suggestions.get(category, ("Doctor-recommended imaging", "Licensed doctor"))
    return {
        "supported": True,
        "matched_category": category,
        "possible_concern": "Your symptoms may fit a VaidyaVision-supported screening category, but clinical confirmation is required.",
        "suggested_test": test,
        "suggested_specialist": specialist,
        "red_flags": [
            "severe chest pain",
            "severe breathlessness",
            "fainting",
            "new weakness or confusion",
            "rapidly worsening symptoms",
        ],
        "next_step": "Please consult a doctor and bring reports/images for AI-assisted analysis.",
        "disclaimer": PRE_SCREENING_DISCLAIMER,
    }


def run_pre_screening(query: str, age: str = "", gender: str = "", duration: str = "") -> dict[str, Any]:
    locally_supported, local_category = _local_scope_check(query)
    if not locally_supported:
        return {
            "supported": False,
            "matched_category": "out_of_scope",
            "message": OUT_OF_SCOPE_MESSAGE,
            "disclaimer": PRE_SCREENING_DISCLAIMER,
        }
    prompt_context = {"query": query, "age": age, "gender": gender, "duration": duration}
    gemini_text = generate_pre_screening_guidance(prompt_context)
    parsed = _extract_json(gemini_text) if gemini_text else None
    response = parsed or _template_response(query, age, gender, duration)
    if not response.get("supported"):
        response = {
            "supported": False,
            "matched_category": "out_of_scope",
            "message": OUT_OF_SCOPE_MESSAGE,
            "disclaimer": PRE_SCREENING_DISCLAIMER,
        }
    else:
        if response.get("matched_category") not in {"xray", "mri", "ct", "ecg", "skin", "xray/ecg", "mri/ct"}:
            response["matched_category"] = local_category
        response.setdefault("red_flags", [])
        response.setdefault("next_step", "Please consult a doctor and bring reports/images for AI-assisted analysis.")
        response.setdefault("disclaimer", PRE_SCREENING_DISCLAIMER)
    return response
