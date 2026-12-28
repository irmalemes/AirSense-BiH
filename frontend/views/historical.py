"""Multi-city historical and seasonal environmental analytics."""

import calendar

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.analytics_utils import (
    HISTORICAL_END,
    HISTORICAL_START,
    POLLUTANTS,
    complete_periods,
    monthly_climatology,
    prepare_time_series,
    records_frame,
    weighted_mean,
)
from frontend.api_client import (
    APIError,
    get_cities,
    get_history,
)
from frontend.components import show_api_error
from frontend.theme import (
    CHART_COLORS,
    style_figure,
)


def render_trends(
    frame: pd.DataFrame,
    column: str,
    pollutant: str,
) -> None:
    """Render multi-city monthly trends."""
    st.subheader("Long-term concentration trends")

    figure = px.line(
        frame,
        x="month_utc",
        y=column,
        color="city_name",
        markers=True,
        color_discrete_sequence=CHART_COLORS,
        labels={
            "month_utc": "Month (UTC)",
            column: f"{pollutant} (µg/m³)",
            "city_name": "City",
        },
    )

    figure.update_traces(
        connectgaps=False,
        line={"width": 2.5},
    )

    st.plotly_chart(
        style_figure(figure, height=480),
        use_container_width=True,
    )


def render_seasonality(
    frame: pd.DataFrame,
    column: str,
    pollutant: str,
) -> None:
    """Render calendar-month environmental patterns."""
    st.subheader("Seasonal patterns")

    profiles = []

    for city, group in frame.groupby("city_name"):
        profile = monthly_climatology(
            group,
            column,
        )

        profile["city_name"] = city
        profiles.append(profile)

    seasonal = pd.concat(
        profiles,
        ignore_index=True,
    )

    seasonal["month_name"] = seasonal["month"].map(lambda month: calendar.month_abbr[month])

    figure = px.bar(
        seasonal,
        x="month_name",
        y="mean",
        color="city_name",
        barmode="group",
        color_discrete_sequence=CHART_COLORS,
        category_orders={
            "month_name": list(calendar.month_abbr)[1:],
        },
        labels={
            "month_name": "Calendar month",
            "mean": f"{pollutant} (µg/m³)",
            "city_name": "City",
        },
    )

    st.plotly_chart(
        style_figure(figure, height=420),
        use_container_width=True,
    )

    st.caption(
        "Calendar-month averages across available "
        "complete months in 2024–2025. "
        "This is a two-year seasonal profile, "
        "not a long-term climate normal."
    )


def render_heatmap(
    frame: pd.DataFrame,
    column: str,
    pollutant: str,
) -> None:
    """Render a monthly concentration matrix."""
    st.subheader("Environmental concentration matrix")

    matrix_frame = frame.copy()

    matrix_frame["period"] = matrix_frame["month_utc"].dt.strftime("%Y-%m")

    matrix = matrix_frame.pivot(
        index="city_name",
        columns="period",
        values=column,
    )

    figure = px.imshow(
        matrix,
        aspect="auto",
        color_continuous_scale=[
            "#EDF3E8",
            "#83AA75",
            "#26774D",
            "#145A3C",
            "#C49A42",
        ],
        labels={
            "x": "Month",
            "y": "City",
            "color": "µg/m³",
        },
        title=f"Monthly mean {pollutant}",
    )

    figure.update_xaxes(
        tickangle=-45,
    )

    st.plotly_chart(
        style_figure(figure, height=420),
        use_container_width=True,
    )

    st.caption("Blank cells indicate missing or excluded periods.")


def render_summary(
    frame: pd.DataFrame,
    column: str,
    pollutant: str,
) -> None:
    """Render coverage-aware city summaries."""
    st.subheader("Comparative environmental summary")

    rows = []

    for city, group in frame.groupby("city_name"):
        valid = group.dropna(subset=[column])

        rows.append(
            {
                "City": city,
                "Weighted mean": weighted_mean(
                    valid,
                    column,
                ),
                "Complete months": len(valid),
                "Available hours": int(valid["available_hours"].sum()),
            }
        )

    summary = pd.DataFrame(rows)

    st.dataframe(
        summary,
        hide_index=True,
        use_container_width=True,
        column_config={
            "Weighted mean": (
                st.column_config.NumberColumn(
                    f"Mean {pollutant} (µg/m³)",
                    format="%.2f",
                )
            ),
        },
    )

    st.caption(
        "City means are weighted by available hours. "
        "Different available periods may affect comparisons."
    )


def render() -> None:
    """Render the historical analytics workspace."""
    st.caption("02 / LONGITUDINAL ENVIRONMENTAL INTELLIGENCE")

    st.title("Patterns across time.")

    st.write("Compare historical pollutant concentrations and seasonal patterns across cities.")

    try:
        cities = records_frame(get_cities())

    except APIError as exc:
        show_api_error(exc)
        return

    if cities.empty:
        st.info("No configured cities are available.")
        return

    id_column = "city_id" if "city_id" in cities else "id"

    name_column = "city_name" if "city_name" in cities else "name"

    city_names = dict(
        zip(
            cities[id_column],
            cities[name_column],
            strict=True,
        )
    )

    defaults = [
        city_id
        for city_id in (
            "sarajevo",
            "tuzla",
            "zenica",
        )
        if city_id in city_names
    ]

    left, right = st.columns([2, 1])

    selected = left.multiselect(
        "Cities",
        list(city_names),
        default=defaults,
        format_func=city_names.get,
        key="historical_cities",
    )

    pollutant = right.selectbox(
        "Pollutant",
        list(POLLUTANTS),
        key="historical_pollutant",
    )

    if not selected:
        st.info("Select at least one city.")
        return

    column = f"{POLLUTANTS[pollutant]}_mean"

    frames = []

    timeline = pd.date_range(
        HISTORICAL_START,
        HISTORICAL_END,
        freq="MS",
        tz="UTC",
    )

    with st.spinner("Loading historical analytics..."):
        for city_id in selected:
            try:
                payload = get_history(
                    city_id,
                    "monthly",
                    HISTORICAL_START.isoformat(),
                    HISTORICAL_END.isoformat(),
                )

            except APIError as exc:
                show_api_error(exc)
                continue

            frame = records_frame(payload)

            if frame.empty:
                st.warning(f"No monthly data for {city_names[city_id]}.")
                continue

            frame = prepare_time_series(
                frame,
                "month_utc",
            )

            frame = complete_periods(frame)

            if frame.empty:
                continue

            frame = (
                frame.set_index("month_utc")
                .reindex(timeline)
                .rename_axis("month_utc")
                .reset_index()
            )

            frame["city_name"] = city_names[city_id]
            frames.append(frame)

    if not frames:
        st.info("No complete monthly records are available.")
        return

    frame = pd.concat(
        frames,
        ignore_index=True,
    )

    st.caption(
        "January 2024 – December 2025 / "
        "Complete monthly periods only / "
        "CAMS modelled concentrations."
    )

    st.divider()
    render_trends(frame, column, pollutant)

    st.divider()
    render_seasonality(frame, column, pollutant)

    st.divider()
    render_heatmap(frame, column, pollutant)

    st.divider()
    render_summary(frame, column, pollutant)

    st.download_button(
        "Download monthly analytics",
        frame.dropna(subset=[column]).to_csv(index=False),
        file_name="airsense_monthly_analytics.csv",
        mime="text/csv",
    )
