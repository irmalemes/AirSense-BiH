"""Centralized application filesystem paths."""

import os
from pathlib import Path


def resolve_project_root() -> Path:
    """Resolve the project root across local and container environments."""
    configured_root = os.getenv("AIRSENSE_PROJECT_ROOT")

    if configured_root:
        root = Path(configured_root).expanduser().resolve()

        if not root.is_dir():
            raise RuntimeError(f"Configured AirSense project root does not exist: {root}")

        return root

    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / "configs").is_dir():
            return parent

    raise RuntimeError(
        "Unable to resolve the AirSense project root. "
        "Set the AIRSENSE_PROJECT_ROOT environment variable."
    )


PROJECT_ROOT = resolve_project_root()

CONFIG_DIR = PROJECT_ROOT / "configs"
DATA_DIR = PROJECT_ROOT / "data"
ARTIFACT_DIR = PROJECT_ROOT / "artifacts"
MODEL_DIR = ARTIFACT_DIR / "models"
METRICS_DIR = ARTIFACT_DIR / "metrics"
