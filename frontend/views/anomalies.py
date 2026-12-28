"""Environmental anomaly detection workspace."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from frontend.api_client import APIError, get_anomaly_summary, get_json

GREEN = "#15583F"
DARK_GREEN = "#103D2D"
AMBER = "#C49A42"
TEAL = "#216B7A"
RED = "#B45345"
MUTED = "#789080"
GRID = "#E2E9DF"

CITY_NAMES = {
    "sarajevo": "Sarajevo",
    "tuzla": "Tuzla",
    "zenica": "Zenica",
    "banja_luka": "Banja Luka",
    "mostar": "Mostar",
    "vitez": "Vitez",
    "travnik": "Travnik",
    "bihac": "Bihać",
    "visoko": "Visoko",
    "kakanj": "Kakanj",
}

METHOD_COLORS = {
    "Statistical only": AMBER,
    "Isolation Forest only": TEAL,
    "Both methods": RED,
}


@st.cache_data(ttl=300, show_spinner=False)
def load_anomaly_records(city_id: str) -> pd.DataFrame:
    """Retrieve all evaluation records using API pagination."""
    records = []
    offset = 0

    while True:
        response = get_json(
            f"/api/v1/cities/{city_id}/anomalies",
            {
                "flagged_only": False,
                "offset": offset,
            },
        )

        batch = response.get("records", [])
        records.extend(batch)

        if not response.get("has_more", False):
            break

        if not batch:
            raise ValueError("Anomaly pagination returned an empty page.")

        offset += len(batch)

    frame = pd.DataFrame(records)

    if not frame.empty:
        frame["timestamp_utc"] = pd.to_datetime(
            frame["timestamp_utc"],
            utc=True,
        )

        if frame["timestamp_utc"].duplicated().any():
            raise ValueError("Duplicate anomaly timestamps returned by API.")

        frame = frame.sort_values("timestamp_utc").reset_index(drop=True)

    return frame


def style_chart(
    figure: go.Figure,
    title: str,
    height: int = 420,
) -> go.Figure:
    """Apply the environmental observatory chart style."""
    figure.update_layout(
        title={
            "text": f"<b>{title}</b>",
            "font": {
                "family": "Georgia",
                "size": 23,
                "color": DARK_GREEN,
            },
        },
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font={
            "family": "Arial",
            "color": DARK_GREEN,
            "size": 12,
        },
        margin={"l": 55, "r": 30, "t": 90, "b": 55},
        legend={
            "orientation": "h",
            "y": 1.03,
            "x": 0,
        },
        hoverlabel={"bgcolor": "#FFFFFF"},
    )

    figure.update_xaxes(
        showgrid=False,
        linecolor=GRID,
    )

    figure.update_yaxes(
        gridcolor=GRID,
        zerolinecolor=GRID,
    )

    return figure


def classify_method(frame: pd.DataFrame) -> pd.DataFrame:
    """Identify which detection method flagged each record."""
    result = frame.copy()

    result["detection_method"] = "Not flagged"

    result.loc[
        result["statistical_anomaly"],
        "detection_method",
    ] = "Statistical only"

    result.loc[
        result["isolation_anomaly"],
        "detection_method",
    ] = "Isolation Forest only"

    result.loc[
        result["agreement_anomaly"],
        "detection_method",
    ] = "Both methods"

    return result


def render_metrics(frame: pd.DataFrame) -> None:
    """Display anomaly counts for the selected evaluation period."""
    statistical = int(frame["statistical_anomaly"].sum())
    isolation = int(frame["isolation_anomaly"].sum())
    combined = int(frame["combined_anomaly"].sum())
    agreement = int(frame["agreement_anomaly"].sum())

    columns = st.columns(4)

    columns[0].metric("Statistical anomalies", f"{statistical:,}")
    columns[1].metric("Isolation Forest", f"{isolation:,}")
    columns[2].metric("Unique flagged hours", f"{combined:,}")
    columns[3].metric("Method agreement", f"{agreement:,}")

    rate = combined / len(frame) * 100 if len(frame) else 0

    st.caption(
        f"{combined:,} of {len(frame):,} evaluated hours flagged "
        f"({rate:.2f}%). Counts from individual methods may overlap."
    )


def render_timeline(frame: pd.DataFrame) -> None:
    """Visualize PM2.5, historical thresholds and anomaly candidates."""
    figure = go.Figure()

    figure.add_trace(
        go.Scatter(
            x=frame["timestamp_utc"],
            y=frame["pm25"],
            mode="lines",
            name="PM2.5",
            line={"color": GREEN, "width": 1.5},
            hovertemplate="%{y:.1f} µg/m³<extra>PM2.5</extra>",
        )
    )

    figure.add_trace(
        go.Scatter(
            x=frame["timestamp_utc"],
            y=frame["upper_threshold"],
            mode="lines",
            name="Statistical threshold",
            line={
                "color": AMBER,
                "width": 1.5,
                "dash": "dot",
            },
            hovertemplate="%{y:.1f} µg/m³<extra>Threshold</extra>",
        )
    )

    for method, color in METHOD_COLORS.items():
        selected = frame[frame["detection_method"] == method]

        if selected.empty:
            continue

        figure.add_trace(
            go.Scatter(
                x=selected["timestamp_utc"],
                y=selected["pm25"],
                mode="markers",
                name=method,
                marker={
                    "color": color,
                    "size": 7,
                    "opacity": 0.85,
                },
                hovertemplate=(f"%{{x}}<br>%{{y:.1f}} µg/m³<extra>{method}</extra>"),
            )
        )

    figure.update_xaxes(title="Timestamp (UTC)")
    figure.update_yaxes(title="PM2.5 (µg/m³)")

    st.plotly_chart(
        style_chart(figure, "Atmospheric anomaly timeline", 490),
        use_container_width=True,
    )

    st.caption(
        "The statistical threshold is calculated from the preceding "
        "168 hours. It is an adaptive detection threshold, "
        "not a regulatory air quality limit."
    )


def render_distributions(frame: pd.DataFrame) -> None:
    """Compare detection methods and monthly anomaly frequency."""
    flagged = frame[frame["combined_anomaly"]].copy()

    if flagged.empty:
        st.info("No anomaly candidates in the selected period.")
        return

    left, right = st.columns([1, 2])

    with left:
        counts = (
            flagged["detection_method"]
            .value_counts()
            .rename_axis("Method")
            .reset_index(name="Hours")
        )

        figure = px.pie(
            counts,
            names="Method",
            values="Hours",
            hole=0.68,
            color="Method",
            color_discrete_map=METHOD_COLORS,
        )

        figure.update_traces(
            textposition="inside",
            textinfo="percent",
        )

        figure.add_annotation(
            text=f"<b>{len(flagged):,}</b><br>Flagged hours",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"size": 16, "color": DARK_GREEN},
        )

        st.plotly_chart(
            style_chart(figure, "Detection profile", 390),
            use_container_width=True,
        )

    with right:
        flagged["Month"] = flagged["timestamp_utc"].dt.strftime("%Y-%m")

        monthly = (
            flagged.groupby(
                ["Month", "detection_method"],
                as_index=False,
            )
            .size()
            .rename(
                columns={
                    "size": "Flagged hours",
                    "detection_method": "Method",
                }
            )
        )

        figure = px.bar(
            monthly,
            x="Month",
            y="Flagged hours",
            color="Method",
            color_discrete_map=METHOD_COLORS,
            barmode="stack",
        )

        figure.update_xaxes(title="Calendar month (UTC)")

        st.plotly_chart(
            style_chart(figure, "Monthly anomaly frequency", 390),
            use_container_width=True,
        )


def render_methodology() -> None:
    """Explain the interpretation and limitations of both methods."""
    st.subheader("Understanding the signals")

    left, right = st.columns(2)

    with left:
        st.markdown("**01 / Statistical detection**")

        st.markdown(
            "Identifies unusually high PM2.5 concentrations relative to the preceding seven days."
        )

        st.latex(r"z_t = \frac{x_t-\mu_{t-168:t-1}}{\sigma_{t-168:t-1}}")

        st.caption(
            "An upper-tail anomaly is flagged when the z-score "
            "is at least 3. The current observation is excluded "
            "from its own historical reference window."
        )

    with right:
        st.markdown("**02 / Isolation Forest**")

        st.markdown(
            "Identifies unusual combinations of pollutant "
            "concentrations and meteorological conditions."
        )

        st.markdown("**150 trees** · **1% reference contamination**")

        st.caption(
            "City-specific detectors are fitted on 2024 data "
            "and evaluated on 2025 data. The reference "
            "contamination is not a guaranteed evaluation anomaly rate."
        )

    st.warning(
        "Anomaly candidates are not verified pollution incidents. "
        "Agreement between methods does not establish ground truth. "
        "Unusual records are retained rather than automatically deleted."
    )


def render_event_table(frame: pd.DataFrame, city_id: str) -> None:
    """Display and export filtered anomaly candidates."""
    st.subheader("Anomaly register")

    flagged = frame[frame["combined_anomaly"]].copy()

    selected_method = st.selectbox(
        "Detection method",
        ["All methods", *METHOD_COLORS],
        key="anomaly_method_filter",
    )

    if selected_method != "All methods":
        flagged = flagged[flagged["detection_method"] == selected_method]

    if flagged.empty:
        st.info("No records match the selected filter.")
        return

    columns = [
        "timestamp_utc",
        "pm25",
        "rolling_mean",
        "upper_threshold",
        "z_score",
        "isolation_score",
        "detection_method",
    ]

    table = flagged[columns].sort_values(
        "timestamp_utc",
        ascending=False,
    )

    table = table.rename(
        columns={
            "timestamp_utc": "Timestamp (UTC)",
            "pm25": "PM2.5",
            "rolling_mean": "Rolling mean",
            "upper_threshold": "Upper threshold",
            "z_score": "Z-score",
            "isolation_score": "Isolation score",
            "detection_method": "Detection method",
        }
    )

    st.caption(f"{len(table):,} matching anomaly candidates")

    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
        height=420,
        column_config={
            "PM2.5": st.column_config.NumberColumn(
                "PM2.5 (µg/m³)",
                format="%.2f",
            ),
            "Rolling mean": st.column_config.NumberColumn(
                format="%.2f",
            ),
            "Upper threshold": st.column_config.NumberColumn(
                format="%.2f",
            ),
            "Z-score": st.column_config.NumberColumn(
                format="%.3f",
            ),
            "Isolation score": st.column_config.NumberColumn(
                format="%.4f",
            ),
        },
    )

    st.download_button(
        "Download anomaly records",
        data=table.to_csv(index=False).encode("utf-8"),
        file_name=f"airsense_{city_id}_anomalies.csv",
        mime="text/csv",
    )


def render() -> None:
    """Render the anomaly detection workspace."""
    st.caption("04 / ENVIRONMENTAL EVENT INTELLIGENCE")

    st.title("Beyond the expected.")

    st.markdown(
        "Investigate unusual atmospheric conditions through "
        "statistical monitoring and unsupervised machine learning."
    )

    st.info("Historical anomaly detection / 2025 evaluation period / CAMS modelled concentrations.")

    try:
        summary = get_anomaly_summary()
    except APIError:
        st.warning("Anomaly detection results are currently unavailable.")
        return

    overall = summary.get("overall", {})

    if overall:
        st.markdown(
            "**Network-wide detection** · "
            f"{overall.get('records', 0):,} evaluated hours · "
            f"{overall.get('combined_anomalies', 0):,} flagged hours"
        )

    city_id = st.selectbox(
        "Investigation location",
        options=list(CITY_NAMES),
        format_func=lambda value: CITY_NAMES[value],
        key="anomaly_city",
    )

    try:
        with st.spinner("Loading atmospheric anomaly records..."):
            frame = load_anomaly_records(city_id)
    except (APIError, ValueError) as error:
        st.error(f"Unable to load anomaly records: {error}")
        return

    if frame.empty:
        st.info("No anomaly evaluation records for this city.")
        return

    frame = classify_method(frame)

    minimum = frame["timestamp_utc"].min().date()
    maximum = frame["timestamp_utc"].max().date()

    period = st.date_input(
        "Investigation period",
        value=(minimum, maximum),
        min_value=minimum,
        max_value=maximum,
        key=f"anomaly_period_{city_id}",
    )

    if len(period) != 2:
        st.info("Select both a start and an end date.")
        return

    start, end = period

    frame = frame[
        (frame["timestamp_utc"].dt.date >= start) & (frame["timestamp_utc"].dt.date <= end)
    ].copy()

    if frame.empty:
        st.info("No evaluation records in the selected period.")
        return

    st.divider()

    st.header(f"{CITY_NAMES[city_id]} / Anomaly overview")

    render_metrics(frame)

    st.divider()

    render_timeline(frame)

    st.divider()

    st.subheader("Detection patterns")

    render_distributions(frame)

    st.divider()

    render_event_table(frame, city_id)

    st.divider()

    render_methodology()
