"""Data reliability and pipeline observability workspace."""

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import APIError, get_pipeline_runs
from frontend.components import show_api_error

STATUS_COLORS = {
    "success": "#15573F",
    "failed": "#B45345",
    "running": "#C69A40",
    "partial": "#247386",
}

STATUS_ORDER = ("success", "failed", "running", "partial")


def render_architecture() -> None:
    """Explain the environmental data processing architecture."""
    st.subheader("From source to intelligence")

    st.caption(
        "PostgreSQL medallion architecture / Prefect orchestration / validated analytical datasets."
    )

    bronze, silver, gold = st.columns(3)

    with bronze:
        st.markdown(
            """
            <div style="
                background:#EEE5D8;
                border-top:3px solid #A57950;
                padding:22px;
                border-radius:4px;
                min-height:190px;
            ">
                <small>01 / INGESTION</small>
                <h3>Bronze</h3>
                <p><strong>Raw environmental responses</strong></p>
                <p>Source payloads, request metadata, retrieval
                timestamps and payload fingerprints.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with silver:
        st.markdown(
            """
            <div style="
                background:#E4EBE9;
                border-top:3px solid #788D91;
                padding:22px;
                border-radius:4px;
                min-height:190px;
            ">
                <small>02 / VALIDATION</small>
                <h3>Silver</h3>
                <p><strong>Standardized hourly records</strong></p>
                <p>UTC timestamps, schema validation, unit checks,
                physical ranges and idempotent upserts.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with gold:
        st.markdown(
            """
            <div style="
                background:#F0EBD9;
                border-top:3px solid #B48C37;
                padding:22px;
                border-radius:4px;
                min-height:190px;
            ">
                <small>03 / ANALYTICS</small>
                <h3>Gold</h3>
                <p><strong>Analytical environmental views</strong></p>
                <p>Joined hourly data, daily and monthly statistics,
                city snapshots and source comparisons.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.caption(
        "Open-Meteo and OpenAQ → Bronze → Silver → Gold → Machine learning, FastAPI and Streamlit."
    )


def render_reliability(summary: list[dict]) -> None:
    """Render lifetime execution statistics."""
    counts = {item["status"]: int(item["run_count"]) for item in summary}

    total = sum(counts.values())
    successful = counts.get("success", 0)
    failed = counts.get("failed", 0)
    partial = counts.get("partial", 0)

    finished = successful + failed + partial
    success_rate = successful / finished * 100 if finished else None

    loaded = sum(int(item["rows_loaded"]) for item in summary)
    rejected = sum(int(item["rows_rejected"]) for item in summary)

    st.subheader("Pipeline reliability")

    st.caption("Lifetime statistics across all recorded pipeline executions.")

    first, second, third, fourth = st.columns(4)

    first.metric("Recorded executions", f"{total:,}")
    second.metric(
        "Execution success rate",
        f"{success_rate:.2f}%" if success_rate is not None else "N/A",
    )
    third.metric("Processed rows", f"{loaded:,}")
    fourth.metric("Rejected rows", f"{rejected:,}")

    st.caption(
        "Processed rows are cumulative and may include repeated upserts. "
        "Execution success rate excludes currently running executions."
    )

    if not total:
        st.info("No pipeline executions have been recorded.")
        return

    left, right = st.columns([1, 2])

    with left:
        frame = pd.DataFrame(
            [
                {
                    "Status": status.capitalize(),
                    "Executions": counts.get(status, 0),
                }
                for status in STATUS_ORDER
                if counts.get(status, 0) > 0
            ]
        )

        figure = px.pie(
            frame,
            names="Status",
            values="Executions",
            hole=0.68,
            title="Execution profile",
            color="Status",
            color_discrete_map={key.capitalize(): value for key, value in STATUS_COLORS.items()},
        )

        figure.update_traces(
            textinfo="none",
            hovertemplate="%{label}: %{value}<extra></extra>",
        )

        figure.add_annotation(
            text=f"<b>{total:,}</b><br>Executions",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"size": 17},
        )

        figure.update_layout(
            height=350,
            legend={
                "orientation": "h",
                "y": -0.08,
            },
            margin={"l": 20, "r": 20, "t": 65, "b": 55},
        )

        st.plotly_chart(figure, use_container_width=True)

    with right:
        frame = pd.DataFrame(
            [
                {
                    "Status": status.capitalize(),
                    "Executions": counts.get(status, 0),
                }
                for status in STATUS_ORDER
            ]
        )

        figure = px.bar(
            frame,
            x="Executions",
            y="Status",
            orientation="h",
            color="Status",
            text="Executions",
            title="Execution outcomes",
            color_discrete_map={key.capitalize(): value for key, value in STATUS_COLORS.items()},
        )

        figure.update_traces(
            textposition="outside",
            cliponaxis=False,
        )

        figure.update_layout(
            height=350,
            showlegend=False,
            yaxis={
                "categoryorder": "array",
                "categoryarray": ["Partial", "Running", "Failed", "Success"],
            },
            margin={"l": 20, "r": 45, "t": 65, "b": 40},
        )

        st.plotly_chart(figure, use_container_width=True)

    if failed:
        st.caption(
            f"{failed:,} failed executions remain in the audit history. "
            "Historical failures do not necessarily indicate "
            "an active service outage."
        )


def render_execution_register() -> None:
    """Display recent pipeline executions and diagnostics."""
    st.subheader("Pipeline execution register")

    left, right = st.columns(2)

    with left:
        status = st.selectbox(
            "Execution status",
            ["All statuses", "Success", "Failed", "Running", "Partial"],
            key="monitoring_status",
        )

    with right:
        limit = st.selectbox(
            "Recent executions",
            [25, 50, 100],
            index=1,
            key="monitoring_limit",
        )

    status_filter = None if status == "All statuses" else status.lower()

    response = get_pipeline_runs(
        status=status_filter,
        limit=limit,
    )

    records = response.get("records", [])

    st.caption(f"Showing {len(records):,} recent recorded executions.")

    if not records:
        st.info("No executions match the selected filters.")
        return

    rows = []

    for record in records:
        details = record.get("details") or {}
        duration = record.get("duration_seconds")

        rows.append(
            {
                "Run ID": record["id"],
                "Status": record["status"].capitalize(),
                "Flow": record["flow_name"],
                "City": details.get("city_id", "—"),
                "Source": details.get("source_id", "—"),
                "Started (UTC)": pd.to_datetime(
                    record["started_at"],
                    utc=True,
                ),
                "Duration (s)": (float(duration) if duration is not None else None),
                "Received": int(record.get("rows_received", 0)),
                "Loaded": int(record.get("rows_loaded", 0)),
                "Rejected": int(record.get("rows_rejected", 0)),
            }
        )

    frame = pd.DataFrame(rows)

    st.dataframe(
        frame,
        hide_index=True,
        use_container_width=True,
        height=420,
        column_config={
            "Duration (s)": st.column_config.NumberColumn(
                format="%.2f",
            ),
        },
    )

    st.download_button(
        "Download execution register",
        data=frame.to_csv(index=False).encode("utf-8"),
        file_name="airsense_pipeline_runs.csv",
        mime="text/csv",
    )

    st.divider()

    st.subheader("Execution diagnostics")

    selected_id = st.selectbox(
        "Inspect a recorded execution",
        options=[record["id"] for record in records],
        format_func=lambda run_id: f"Execution #{run_id}",
    )

    selected = next(record for record in records if record["id"] == selected_id)

    details = selected.get("details") or {}
    quality = details.get("quality") or {}

    first, second, third = st.columns(3)

    first.metric("Execution status", selected["status"].capitalize())
    second.metric("City", details.get("city_id", "—"))
    third.metric(
        "Raw response ID",
        str(details.get("raw_response_id") or "—"),
    )

    st.caption(f"Source: {details.get('source_id', 'Unavailable')}")

    st.caption(
        f"Requested period: {details.get('start_date', '—')} to {details.get('end_date', '—')}"
    )

    if selected.get("error_message"):
        st.error(str(selected["error_message"]))

    if not quality:
        st.info("No validation diagnostics are available for this execution.")
    else:
        render_quality(quality)

    with st.expander("Inspect execution metadata"):
        st.json(selected)


def render_quality(quality: dict) -> None:
    """Render recorded validation diagnostics."""
    st.markdown("#### Data quality assessment")

    if quality.get("quality_passed") is True:
        st.success("Recorded data quality checks passed.")
    elif quality.get("quality_passed") is False:
        st.error("Recorded data quality checks failed.")
    else:
        st.info("Overall quality status is unavailable.")

    coverage = quality.get("temporal_coverage_percentage")

    first, second, third, fourth = st.columns(4)

    first.metric(
        "Temporal coverage",
        f"{float(coverage):.2f}%" if coverage is not None else "N/A",
    )
    second.metric(
        "Missing hours",
        str(quality.get("missing_expected_hours", "N/A")),
    )
    third.metric(
        "Duplicate timestamps",
        str(quality.get("duplicate_timestamps", "N/A")),
    )
    fourth.metric(
        "Invalid numeric values",
        str(quality.get("invalid_numeric_values", "N/A")),
    )

    checks = {
        "Schema validation": quality.get("schema_valid"),
        "UTC offset validation": quality.get("utc_offset_valid"),
        "Expected timestamp alignment": quality.get("timestamps_match"),
        "Physical range validation": (
            quality["range_violations"] == 0 if "range_violations" in quality else None
        ),
    }

    check_rows = [
        {
            "Validation check": name,
            "Result": (
                "Passed" if result is True else "Failed" if result is False else "Unavailable"
            ),
        }
        for name, result in checks.items()
    ]

    st.dataframe(
        pd.DataFrame(check_rows),
        hide_index=True,
        use_container_width=True,
    )

    variables = quality.get("variables") or {}

    if variables:
        st.markdown("#### Variable-level validation")

        variable_rows = []

        for name, values in variables.items():
            variable_rows.append(
                {
                    "Variable": name,
                    "Unit": values.get("unit"),
                    "Expected": values.get("expected_count"),
                    "Valid": values.get("valid_numeric_count"),
                    "Missing": values.get("missing_count"),
                    "Invalid": values.get("invalid_numeric_count"),
                    "Range violations": values.get("range_violation_count"),
                    "Unit matches": values.get("unit_matches"),
                }
            )

        st.dataframe(
            pd.DataFrame(variable_rows),
            hide_index=True,
            use_container_width=True,
        )


def render() -> None:
    """Render the data reliability and observability workspace."""
    st.caption("05 / DATA RELIABILITY & OBSERVABILITY")

    st.title("Trust begins with transparency.")

    st.markdown(
        "Monitor pipeline reliability, processing outcomes "
        "and the integrity of environmental datasets."
    )

    st.info(
        "Operational monitoring reflects recorded pipeline executions. "
        "Environmental datasets are historical, not live station feeds."
    )

    try:
        response = get_pipeline_runs(limit=1)

        render_reliability(response.get("summary", []))

        st.divider()

        render_architecture()

        st.divider()

        render_execution_register()

        st.divider()

        st.subheader("Reliability by design")

        left, right = st.columns(2)

        with left:
            st.markdown(
                """
                **Resilient ingestion**

                - Retry handling for transient network failures.
                - Resumable historical backfill.
                - Incremental missing-period detection.
                - Idempotent database upserts.
                """
            )

        with right:
            st.markdown(
                """
                **Data integrity**

                - Explicit UTC timestamp alignment.
                - Source and unit validation.
                - Raw response traceability.
                - Preservation of valid extreme concentrations.
                """
            )

        st.caption(
            "Pipeline success is not equivalent to measurement accuracy. "
            "Modelled concentrations and observed station measurements "
            "remain distinct data products."
        )

    except APIError as error:
        show_api_error(error)
