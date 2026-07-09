from pathlib import Path

from backend.services.base_service import DiseaseModelService


class ECGService(DiseaseModelService):
    folder_name = "ECG"
    labels = ["Normal ECG", "Abnormal Heartbeat", "Myocardial Infarction", "Previous MI History"]

    def __init__(self, repo_root: Path):
        super().__init__(repo_root)
