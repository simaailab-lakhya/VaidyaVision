from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


DISEASE_WARNING = "Model fallback mode: disease model inference not configured."


def softmax(values: np.ndarray) -> np.ndarray:
    values = values.astype(np.float32)
    values = values - np.max(values)
    exp = np.exp(values)
    return exp / np.sum(exp)


def preprocess_imagenet(image_path: str | Path, size: int = 224) -> np.ndarray:
    image = Image.open(image_path).convert("RGB").resize((size, size))
    arr = np.asarray(image).astype(np.float32) / 255.0
    mean = np.asarray([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.asarray([0.229, 0.224, 0.225], dtype=np.float32)
    arr = (arr - mean) / std
    arr = np.transpose(arr, (2, 0, 1))
    return np.expand_dims(arr, axis=0).astype(np.float32)


def top_classes(labels: list[str], probabilities: np.ndarray, limit: int = 5) -> list[dict[str, Any]]:
    indexed = sorted(enumerate(probabilities.tolist()), key=lambda item: item[1], reverse=True)
    return [
        {"class": labels[index], "confidence": round(float(confidence), 4)}
        for index, confidence in indexed[:limit]
        if index < len(labels)
    ]


def infer_risk_level(prediction: str, confidence: float) -> str:
    label = prediction.lower()
    if label in {"normal", "normal ecg", "benign", "no tumor"}:
        return "Low"
    high_terms = ["malignant", "carcinoma", "myocardial infarction", "glioma", "meningioma", "pituitary"]
    if any(term in label for term in high_terms) and confidence >= 0.65:
        return "High"
    if prediction == "Model unavailable":
        return "Unknown"
    return "Medium"


class DiseaseModelService:
    labels: list[str] = []
    folder_name = ""

    def __init__(self, repo_root: Path):
        self.repo_root = repo_root
        self.model_dir = repo_root / "models" / self.folder_name
        self.model_path = self._find_model_file()
        self.onnx_session = None
        self.torch_model = None
        self.warning: str | None = None
        self._load()

    def _find_model_file(self) -> Path | None:
        if not self.model_dir.exists():
            return None
        for pattern in ("*.onnx", "*.pt", "*.pth", "*.bin", "*.safetensors"):
            matches = sorted(self.model_dir.glob(pattern))
            if matches:
                return matches[0]
        return None

    def _load(self) -> None:
        if self.model_path is None:
            self.warning = f"No supported disease model file found in {self.model_dir}."
            return
        suffix = self.model_path.suffix.lower()
        if suffix == ".onnx":
            try:
                import onnxruntime as ort

                self.onnx_session = ort.InferenceSession(
                    str(self.model_path),
                    providers=["CPUExecutionProvider"],
                )
                return
            except Exception as exc:
                self.warning = f"{DISEASE_WARNING} ONNX detail: {exc}"
                return
        if suffix in {".pt", ".pth", ".bin", ".safetensors"}:
            self.warning = DISEASE_WARNING
            return
        self.warning = DISEASE_WARNING

    def predict(self, image_path: str) -> dict[str, Any]:
        if self.onnx_session is not None:
            try:
                input_name = self.onnx_session.get_inputs()[0].name
                output = self.onnx_session.run(None, {input_name: preprocess_imagenet(image_path)})[0]
                logits = np.asarray(output).reshape(-1)[: len(self.labels)]
                probs = softmax(logits)
                tops = top_classes(self.labels, probs)
                best = tops[0] if tops else {"class": "Model unavailable", "confidence": 0.0}
                return {
                    "prediction": best["class"],
                    "confidence": best["confidence"],
                    "top_classes": tops,
                    "model_status": "real_model_used",
                    "model_file": str(self.model_path),
                    "warning": None,
                }
            except Exception as exc:
                self.warning = f"Inference failed; fallback demo used. Detail: {exc}"
        return self._fallback_prediction(image_path)

    def _fallback_prediction(self, image_path: str) -> dict[str, Any]:
        if not self.labels:
            return {
                "prediction": "Model unavailable",
                "confidence": 0.0,
                "top_classes": [],
                "model_status": "fallback_demo",
                "model_file": str(self.model_path) if self.model_path else None,
                "warning": self.warning or DISEASE_WARNING,
            }
        digest = hashlib.sha256((self.folder_name + Path(image_path).name).encode("utf-8")).digest()
        raw = np.asarray([(digest[index] + 1) / 256 for index in range(len(self.labels))], dtype=np.float32)
        probs = raw / np.sum(raw)
        tops = top_classes(self.labels, probs)
        best = tops[0]
        return {
            "prediction": best["class"],
            "confidence": best["confidence"],
            "top_classes": tops,
            "model_status": "fallback_demo",
            "model_file": str(self.model_path) if self.model_path else None,
            "warning": self.warning or DISEASE_WARNING,
        }
