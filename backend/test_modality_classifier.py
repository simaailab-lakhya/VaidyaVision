from __future__ import annotations

import argparse
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.services.modality_classifier_service import ModalityClassifierService


def main() -> None:
    parser = argparse.ArgumentParser(description="Test the ONNX modality classifier.")
    parser.add_argument("--image", required=True, help="Path to an image file.")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    service = ModalityClassifierService(repo_root)
    print("Health:", service.health())
    print("Prediction:", service.predict(args.image))


if __name__ == "__main__":
    main()
