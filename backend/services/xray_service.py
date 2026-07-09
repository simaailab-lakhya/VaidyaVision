from pathlib import Path

from backend.services.base_service import DiseaseModelService


class XrayService(DiseaseModelService):
    folder_name = "X-ray"
    labels = ["Normal", "Pneumonia", "Cardiomegaly", "Opacity", "Abnormal"]

    def __init__(self, repo_root: Path):
        super().__init__(repo_root)
