"""Reusable dashboard presentation components."""

import streamlit as st

from frontend.api_client import APIError


def page_header(
    title: str,
    description: str,
) -> None:
    """Render a consistent page heading."""
    st.title(title)
    st.caption(description)
    st.divider()


def historical_notice() -> None:
    """Clarify the historical and modelled data context."""
    st.info(
        "Historical intelligence, not live monitoring. "
        "Air quality values are CAMS modelled estimates "
        "unless explicitly labelled as observed."
    )


def show_api_error(error: APIError) -> None:
    """Present API failures without exposing internals."""
    if error.status_code == 503:
        st.warning(f"This service or artifact is currently unavailable. {error}")
    else:
        st.error(str(error))


def format_number(value: float | None) -> str:
    """Format an optional numeric value."""
    if value is None:
        return "N/A"

    return f"{value:,.0f}"


def format_concentration(
    value: float | None,
) -> str:
    """Format a pollutant concentration."""
    if value is None:
        return "N/A"

    return f"{value:.1f} µg/m³"


def pm25_color(value: float) -> list[int]:
    """Return a relative visualization color.

    These bands are visual categories, not an official AQI.
    """
    if value < 10:
        return [16, 185, 129, 210]

    if value < 25:
        return [56, 189, 248, 210]

    if value < 50:
        return [245, 158, 11, 210]

    if value < 100:
        return [249, 115, 22, 210]

    return [239, 68, 68, 210]
