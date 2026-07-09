from pathlib import Path

from backend.services.base_service import DiseaseModelService


class CTService(DiseaseModelService):
    folder_name = "CT-scan"
    labels = ["Normal", "Adenocarcinoma", "Large Cell Carcinoma", "Squamous Cell Carcinoma"]

    def __init__(self, repo_root: Path):
        super().__init__(repo_root)
