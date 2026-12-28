"""Train, backtest, select, and evaluate forecasting candidates."""

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost

from airsense.ml.evaluation import (
    VALIDATION_END,
    chronological_split,
    expanding_window_splits,
)
from airsense.ml.features import (
    FEATURE_COLUMNS,
    FORECAST_HORIZON,
    TARGET_COLUMN,
)
from airsense.ml.training import (
    BASELINES,
    MODEL_NAMES,
    RANDOM_STATE,
    evaluate_predictions,
    fit_model,
    predict_candidate,
    select_best_candidate,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data/processed"
ARTIFACT_DIR = PROJECT_ROOT / "artifacts"

CANDIDATES = (
    *BASELINES,
    *MODEL_NAMES,
)


def load_dataset(
    partial: bool = False,
) -> tuple[pd.DataFrame, Path]:
    """Load the explicitly selected prepared dataset."""
    suffix = "_partial" if partial else ""

    path = DATA_DIR / f"forecasting_dataset{suffix}.csv.gz"

    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")

    frame = pd.read_csv(
        path,
        parse_dates=[
            "timestamp_utc",
            "target_timestamp_utc",
        ],
    )

    for column in (
        "timestamp_utc",
        "target_timestamp_utc",
    ):
        frame[column] = pd.to_datetime(
            frame[column],
            utc=True,
        )

    if frame.duplicated(["city_id", "timestamp_utc"]).any():
        raise ValueError("Duplicate forecasting records.")

    if not partial:
        city_counts = frame.groupby("city_id").size()

        if len(city_counts) != 10 or not city_counts.eq(17352).all():
            raise ValueError("Complete ten-city dataset required.")

    return frame, path


def dataset_hash(path: Path) -> str:
    """Calculate a reproducible dataset fingerprint."""
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def print_metrics(
    name: str,
    metrics: dict,
) -> None:
    """Print a compact evaluation result."""
    r2 = metrics["r2"]

    r2_text = f"{r2:.4f}" if r2 is not None else "N/A"

    print(
        f"{name:20s} | MAE={metrics['mae']:.4f} | RMSE={metrics['rmse']:.4f} | R2={r2_text}",
        flush=True,
    )


def run_validation(
    train: pd.DataFrame,
    validation: pd.DataFrame,
) -> dict:
    """Compare all candidates on identical validation rows."""
    results = {}

    print("\nVALIDATION RESULTS")

    for name in CANDIDATES:
        print(
            f"Evaluating {name}...",
            flush=True,
        )

        model = None
        elapsed = 0.0

        if name in MODEL_NAMES:
            model, elapsed = fit_model(
                name,
                train,
            )

        predictions = predict_candidate(
            name,
            validation,
            model,
        )

        metrics = evaluate_predictions(
            validation,
            predictions,
        )

        metrics["training_seconds"] = elapsed

        results[name] = metrics

        print_metrics(name, metrics)

    return results


def run_backtesting(
    frame: pd.DataFrame,
    selected: str,
) -> dict:
    """Backtest the selected candidate and both baselines."""
    names = tuple(
        dict.fromkeys(
            [
                *BASELINES,
                selected,
            ]
        )
    )

    results = {name: [] for name in names}

    print("\nEXPANDING-WINDOW BACKTESTING")

    for fold, train, validation in expanding_window_splits(frame):
        print(
            f"\nFold {fold} | train={len(train)} | validation={len(validation)}",
            flush=True,
        )

        for name in names:
            model = None
            elapsed = 0.0

            if name in MODEL_NAMES:
                model, elapsed = fit_model(
                    name,
                    train,
                )

            predictions = predict_candidate(
                name,
                validation,
                model,
            )

            metrics = evaluate_predictions(
                validation,
                predictions,
            )

            metrics["fold"] = fold
            metrics["training_seconds"] = elapsed

            results[name].append(metrics)

            print_metrics(name, metrics)

    return {
        name: {
            "folds": folds,
            "mean_mae": float(np.mean([fold["mae"] for fold in folds])),
            "std_mae": float(np.std([fold["mae"] for fold in folds])),
            "mean_rmse": float(np.mean([fold["rmse"] for fold in folds])),
        }
        for name, folds in results.items()
    }


def main() -> int:
    """Execute a reproducible forecasting experiment."""
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--partial",
        action="store_true",
        help="Run development-only validation.",
    )

    args = parser.parse_args()

    frame, path = load_dataset(partial=args.partial)

    splits = chronological_split(frame)

    print("\nTRAINING CONFIGURATION")
    print(f"Dataset: {path.name}")
    print(f"Records: {len(frame)}")
    print(f"Cities: {frame['city_id'].nunique()}")
    print(f"Features: {len(FEATURE_COLUMNS)}")
    print(f"Development only: {args.partial}")

    validation_results = run_validation(
        splits["train"],
        splits["validation"],
    )

    selected = select_best_candidate(validation_results)

    print(
        f"\nSELECTED CANDIDATE: {selected}",
        flush=True,
    )

    report = {
        "created_at_utc": (datetime.now(UTC).isoformat()),
        "dataset": path.name,
        "dataset_sha256": dataset_hash(path),
        "development_only": args.partial,
        "records": len(frame),
        "cities": int(frame["city_id"].nunique()),
        "forecast_horizon_hours": (FORECAST_HORIZON),
        "target": TARGET_COLUMN,
        "features": list(FEATURE_COLUMNS),
        "random_state": RANDOM_STATE,
        "selection_metric": "validation_mae",
        "selected_candidate": selected,
        "versions": {
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
        "validation": validation_results,
    }

    metrics_dir = ARTIFACT_DIR / "metrics"
    metrics_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    if args.partial:
        output = metrics_dir / "development_validation.json"

        output.write_text(
            json.dumps(
                report,
                indent=2,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        print("\nDevelopment validation complete.")
        print("No test evaluation or final model saved.")

        return 0

    report["backtesting"] = run_backtesting(
        frame,
        selected,
    )

    cutoff = pd.Timestamp(
        VALIDATION_END,
        tz="UTC",
    )

    development = frame.loc[
        (frame["timestamp_utc"] < cutoff) & (frame["target_timestamp_utc"] < cutoff)
    ].copy()

    final_model = None
    final_training_seconds = 0.0

    if selected in MODEL_NAMES:
        final_model, final_training_seconds = fit_model(
            selected,
            development,
        )

    report["final_training_records"] = len(development)

    report["final_training_seconds"] = final_training_seconds

    test = splits["test"]

    test_results = {}

    predictions_frame = test[
        [
            "city_id",
            "timestamp_utc",
            "target_timestamp_utc",
            TARGET_COLUMN,
        ]
    ].copy()

    test_candidates = tuple(
        dict.fromkeys(
            [
                *BASELINES,
                selected,
            ]
        )
    )

    print("\nFINAL HOLDOUT TEST RESULTS")

    for name in test_candidates:
        predictions = predict_candidate(
            name,
            test,
            final_model if name == selected else None,
        )

        metrics = evaluate_predictions(
            test,
            predictions,
        )

        test_results[name] = metrics

        predictions_frame[name] = predictions

        print_metrics(name, metrics)

    report["test"] = test_results

    models_dir = ARTIFACT_DIR / "models"
    models_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    bundle = {
        "model_name": selected,
        "pipeline": final_model,
        "feature_columns": list(FEATURE_COLUMNS),
        "forecast_horizon_hours": (FORECAST_HORIZON),
        "target": TARGET_COLUMN,
        "trained_before_utc": str(cutoff),
        "dataset_sha256": report["dataset_sha256"],
    }

    joblib.dump(
        bundle,
        models_dir / "forecasting_model.joblib",
        compress=3,
    )

    predictions_frame.to_csv(
        metrics_dir / "test_predictions.csv.gz",
        index=False,
        compression="gzip",
    )

    report_path = metrics_dir / "forecasting_metrics.json"

    report_path.write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\nTRAINING COMPLETE")
    print(f"Selected model: {selected}")
    print(f"Metrics saved: {report_path}")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
