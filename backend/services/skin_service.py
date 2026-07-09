from pathlib import Path

from backend.services.base_service import DiseaseModelService


class SkinService(DiseaseModelService):
    folder_name = "Skin"
    labels = ["Benign", "Malignant"]

    def __init__(self, repo_root: Path):
        super().__init__(repo_root)
