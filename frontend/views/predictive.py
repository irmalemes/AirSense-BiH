"""Predictive environmental intelligence dashboard."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from frontend.api_client import (
    APIError,
    get_cities,
    get_explainability,
    get_forecast,
    get_model_metrics,
)
from frontend.components import show_api_error

GREEN = "#15573E"
EMERALD = "#287951"
SAGE = "#83A77D"
TEAL = "#216879"
GOLD = "#C49A43"
DARK = "#123F30"
GRID = "#E1E9DB"

MODEL_LABELS = {
    "persistence": "Persistence",
    "seasonal_naive": "Seasonal naive",
    "linear_regression": "Linear regression",
    "random_forest": "Random forest",
    "xgboost": "XGBoost",
}

MODEL_COLORS = {
    "Persistence": SAGE,
    "Seasonal naive": GOLD,
    "Linear regression": TEAL,
    "Random forest": EMERALD,
    "XGBoost": GREEN,
}

FEATURE_LABELS = {
    "pm25": "PM2.5 at origin",
    "pm10": "PM10 at origin",
    "co": "Carbon monoxide",
    "no2": "Nitrogen dioxide",
    "so2": "Sulphur dioxide",
    "o3": "Ozone",
    "month_cos": "Month (cosine)",
    "month_sin": "Month (sine)",
    "hour_cos": "Hour (cosine)",
    "hour_sin": "Hour (sine)",
    "surface_pressure": "Surface pressure",
    "temperature": "Temperature",
    "relative_humidity": "Relative humidity",
    "wind_direction_cos": "Wind direction (cosine)",
    "pm25_rolling_mean_168h": "PM2.5 weekly mean",
    "pm25_rolling_std_168h": "PM2.5 weekly variability",
    "pm25_rolling_mean_24h": "PM2.5 daily mean",
    "pm25_lag_48h": "PM2.5 lag 48h",
    "pm25_lag_168h": "PM2.5 lag 168h",
}


def model_label(name: str) -> str:
    """Return a readable model name."""
    return MODEL_LABELS.get(name, name.replace("_", " ").title())


def feature_label(name: str) -> str:
    """Return a readable feature name."""
    return FEATURE_LABELS.get(name, name.replace("_", " ").title())


def format_timestamp(value: str) -> str:
    """Format a timestamp explicitly in UTC."""
    timestamp = pd.to_datetime(value, utc=True)
    return timestamp.strftime("%d %b %Y, %H:%M UTC")


def format_metric(value: float | None, digits: int = 2) -> str:
    """Format an optional evaluation metric."""
    return "N/A" if value is None else f"{value:.{digits}f}"


def style_chart(
    figure: go.Figure,
    height: int = 380,
) -> go.Figure:
    """Apply the AirSense visual identity."""
    figure.update_layout(
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font={
            "family": "Arial, sans-serif",
            "size": 13,
            "color": DARK,
        },
        title_font={
            "family": "Georgia, serif",
            "size": 22,
            "color": DARK,
        },
        margin={"l": 30, "r": 30, "t": 75, "b": 45},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "x": 0,
        },
        hoverlabel={
            "bgcolor": "#FFFFFF",
            "font_color": DARK,
        },
    )

    figure.update_xaxes(
        gridcolor=GRID,
        zerolinecolor=GRID,
        title_font_color=DARK,
    )

    figure.update_yaxes(
        gridcolor=GRID,
        zerolinecolor=GRID,
        title_font_color=DARK,
    )

    return figure


def render_forecast(
    forecast: dict,
    city_name: str,
) -> None:
    """Display a historical-origin point forecast."""
    predicted = float(forecast["predicted_pm25"])
    current = float(forecast["current_pm25"])
    horizon = int(forecast["forecast_horizon_hours"])

    change = (predicted - current) / current * 100 if current > 0 else None

    change_text = (
        f"{change:+.1f}% relative to origin"
        if change is not None
        else "Relative change unavailable"
    )

    st.subheader(f"{city_name} / Forecast outlook")

    left, right = st.columns([1.25, 1])

    with left:
        st.markdown(
            f"""
            <div style="
                background: linear-gradient(
                    135deg, #123F30, #216B4B
                );
                border-radius: 8px;
                padding: 30px;
                min-height: 210px;
                color: #FFFFFF;
            ">
                <div style="
                    font-size: 12px;
                    letter-spacing: 2px;
                    font-weight: 700;
                    color: #C6DFC9;
                ">
                    {horizon}-HOUR-AHEAD ESTIMATE
                </div>
                <div style="
                    font-family: Georgia, serif;
                    font-size: 58px;
                    font-weight: 700;
                    line-height: 1.4;
                ">
                    {predicted:.1f}
                    <span style="font-size: 23px;">
                        &micro;g/m&sup3;
                    </span>
                </div>
                <div style="font-weight: 600;">
                    PM2.5 concentration
                </div>
                <div style="
                    color: #C6DFC9;
                    font-size: 13px;
                    margin-top: 12px;
                ">
                    Historical-origin prediction
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right:
        st.metric(
            "PM2.5 at forecast origin",
            f"{current:.1f} µg/m³",
        )

        st.metric(
            "Predicted concentration change",
            f"{predicted - current:+.1f} µg/m³",
            help=change_text,
        )

        st.caption(change_text)

    origin_col, target_col = st.columns(2)

    with origin_col:
        st.markdown("**Forecast origin**")
        st.write(format_timestamp(forecast["origin_timestamp_utc"]))

    with target_col:
        st.markdown("**Forecast target**")
        st.write(format_timestamp(forecast["target_timestamp_utc"]))

    st.caption(
        f"Model: {model_label(forecast['model_name'])} | "
        f"Target: {forecast['target_provider']} "
        f"{forecast['target_data_type']} PM2.5"
    )

    comparison = pd.DataFrame(
        {
            "Model": [
                model_label(forecast["model_name"]),
                "Persistence",
                "Seasonal naive",
            ],
            "PM2.5": [
                predicted,
                forecast["persistence_baseline"],
                forecast["seasonal_naive_baseline"],
            ],
        }
    )

    figure = px.bar(
        comparison,
        x="PM2.5",
        y="Model",
        color="Model",
        orientation="h",
        color_discrete_map=MODEL_COLORS,
        text="PM2.5",
        title="Forecast and baseline comparison",
    )

    figure.update_traces(
        texttemplate="%{x:.1f}",
        textposition="outside",
        cliponaxis=False,
    )

    figure.update_layout(showlegend=False)
    figure.update_yaxes(autorange="reversed", title=None)
    figure.update_xaxes(title="PM2.5 (µg/m³)", rangemode="tozero")

    st.plotly_chart(
        style_chart(figure, 330),
        use_container_width=True,
    )

    st.caption(
        "Persistence assumes the concentration remains unchanged. "
        "Seasonal naive uses the equivalent hour one week earlier."
    )


def render_model_performance(metrics: dict) -> None:
    """Display final holdout evaluation and baseline comparisons."""
    selected = metrics["selected_candidate"]
    test = metrics["test"]
    result = test[selected]

    st.subheader("Generalization performance")

    st.caption("Final chronological holdout / July–December 2025 / CAMS modelled PM2.5 target")

    columns = st.columns(4)

    columns[0].metric(
        "Mean absolute error",
        format_metric(result["mae"]),
    )

    columns[1].metric(
        "Root mean squared error",
        format_metric(result["rmse"]),
    )

    columns[2].metric(
        "R² score",
        format_metric(result["r2"], 4),
    )

    columns[3].metric(
        "Test predictions",
        f"{result['samples']:,}",
    )

    persistence = test["persistence"]
    skill = result.get("skill_vs_persistence")

    if skill is not None:
        st.markdown(f"**MAE improvement versus persistence:** {skill * 100:+.2f}%")

    if result["rmse"] > persistence["rmse"]:
        st.caption(
            "The selected model has a higher RMSE than "
            "persistence on the final holdout, indicating "
            "that larger prediction errors remain a limitation."
        )

    rows = []

    for name, values in test.items():
        rows.append(
            {
                "Model": model_label(name),
                "MAE": values["mae"],
                "RMSE": values["rmse"],
                "R²": values["r2"],
                "Bias": values["bias"],
                "Samples": values["samples"],
            }
        )

    table = pd.DataFrame(rows)

    chart_data = table.melt(
        id_vars="Model",
        value_vars=["MAE", "RMSE"],
        var_name="Metric",
        value_name="Error",
    )

    figure = px.bar(
        chart_data,
        x="Model",
        y="Error",
        color="Metric",
        barmode="group",
        color_discrete_map={
            "MAE": GREEN,
            "RMSE": SAGE,
        },
        title="Holdout error comparison",
    )

    figure.update_xaxes(title=None)
    figure.update_yaxes(title="Error (µg/m³)")

    st.plotly_chart(
        style_chart(figure),
        use_container_width=True,
    )

    st.dataframe(
        table.round(4),
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "MAE and RMSE are expressed in µg/m³. "
        "Lower error is better. Bias is prediction minus target."
    )


def render_validation(metrics: dict) -> None:
    """Compare all forecasting candidates on validation data."""
    st.subheader("Model selection laboratory")

    st.caption(
        "Five candidates evaluated on the same chronological "
        "validation period. Selection criterion: lowest MAE."
    )

    rows = []

    for name, values in metrics["validation"].items():
        rows.append(
            {
                "Model": model_label(name),
                "MAE": values["mae"],
                "RMSE": values["rmse"],
                "R²": values["r2"],
                "Training seconds": values["training_seconds"],
            }
        )

    table = pd.DataFrame(rows).sort_values("MAE")

    figure = px.bar(
        table,
        x="MAE",
        y="Model",
        color="Model",
        orientation="h",
        text="MAE",
        color_discrete_map=MODEL_COLORS,
        title="Validation MAE by candidate",
    )

    figure.update_traces(
        texttemplate="%{x:.2f}",
        textposition="outside",
        cliponaxis=False,
    )

    figure.update_layout(showlegend=False)
    figure.update_yaxes(autorange="reversed", title=None)
    figure.update_xaxes(title="MAE (µg/m³)", rangemode="tozero")

    st.plotly_chart(
        style_chart(figure),
        use_container_width=True,
    )

    st.dataframe(
        table.round(4),
        hide_index=True,
        use_container_width=True,
    )

    st.success(
        f"Selected candidate: {model_label(metrics['selected_candidate'])} based on validation MAE."
    )


def render_backtesting(metrics: dict) -> None:
    """Display expanding-window temporal robustness."""
    st.subheader("Temporal robustness")

    st.caption("Three expanding-window folds with chronological training and validation periods.")

    rows = []

    for name, values in metrics["backtesting"].items():
        for fold in values["folds"]:
            rows.append(
                {
                    "Model": model_label(name),
                    "Fold": f"Fold {fold['fold']}",
                    "MAE": fold["mae"],
                    "RMSE": fold["rmse"],
                }
            )

    table = pd.DataFrame(rows)

    figure = px.line(
        table,
        x="Fold",
        y="MAE",
        color="Model",
        markers=True,
        color_discrete_map=MODEL_COLORS,
        title="Expanding-window backtesting",
    )

    figure.update_traces(
        line_width=3,
        marker_size=9,
    )

    figure.update_xaxes(title=None)
    figure.update_yaxes(title="MAE (µg/m³)")

    st.plotly_chart(
        style_chart(figure),
        use_container_width=True,
    )

    summary = pd.DataFrame(
        [
            {
                "Model": model_label(name),
                "Mean MAE": values["mean_mae"],
                "MAE standard deviation": values["std_mae"],
                "Mean RMSE": values["mean_rmse"],
            }
            for name, values in metrics["backtesting"].items()
        ]
    )

    st.dataframe(
        summary.round(4),
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Backtesting illustrates performance across changing "
        "historical periods. These folds are not an additional "
        "independent holdout after model selection."
    )


def render_city_performance(
    metrics: dict,
    city_names: dict,
) -> None:
    """Display geographical variation in model performance."""
    st.subheader("Geographical generalization")

    selected = metrics["selected_candidate"]
    test = metrics["test"]
    rows = []

    for city_id, values in test[selected]["per_city"].items():
        baseline = test["persistence"]["per_city"][city_id]
        baseline_mae = baseline["mae"]

        skill = (1 - values["mae"] / baseline_mae) * 100 if baseline_mae > 0 else None

        rows.append(
            {
                "City": city_names.get(city_id, city_id),
                "Model MAE": values["mae"],
                "Persistence MAE": baseline_mae,
                "RMSE": values["rmse"],
                "R²": values["r2"],
                "MAE skill (%)": skill,
            }
        )

    table = pd.DataFrame(rows).sort_values("Model MAE")

    chart_data = table.melt(
        id_vars="City",
        value_vars=["Model MAE", "Persistence MAE"],
        var_name="Candidate",
        value_name="MAE",
    )

    figure = px.bar(
        chart_data,
        x="City",
        y="MAE",
        color="Candidate",
        barmode="group",
        color_discrete_map={
            "Model MAE": GREEN,
            "Persistence MAE": SAGE,
        },
        title="Forecasting error across cities",
    )

    figure.update_xaxes(title=None)
    figure.update_yaxes(title="MAE (µg/m³)")

    st.plotly_chart(
        style_chart(figure, 420),
        use_container_width=True,
    )

    st.dataframe(
        table.round(3),
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Positive MAE skill indicates improvement over persistence. "
        "All cities are evaluated on future periods, not unseen cities."
    )


def render_explainability(explanation: dict) -> None:
    """Display global SHAP feature importance."""
    st.subheader("Inside the model")

    if not explanation.get("shap_applicable"):
        st.info("SHAP explanations are unavailable for this model.")
        return

    columns = st.columns(3)

    columns[0].metric(
        "Explanation method",
        explanation["method"],
    )

    columns[1].metric(
        "Explained predictions",
        explanation["explained_records"],
    )

    columns[2].metric(
        "Transformed features",
        explanation["transformed_features"],
    )

    features = pd.DataFrame(explanation["top_features"])

    features["Feature"] = features["feature"].map(feature_label)

    features = features.sort_values(
        "mean_abs_shap",
        ascending=False,
    )

    figure = px.bar(
        features,
        x="mean_abs_shap",
        y="Feature",
        orientation="h",
        color="mean_abs_shap",
        color_continuous_scale=[
            "#B9D5AE",
            "#5B9B70",
            GREEN,
        ],
        text="mean_abs_shap",
        title="Global feature importance",
    )

    figure.update_traces(
        texttemplate="%{x:.2f}",
        textposition="outside",
        cliponaxis=False,
    )

    figure.update_layout(coloraxis_showscale=False)
    figure.update_yaxes(autorange="reversed", title=None)
    figure.update_xaxes(
        title="Mean absolute SHAP value (µg/m³)",
        rangemode="tozero",
    )

    st.plotly_chart(
        style_chart(figure, 620),
        use_container_width=True,
    )

    st.markdown("**How to interpret this chart**")

    st.write(
        "Larger mean absolute SHAP values indicate features "
        "with greater average influence on the model's output "
        "across the explained sample."
    )

    st.caption(explanation["interpretation"])


def render_methodology(metrics: dict) -> None:
    """Document modelling assumptions and limitations."""
    st.subheader("Methodology and limitations")

    columns = st.columns(4)

    columns[0].metric(
        "Feature records",
        f"{metrics['records']:,}",
    )

    columns[1].metric(
        "Cities",
        metrics["cities"],
    )

    columns[2].metric(
        "Input features",
        len(metrics["features"]),
    )

    columns[3].metric(
        "Forecast horizon",
        f"{metrics['forecast_horizon_hours']}h",
    )

    with st.expander("Training and evaluation design"):
        st.markdown(
            """
            - **Training:** January–December 2024.
            - **Validation:** January–June 2025.
            - **Final holdout:** July–December 2025.
            - **Model selection:** Lowest validation MAE.
            - **Final fitting:** Combined development period.
            - **Leakage prevention:** Chronological splits and
              target timestamps restricted to their own periods.
            - **Feature engineering:** Historical lags, rolling
              statistics, atmospheric variables and cyclical
              temporal encodings.
            """
        )

    with st.expander("Scientific and operational limitations"):
        st.markdown(
            """
            - Predictions estimate CAMS modelled PM2.5,
              not ground-level station measurements.
            - The forecast is a single point estimate at t+24h,
              not a sequence of 24 hourly predictions.
            - Historical reanalysis inputs do not establish
              real-time operational availability.
            - No future observed weather is used as a predictor.
            - Prediction intervals have not been calibrated.
            - SHAP explanations describe model behaviour,
              not causal environmental relationships.
            """
        )


def render() -> None:
    """Render the predictive intelligence page."""
    st.caption("03 / PREDICTIVE ENVIRONMENTAL INTELLIGENCE")

    st.title("Anticipating the atmosphere.")

    st.write(
        "Explore machine learning forecasts, temporal "
        "generalization and the environmental signals "
        "behind predicted particulate matter concentrations."
    )

    st.info(
        "Historical-origin forecasting demonstration. "
        "Predictions are not live air quality forecasts "
        "or public health advisories."
    )

    try:
        cities = get_cities()
        metrics = get_model_metrics()
    except APIError as error:
        show_api_error(error)
        return

    city_names = {city["id"]: city["name"] for city in cities}

    if not city_names:
        st.warning("No configured cities are available.")
        return

    city_ids = list(city_names)

    default_index = city_ids.index("sarajevo") if "sarajevo" in city_ids else 0

    city_id = st.selectbox(
        "Forecast location",
        options=city_ids,
        index=default_index,
        format_func=lambda value: city_names[value],
        key="forecast_city",
    )

    try:
        forecast = get_forecast(city_id)
    except APIError as error:
        show_api_error(error)
    else:
        render_forecast(
            forecast,
            city_names[city_id],
        )

    st.divider()
    render_model_performance(metrics)

    st.divider()
    render_validation(metrics)

    st.divider()
    render_backtesting(metrics)

    st.divider()
    render_city_performance(metrics, city_names)

    st.divider()

    try:
        explanation = get_explainability()
    except APIError as error:
        show_api_error(error)
    else:
        render_explainability(explanation)

    st.divider()
    render_methodology(metrics)


render_predictive = render
