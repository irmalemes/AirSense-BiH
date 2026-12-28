"""Statistical and machine learning pollution anomaly detection."""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from airsense.ml.features import RAW_FEATURE_COLUMNS

ROLLING_WINDOW = 168
Z_SCORE_THRESHOLD = 3.0
CONTAMINATION = 0.01
RANDOM_STATE = 42

ANOMALY_FEATURES = tuple(column for column in RAW_FEATURE_COLUMNS if column != "wind_direction")


def detect_statistical_anomalies(
    frame: pd.DataFrame,
    window: int = ROLLING_WINDOW,
    threshold: float = Z_SCORE_THRESHOLD,
) -> pd.DataFrame:
    """Detect high PM2.5 anomalies using historical statistics."""
    if window < 2:
        raise ValueError("Window must be at least two hours.")

    if threshold <= 0:
        raise ValueError("Threshold must be positive.")

    data = frame.copy()

    data["timestamp_utc"] = pd.to_datetime(
        data["timestamp_utc"],
        utc=True,
    )

    if data.duplicated(["city_id", "timestamp_utc"]).any():
        raise ValueError("Duplicate city-hour records.")

    if data.empty:
        raise ValueError("Anomaly dataset is empty.")

    parts = []

    for city_id, group in data.groupby(
        "city_id",
        sort=True,
    ):
        city = group.sort_values("timestamp_utc").set_index("timestamp_utc")

        original_index = city.index

        city = city.asfreq("h")
        city["city_id"] = city_id

        history = city["pm25"].shift(1)

        rolling = history.rolling(
            window=window,
            min_periods=window,
        )

        city["rolling_mean"] = rolling.mean()

        city["rolling_std"] = rolling.std(ddof=0)

        denominator = city["rolling_std"].replace(0, np.nan)

        city["z_score"] = (city["pm25"] - city["rolling_mean"]) / denominator

        city["upper_threshold"] = city["rolling_mean"] + threshold * city["rolling_std"]

        city["statistical_evaluable"] = city["z_score"].notna()

        city["statistical_anomaly"] = city["z_score"] >= threshold

        city = city.loc[original_index]

        parts.append(city.reset_index())

    return pd.concat(
        parts,
        ignore_index=True,
    )


def fit_isolation_forest(
    train: pd.DataFrame,
    contamination: float = CONTAMINATION,
) -> IsolationForest:
    """Fit an anomaly detector using reference-period data."""
    if not 0 < contamination <= 0.5:
        raise ValueError("Invalid contamination value.")

    if len(train) < 10:
        raise ValueError("Insufficient reference data.")

    model = IsolationForest(
        n_estimators=150,
        contamination=contamination,
        max_samples="auto",
        random_state=RANDOM_STATE,
        n_jobs=2,
    )

    model.fit(train.loc[:, list(ANOMALY_FEATURES)])

    return model


def score_isolation_forest(
    model: IsolationForest,
    frame: pd.DataFrame,
) -> pd.DataFrame:
    """Score new observations with a fitted detector."""
    result = frame.copy()

    predictors = result.loc[:, list(ANOMALY_FEATURES)]

    result["isolation_score"] = -model.decision_function(predictors)

    result["isolation_anomaly"] = model.predict(predictors) == -1

    return result


def detect_city_anomalies(
    frame: pd.DataFrame,
    reference_end: str = "2025-01-01",
) -> tuple[pd.DataFrame, dict]:
    """Fit city-specific detectors and score later observations."""
    statistical = detect_statistical_anomalies(frame)

    cutoff = pd.Timestamp(
        reference_end,
        tz="UTC",
    )

    parts = []
    models = {}

    for city_id, city in statistical.groupby(
        "city_id",
        sort=True,
    ):
        train = city.loc[city["timestamp_utc"] < cutoff]

        evaluation = city.loc[city["timestamp_utc"] >= cutoff].copy()

        if evaluation.empty:
            continue

        model = fit_isolation_forest(train)

        models[city_id] = model

        scored = score_isolation_forest(
            model,
            evaluation,
        )

        scored["combined_anomaly"] = scored["statistical_anomaly"] | scored["isolation_anomaly"]

        scored["agreement_anomaly"] = scored["statistical_anomaly"] & scored["isolation_anomaly"]

        parts.append(scored)

    if not parts:
        raise ValueError("No anomaly evaluation records.")

    result = pd.concat(
        parts,
        ignore_index=True,
    )

    return result.sort_values(["city_id", "timestamp_utc"]).reset_index(drop=True), models


def summarize_anomalies(
    frame: pd.DataFrame,
) -> dict:
    """Summarize detected events without claiming ground truth."""
    summary = {
        "records": int(len(frame)),
        "statistical_evaluable_records": int(frame["statistical_evaluable"].sum()),
        "statistical_anomalies": int(frame["statistical_anomaly"].sum()),
        "isolation_anomalies": int(frame["isolation_anomaly"].sum()),
        "combined_anomalies": int(frame["combined_anomaly"].sum()),
        "agreement_anomalies": int(frame["agreement_anomaly"].sum()),
    }

    summary["combined_anomaly_rate_pct"] = (
        100 * summary["combined_anomalies"] / len(frame) if len(frame) else 0.0
    )

    return summary
