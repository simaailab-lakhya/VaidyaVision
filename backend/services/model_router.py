from pathlib import Path
from typing import Any

from backend.services.ct_service import CTService
from backend.services.ecg_service import ECGService
from backend.services.mri_service import MRIService
from backend.services.skin_service import SkinService
from backend.services.xray_service import XrayService


class ModelRouter:
    def __init__(self, repo_root: Path):
        self.services = {
            "ct": CTService(repo_root),
            "ecg": ECGService(repo_root),
            "mri": MRIService(repo_root),
            "skin": SkinService(repo_root),
            "xray": XrayService(repo_root),
        }

    def predict(self, image_path: str, modality: str) -> dict[str, Any]:
        service = self.services.get(modality.lower())
        if service is None:
            return {
                "prediction": "Model unavailable",
                "confidence": 0.0,
                "top_classes": [],
                "model_status": "fallback_demo",
                "warning": f"Unsupported modality: {modality}",
            }
        try:
            return service.predict(image_path)
        except Exception as exc:
            return {
                "prediction": "Model unavailable",
                "confidence": 0.0,
                "top_classes": [],
                "model_status": "fallback_demo",
                "warning": f"Disease model file was found but architecture or inference logic is not configured. Detail: {exc}",
            }

    def health(self) -> dict[str, Any]:
        return {
            name: {
                "available": service.model_path is not None,
                "model_file": str(service.model_path) if service.model_path else None,
                "status": "onnx_ready" if service.onnx_session is not None else "fallback_or_unmapped",
                "warning": service.warning,
            }
            for name, service in self.services.items()
        }


router: ModelRouter | None = None


def get_router(repo_root: Path) -> ModelRouter:
    global router
    if router is None:
        router = ModelRouter(repo_root)
    return router
