from pathlib import Path

from backend.services.base_service import DiseaseModelService


class MRIService(DiseaseModelService):
    folder_name = "MRI"
    labels = ["Glioma", "Meningioma", "Pituitary", "No Tumor"]

    def __init__(self, repo_root: Path):
        super().__init__(repo_root)
