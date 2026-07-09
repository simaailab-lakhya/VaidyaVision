from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from backend.services.base_service import preprocess_imagenet, softmax, top_classes


class ModalityClassifierService:
    def __init__(self, repo_root: Path):
        self.model_dir = repo_root / "models" / "Classification-model"
        self.model_path = self.model_dir / "modality_classifier.onnx"
        self.labels_path = self.model_dir / "modality_labels.json"
        self.labels = self._load_labels()
        self.session = None
        self.warning: str | None = None
        self._load_model()

    def _load_labels(self) -> list[str]:
        if not self.labels_path.exists():
            return ["ct", "ecg", "mri", "other", "skin", "xray"]
        data = json.loads(self.labels_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return [data[str(index)] for index in range(len(data))]
        return list(data)

    def _load_model(self) -> None:
        if not self.model_path.exists():
            self.warning = "Modality classifier ONNX model is missing."
            return
        try:
            import onnxruntime as ort

            self.session = ort.InferenceSession(
                str(self.model_path),
                providers=["CPUExecutionProvider"],
            )
        except Exception as exc:
            self.warning = f"Could not load modality classifier: {exc}"

    def health(self) -> dict[str, Any]:
        return {
            "available": self.session is not None,
            "model_path": str(self.model_path),
            "labels": self.labels,
            "warning": self.warning,
        }

    def predict(self, image_path: str) -> dict[str, Any]:
        if self.session is None:
            return {
                "modality": "other",
                "confidence": 0.0,
                "top_classes": [],
                "warning": self.warning or "Modality classifier unavailable.",
            }
        input_name = self.session.get_inputs()[0].name
        outputs = self.session.run(None, {input_name: preprocess_imagenet(image_path)})
        logits = np.asarray(outputs[0]).reshape(-1)[: len(self.labels)]
        probabilities = softmax(logits)
        tops = top_classes(self.labels, probabilities, limit=3)
        best = tops[0] if tops else {"class": "other", "confidence": 0.0}
        return {
            "modality": best["class"],
            "confidence": best["confidence"],
            "top_classes": tops,
            "warning": None,
        }
