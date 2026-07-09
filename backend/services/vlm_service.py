from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from backend.database import DISCLAIMER


load_dotenv(Path(__file__).resolve().parents[2] / ".env")

GEMINI_UNAVAILABLE_WARNING = "Gemini response unavailable. Showing basic AI screening explanation."


def _configure_gemini():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        return genai.GenerativeModel(os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    except Exception:
        return None


def _specialist_for(modality: str) -> str:
    return {
        "skin": "dermatologist",
        "xray": "radiologist or pulmonologist",
        "ct": "radiologist, pulmonologist, or oncologist",
        "mri": "neurologist or neurosurgeon",
        "ecg": "cardiologist",
    }.get(modality, "licensed doctor")


def fallback_explanation(evidence: dict[str, Any], error: str | None = None) -> str:
    modality = evidence.get("detected_modality", "medical image")
    prediction = evidence.get("disease_prediction", "uncertain finding")
    confidence = evidence.get("disease_confidence", 0.0)
    risk = evidence.get("risk_level", "Medium")
    specialist = _specialist_for(str(modality))
    warning = f"{GEMINI_UNAVAILABLE_WARNING}"
    if error:
        warning = f"{warning} Detail: {error}"
    return (
        f"{warning}\n\n"
        f"1. Possible finding: The uploaded {modality} image may suggest possible signs of {prediction}.\n"
        f"2. Explanation in simple language: This is an AI screening result, not a diagnosis. The finding should be reviewed with clinical history and the original image/report.\n"
        f"3. Why the CNN model may have predicted this: The disease model ranked {prediction} highest with {float(confidence):.2f} confidence.\n"
        f"4. Risk level: {risk}.\n"
        f"5. Recommended next step: Arrange clinical confirmation with a licensed doctor and share symptoms, report text, and the original image.\n"
        f"6. Suggested specialist: Consult a {specialist}.\n"
        f"7. Red flag symptoms requiring urgent care: severe chest pain, severe breathlessness, fainting, new weakness, confusion, uncontrolled bleeding, rapidly worsening pain, or high fever.\n"
        f"8. Disclaimer: {DISCLAIMER}"
    )


def generate_medical_explanation(evidence: dict[str, Any]) -> str:
    model = _configure_gemini()
    if model is None:
        return fallback_explanation(evidence, "GEMINI_API_KEY is missing or google-generativeai is unavailable.")

    prompt = f"""
You are VaidyaVision, a medical AI assistant for screening support only.

Analyze the provided AI model evidence and patient context.
Do not provide a final diagnosis.
Use safe language such as:
- "possible signs of"
- "may suggest"
- "AI model indicates"
- "clinical confirmation is required"

Evidence JSON:
{json.dumps(evidence, indent=2)}

Return the response in this structure:
1. Possible finding
2. Explanation in simple language
3. Why the CNN model may have predicted this
4. Risk level: Low / Medium / High
5. Recommended next step
6. Suggested specialist
7. Red flag symptoms requiring urgent care
8. Disclaimer: {DISCLAIMER}
"""
    try:
        response = model.generate_content(prompt)
        text = getattr(response, "text", "") or ""
        return text.strip() if text.strip() else fallback_explanation(evidence, "Gemini returned an empty response.")
    except Exception as exc:
        return fallback_explanation(evidence, str(exc))


def answer_case_question(case_context: dict[str, Any], question: str) -> str:
    model = _configure_gemini()
    if model is None:
        return (
            f"{GEMINI_UNAVAILABLE_WARNING}\n\n"
            f"Based on this case, the AI model indicates possible signs of {case_context.get('disease_prediction', 'an uncertain finding')}. "
            f"Clinical confirmation is required. {DISCLAIMER}"
        )

    prompt = f"""
You are VaidyaVision AI Q&A assistant.

Answer the patient's question using only this case context.

Case context:
{json.dumps(case_context, indent=2)}

Patient question:
{question}

Rules:
- Answer only related to the current case.
- Do not provide a final diagnosis.
- Do not prescribe medicines, dosage, or treatment guarantees.
- Use safe language such as "possible signs of", "may suggest", and "clinical confirmation is required".
- Recommend doctor consultation when needed.
- Keep the answer simple and helpful.
- Include this disclaimer when relevant: {DISCLAIMER}
"""
    try:
        response = model.generate_content(prompt)
        text = getattr(response, "text", "") or ""
        if text.strip():
            return text.strip()
        return f"{GEMINI_UNAVAILABLE_WARNING} Please consult a licensed doctor. {DISCLAIMER}"
    except Exception:
        return f"{GEMINI_UNAVAILABLE_WARNING} Please try again later or consult a licensed doctor. {DISCLAIMER}"


def generate_pre_screening_guidance(context: dict[str, Any]) -> str:
    model = _configure_gemini()
    if model is None:
        return ""
    prompt = f"""
You are VaidyaVision, a medical AI pre-screening assistant.

The patient does not have medical images or reports yet.
Your job is to understand the symptoms and suggest whether the patient may need one of the supported tests:
- X-ray
- MRI
- CT scan
- ECG
- Skin lesion / skin cancer image evaluation

Supported scope:
1. X-ray related issues
2. MRI related issues
3. CT scan related issues
4. ECG related heart rhythm/chest pain issues
5. Skin cancer or suspicious skin lesion issues

Patient context:
{json.dumps(context, indent=2)}

Rules:
- Do not provide a final diagnosis.
- Do not prescribe medicine.
- Do not suggest unsupported lab tests unless generally recommending doctor consultation.
- If symptoms are outside supported scope, clearly say this is outside VaidyaVision scope and advise seeing a doctor.
- Use safe phrases like "may suggest", "could require", "doctor may recommend".
- Always include red flag symptoms requiring urgent care.
- Always include disclaimer.

Return JSON only:
{{
  "supported": true/false,
  "matched_category": "xray/mri/ct/ecg/skin/out_of_scope",
  "possible_concern": "...",
  "suggested_test": "...",
  "suggested_specialist": "...",
  "red_flags": ["..."],
  "next_step": "...",
  "disclaimer": "This is AI-assisted guidance only and not a final diagnosis. Consult a licensed doctor."
}}
"""
    try:
        response = model.generate_content(prompt)
        return (getattr(response, "text", "") or "").strip()
    except Exception:
        return ""


def explain_with_vlm(evidence: dict[str, Any], image_path: str | None = None) -> str:
    return generate_medical_explanation(evidence)


def call_provider_text(prompt: str) -> str:
    model = _configure_gemini()
    if model is None:
        return ""
    try:
        response = model.generate_content(prompt)
        return (getattr(response, "text", "") or "").strip()
    except Exception:
        return ""
