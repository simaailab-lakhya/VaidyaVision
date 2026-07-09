from __future__ import annotations

from pathlib import Path
from typing import Any


SAFETY_INSTRUCTION = "AI-assisted screening only, not final diagnosis."


def create_evidence(
    *,
    modality_result: dict[str, Any],
    disease_result: dict[str, Any],
    image_path: str,
    symptoms: str | None = None,
    report_text: str | None = None,
    manual_modality: str | None = None,
) -> dict[str, Any]:
    return {
        "detected_modality": modality_result.get("modality"),
        "manual_modality": manual_modality,
        "modality_confidence": modality_result.get("confidence", 0.0),
        "top_modality_classes": modality_result.get("top_classes", []),
        "disease_prediction": disease_result.get("prediction", "Model unavailable"),
        "disease_confidence": disease_result.get("confidence", 0.0),
        "top_disease_classes": disease_result.get("top_classes", []),
        "symptoms": symptoms or "",
        "report_text": report_text or "",
        "image_filename": Path(image_path).name,
        "model_status": disease_result.get("model_status", "fallback_demo"),
        "disease_model_warning": disease_result.get("warning"),
        "safety_instruction": SAFETY_INSTRUCTION,
    }
