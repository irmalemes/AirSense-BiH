"""Detailed environmental intelligence for individual cities."""

from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from frontend.analytics_utils import (
    HISTORICAL_END,
    HISTORICAL_START,
    POLLUTANTS,
    comparison_metrics,
    complete_periods,
    prepare_time_series,
    records_frame,
    validate_date_range,
    weighted_mean,
)
from frontend.api_client import (
    APIError,
    get_cities,
    get_coverage,
    get_history,
)
from frontend.components import (
    format_concentration,
    format_number,
    show_api_error,
)
from frontend.theme import (
    PRIMARY,
    SECONDARY,
    WARNING,
    style_figure,
)


def render_profile(
    frame: pd.DataFrame,
    coverage: dict,
) -> None:
    """Render the selected city's environmental indicators."""
    columns = st.columns(4)

    columns[0].metric(
        "Mean PM2.5",
        format_concentration(weighted_mean(frame, "pm25_mean")),
    )

    columns[1].metric(
        "Mean PM10",
        format_concentration(weighted_mean(frame, "pm10_mean")),
    )

    columns[2].metric(
        "Highest hourly PM2.5",
        format_concentration(float(frame["pm25_max"].max())),
    )

    columns[3].metric(
        "Historical coverage",
        f"{coverage['coverage_pct']:.2f}%",
    )

    st.caption(
        "Concentration indicators describe the selected "
        "complete daily periods. Coverage describes "
        "the full historical dataset."
    )


def render_pollutant_trends(
    frame: pd.DataFrame,
) -> None:
    """Render daily pollutant concentration trends."""
    st.subheader("Atmospheric composition")

    pollutant = st.selectbox(
        "Select pollutant",
        list(POLLUTANTS),
        key="city_pollutant",
    )

    column = f"{POLLUTANTS[pollutant]}_mean"

    figure = px.line(
        frame,
        x="date_utc",
        y=column,
        labels={
            "date_utc": "Date (UTC)",
            column: f"{pollutant} (µg/m³)",
        },
        title=f"Daily mean {pollutant}",
        color_discrete_sequence=[PRIMARY],
    )

    figure.update_traces(
        line={"width": 2},
        connectgaps=False,
    )

    st.plotly_chart(
        style_figure(figure),
        use_container_width=True,
    )

    if pollutant == "PM2.5":
        figure = go.Figure()

        figure.add_trace(
            go.Scatter(
                x=frame["date_utc"],
                y=frame["pm25_max"],
                name="Daily maximum",
                line={"width": 0},
            )
        )

        figure.add_trace(
            go.Scatter(
                x=frame["date_utc"],
                y=frame["pm25_min"],
                name="Daily minimum",
                fill="tonexty",
                fillcolor="rgba(38,119,77,0.15)",
                line={"width": 0},
            )
        )

        figure.add_trace(
            go.Scatter(
                x=frame["date_utc"],
                y=frame["pm25_mean"],
                name="Daily mean",
                line={
                    "color": PRIMARY,
                    "width": 2,
                },
            )
        )

        figure.update_layout(
            title="Daily PM2.5 variability",
            yaxis_title="PM2.5 (µg/m³)",
            xaxis_title="Date (UTC)",
        )

        st.plotly_chart(
            style_figure(figure),
            use_container_width=True,
        )


def render_weather(
    frame: pd.DataFrame,
) -> None:
    """Render meteorological context."""
    st.subheader("Meteorological context")

    left, right = st.columns(2)

    with left:
        figure = px.line(
            frame,
            x="date_utc",
            y="temperature_mean",
            title="Daily temperature",
            labels={
                "date_utc": "Date (UTC)",
                "temperature_mean": "Temperature (°C)",
            },
            color_discrete_sequence=[WARNING],
        )

        st.plotly_chart(
            style_figure(figure, height=350),
            use_container_width=True,
        )

    with right:
        figure = px.line(
            frame,
            x="date_utc",
            y="humidity_mean",
            title="Relative humidity",
            labels={
                "date_utc": "Date (UTC)",
                "humidity_mean": "Humidity (%)",
            },
            color_discrete_sequence=[SECONDARY],
        )

        st.plotly_chart(
            style_figure(figure, height=350),
            use_container_width=True,
        )

    figure = px.scatter(
        frame,
        x="wind_speed_mean",
        y="pm25_mean",
        color="temperature_mean",
        color_continuous_scale="Tealgrn",
        hover_data=["date_utc"],
        title="Wind, temperature and particulate matter",
        labels={
            "wind_speed_mean": "Wind speed (km/h)",
            "pm25_mean": "PM2.5 (µg/m³)",
            "temperature_mean": "Temperature (°C)",
        },
    )

    st.plotly_chart(
        style_figure(figure),
        use_container_width=True,
    )

    st.caption("Exploratory relationships do not establish causal effects.")


def render_comparison(
    city_id: str,
    start_date: date,
    end_date: date,
) -> None:
    """Compare modelled and observed PM2.5."""
    st.subheader("Modelled versus observed")

    st.caption("CAMS estimates compared with available OpenAQ station measurements.")

    try:
        payload = get_history(
            city_id,
            "comparison",
            start_date.isoformat(),
            end_date.isoformat(),
        )

    except APIError as exc:
        show_api_error(exc)
        return

    frame = records_frame(payload)

    if frame.empty:
        st.info("No matched station measurements are available for this city and period.")
        return

    frame = prepare_time_series(
        frame,
        "timestamp_utc",
    )

    metrics = comparison_metrics(frame)

    if not metrics["matched_hours"]:
        st.info("No valid matched measurements.")
        return

    columns = st.columns(4)

    columns[0].metric(
        "Matched hours",
        format_number(metrics["matched_hours"]),
    )

    columns[1].metric(
        "MAE",
        format_concentration(metrics["mae"]),
    )

    columns[2].metric(
        "RMSE",
        format_concentration(metrics["rmse"]),
    )

    columns[3].metric(
        "Mean bias",
        format_concentration(metrics["bias"]),
    )

    figure = px.scatter(
        frame,
        x="observed_pm25",
        y="modelled_pm25",
        title="Station agreement",
        labels={
            "observed_pm25": "Observed PM2.5 (µg/m³)",
            "modelled_pm25": "Modelled PM2.5 (µg/m³)",
        },
        color_discrete_sequence=[PRIMARY],
        hover_data=["timestamp_utc"],
    )

    maximum = float(frame[["observed_pm25", "modelled_pm25"]].max().max())

    figure.add_shape(
        type="line",
        x0=0,
        y0=0,
        x1=maximum,
        y1=maximum,
        line={
            "color": "#829EAB",
            "dash": "dash",
        },
    )

    figure.update_yaxes(
        scaleanchor="x",
        scaleratio=1,
    )

    st.plotly_chart(
        style_figure(figure, height=500),
        use_container_width=True,
    )

    st.warning(
        "Station measurements and gridded model "
        "estimates represent different spatial scales. "
        "These agreement metrics are not forecasting "
        "model performance metrics."
    )

    with st.expander("Matched station records"):
        st.dataframe(
            frame,
            hide_index=True,
            use_container_width=True,
        )


def render() -> None:
    """Render the City Explorer workspace."""
    st.caption("01 / LOCAL ENVIRONMENTAL INTELLIGENCE")
    st.title("Explore a city")

    st.write(
        "Investigate atmospheric composition, weather "
        "conditions and historical environmental patterns."
    )

    try:
        cities = records_frame(get_cities())
        coverage = get_coverage()

    except APIError as exc:
        show_api_error(exc)
        return

    if cities.empty:
        st.info("No configured cities are available.")
        return

    coverage_lookup = {row["city_id"]: row for row in coverage["records"]}

    id_column = "city_id" if "city_id" in cities else "id"

    name_column = "city_name" if "city_name" in cities else "name"

    city_names = dict(
        zip(
            cities[id_column],
            cities[name_column],
            strict=True,
        )
    )

    controls = st.columns([2, 1, 1])

    city_id = controls[0].selectbox(
        "City",
        list(city_names),
        format_func=city_names.get,
        key="explorer_city",
    )

    start_date = controls[1].date_input(
        "From",
        value=date(2025, 1, 1),
        min_value=HISTORICAL_START,
        max_value=HISTORICAL_END,
        key="explorer_start",
    )

    end_date = controls[2].date_input(
        "To",
        value=HISTORICAL_END,
        min_value=HISTORICAL_START,
        max_value=HISTORICAL_END,
        key="explorer_end",
    )

    if not validate_date_range(
        start_date,
        end_date,
    ):
        st.error("Select a valid date range.")
        return

    st.divider()
    st.header(city_names[city_id])

    try:
        payload = get_history(
            city_id,
            "daily",
            start_date.isoformat(),
            end_date.isoformat(),
        )

    except APIError as exc:
        show_api_error(exc)
        return

    frame = records_frame(payload)

    if frame.empty:
        st.info("No historical records are available for the selected period.")
        return

    frame = prepare_time_series(
        frame,
        "date_utc",
    )

    original_count = len(frame)
    frame = complete_periods(frame)

    if frame.empty:
        st.warning("No complete daily periods are available.")
        return

    if len(frame) < original_count:
        st.warning("Incomplete daily periods were excluded from the environmental analysis.")

    expected_days = (end_date - start_date).days + 1

    st.caption(
        f"{len(frame):,} complete daily periods "
        f"out of {expected_days:,} requested. "
        "CAMS modelled air quality and ERA5 reanalysis."
    )

    render_profile(
        frame,
        coverage_lookup[city_id],
    )

    # Preserve missing calendar days as chart gaps.
    timeline = pd.date_range(
        start_date,
        end_date,
        freq="D",
        tz="UTC",
    )

    chart_frame = (
        frame.set_index("date_utc").reindex(timeline).rename_axis("date_utc").reset_index()
    )

    st.divider()
    render_pollutant_trends(chart_frame)

    st.divider()
    render_weather(chart_frame)

    st.divider()
    render_comparison(
        city_id,
        start_date,
        end_date,
    )

    with st.expander("Daily environmental records"):
        st.dataframe(
            frame,
            hide_index=True,
            use_container_width=True,
        )

        st.download_button(
            "Download daily data",
            frame.to_csv(index=False),
            file_name=f"{city_id}_daily.csv",
            mime="text/csv",
        )
