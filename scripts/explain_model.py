"""Generate forecasting model explanation artifacts."""

import json
import sys
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import shap

from airsense.ml.evaluation import chronological_split
from airsense.ml.explainability import explain_pipeline
from airsense.ml.training import BASELINES

PROJECT_ROOT = Path(__file__).resolve().parents[1]

ARTIFACT_DIR = PROJECT_ROOT / "artifacts"
DATA_DIR = PROJECT_ROOT / "data/processed"


def main() -> int:
    """Explain the final selected forecasting candidate."""
    model_path = ARTIFACT_DIR / "models" / "forecasting_model.joblib"

    if not model_path.exists():
        raise FileNotFoundError("Final model not found. Complete final training first.")

    bundle = joblib.load(model_path)

    model_name = bundle["model_name"]

    metrics_dir = ARTIFACT_DIR / "metrics"
    figures_dir = ARTIFACT_DIR / "figures"

    metrics_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    figures_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = metrics_dir / "explainability_summary.json"

    if model_name in BASELINES:
        report = {
            "model_name": model_name,
            "method": "deterministic_baseline",
            "prediction_column": BASELINES[model_name],
            "shap_applicable": False,
        }

        report_path.write_text(
            json.dumps(report, indent=2),
            encoding="utf-8",
        )

        print(json.dumps(report, indent=2))

        return 0

    frame = pd.read_csv(
        DATA_DIR / "forecasting_dataset.csv.gz",
        parse_dates=[
            "timestamp_utc",
            "target_timestamp_utc",
        ],
    )

    splits = chronological_split(frame)

    background = frame.loc[
        (frame["timestamp_utc"] < pd.Timestamp("2025-07-01", tz="UTC"))
        & (frame["target_timestamp_utc"] < pd.Timestamp("2025-07-01", tz="UTC"))
    ]

    importance, explanation = explain_pipeline(
        bundle["pipeline"],
        model_name,
        background,
        splits["test"],
    )

    importance.to_csv(
        metrics_dir / "shap_feature_importance.csv",
        index=False,
    )

    shap.plots.bar(
        explanation,
        max_display=15,
        show=False,
    )

    plt.tight_layout()

    plt.savefig(
        figures_dir / "shap_importance.png",
        dpi=160,
        bbox_inches="tight",
    )

    plt.close("all")

    shap.plots.beeswarm(
        explanation,
        max_display=15,
        show=False,
    )

    plt.tight_layout()

    plt.savefig(
        figures_dir / "shap_beeswarm.png",
        dpi=160,
        bbox_inches="tight",
    )

    plt.close("all")

    report = {
        "model_name": model_name,
        "method": "SHAP",
        "shap_applicable": True,
        "explained_records": int(explanation.values.shape[0]),
        "transformed_features": int(explanation.values.shape[1]),
        "top_features": importance.head(15).to_dict(orient="records"),
        "interpretation": (
            "SHAP explains raw model predictions before "
            "non-negative clipping. Feature contributions "
            "do not establish causal relationships."
        ),
    }

    report_path.write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\nEXPLAINABILITY SUMMARY")
    print(json.dumps(report, indent=2))

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
