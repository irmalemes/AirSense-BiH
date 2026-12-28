"""AirSense environmental observatory application."""

import streamlit as st

from frontend.api_client import APIError, get_json
from frontend.theme import apply_theme
from frontend.views import (
    anomalies,
    city_intelligence,
    historical,
    monitoring,
    overview,
    predictive,
)

st.set_page_config(
    page_title="AirSense | Environmental Observatory",
    page_icon="\U0001f33f",
    layout="wide",
    initial_sidebar_state="collapsed",
)

apply_theme()

PAGES = (
    "Overview",
    "City Explorer",
    "Analytics",
    "Forecasts",
    "Anomalies",
    "Data Health",
)


def render_system_status() -> None:
    """Render a compact system availability indicator."""
    try:
        get_json("/health")
        get_json("/ready")

        st.markdown(
            '<div class="system-online">&#9679; Systems operational</div>',
            unsafe_allow_html=True,
        )

    except APIError:
        st.markdown(
            '<div class="system-offline">&#9679; Service unavailable</div>',
            unsafe_allow_html=True,
        )


def render_header() -> str:
    """Render the horizontal application header."""
    brand, status, refresh = st.columns([5, 2, 1])

    with brand:
        st.markdown(
            '<div class="observatory-brand">'
            "airsense<span>.</span>"
            "</div>"
            '<div class="observatory-label">'
            "BiH / Environmental Observatory"
            "</div>",
            unsafe_allow_html=True,
        )

    with status:
        render_system_status()

    with refresh:
        if st.button(
            "Refresh",
            key="refresh_header",
            use_container_width=True,
        ):
            st.cache_data.clear()
            st.rerun()

    st.divider()

    selected = st.segmented_control(
        "Navigation",
        options=PAGES,
        default="Overview",
        selection_mode="single",
        label_visibility="collapsed",
        key="workspace_navigation",
    )

    selected = selected or "Overview"

    st.divider()

    return selected


def render_footer() -> None:
    """Render the observatory information footer."""
    st.divider()

    left, right = st.columns([2, 1])

    with left:
        st.markdown(
            '<div class="footer-text">AIRSENSE BiH / ENVIRONMENTAL INTELLIGENCE</div>',
            unsafe_allow_html=True,
        )

        st.caption("Historical environmental analytics for Bosnia and Herzegovina.")

    with right:
        st.caption("CAMS \u00b7 ERA5 \u00b7 OpenAQ")
        st.caption("Version 0.1.0")


def main() -> None:
    """Render the selected observatory workspace."""
    selected = render_header()

    if selected == "Overview":
        overview.render()

    elif selected == "City Explorer":
        city_intelligence.render()

    elif selected == "Analytics":
        historical.render()

    elif selected == "Forecasts":
        predictive.render()

    elif selected == "Anomalies":
        anomalies.render()

    elif selected == "Data Health":
        monitoring.render()

    render_footer()


if __name__ == "__main__":
    main()
