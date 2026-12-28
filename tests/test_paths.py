"""Tests for centralized project path resolution."""

from pathlib import Path

import pytest

from airsense.core.paths import (
    ARTIFACT_DIR,
    CONFIG_DIR,
    DATA_DIR,
    METRICS_DIR,
    MODEL_DIR,
    PROJECT_ROOT,
    resolve_project_root,
)


def test_local_project_root(monkeypatch):
    monkeypatch.delenv("AIRSENSE_PROJECT_ROOT", raising=False)

    root = resolve_project_root()

    assert root.is_dir()
    assert (root / "pyproject.toml").is_file()
    assert (root / "configs").is_dir()


def test_environment_override(monkeypatch, tmp_path):
    monkeypatch.setenv("AIRSENSE_PROJECT_ROOT", str(tmp_path))

    assert resolve_project_root() == tmp_path.resolve()


def test_invalid_environment_override(monkeypatch, tmp_path):
    missing = tmp_path / "missing"

    monkeypatch.setenv("AIRSENSE_PROJECT_ROOT", str(missing))

    with pytest.raises(RuntimeError, match="does not exist"):
        resolve_project_root()


def test_project_root_is_absolute():
    assert isinstance(PROJECT_ROOT, Path)
    assert PROJECT_ROOT.is_absolute()


def test_config_directory():
    assert CONFIG_DIR == PROJECT_ROOT / "configs"


def test_data_directory():
    assert DATA_DIR == PROJECT_ROOT / "data"


def test_artifact_directory():
    assert ARTIFACT_DIR == PROJECT_ROOT / "artifacts"


def test_model_directory():
    assert MODEL_DIR == ARTIFACT_DIR / "models"


def test_metrics_directory():
    assert METRICS_DIR == ARTIFACT_DIR / "metrics"
