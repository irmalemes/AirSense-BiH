"""Environmental atlas and national data overview."""

import pandas as pd
import plotly.express as px
import pydeck as pdk
import streamlit as st

from frontend.api_client import (
    APIError,
    get_coverage,
    get_overview,
)
from frontend.components import (
    format_number,
    show_api_error,
)
from frontend.theme import (
    PRIMARY,
    SECONDARY,
    style_figure,
)


def atlas_color(value: float) -> list[int]:
    """Return a concentration visualization color."""
    if value < 10:
        return [128, 166, 123, 220]

    if value < 25:
        return [36, 107, 120, 220]

    if value < 50:
        return [217, 164, 65, 220]

    if value < 100:
        return [196, 123, 73, 220]

    return [164, 71, 71, 220]


def render_hero() -> None:
    """Render the editorial observatory introduction."""
    st.markdown(
        """
        <div class="hero-eyebrow">
            BOSNIA &amp; HERZEGOVINA / ENVIRONMENTAL DATA
        </div>

        <div class="hero-title">
            A closer look at our atmosphere.
        </div>

        <div class="hero-description">
            Explore historical air quality, atmospheric
            conditions and predictive environmental
            intelligence across Bosnia and Herzegovina.
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_statistics(coverage: dict) -> None:
    """Render an integrated national statistics strip."""
    columns = st.columns(4)

    columns[0].metric(
        "Cities in the network",
        coverage["configured_cities"],
    )

    columns[1].metric(
        "Historical coverage",
        f"{coverage['coverage_pct']:.2f}%",
    )

    columns[2].metric(
        "Joined hourly records*",
        format_number(coverage["available_joined_hours"]),
    )

    columns[3].metric(
        "Complete city datasets",
        (f"{coverage['complete_cities']} / {coverage['configured_cities']}"),
    )

    st.caption(
        "*Joined hourly modelled air quality and weather "
        "reanalysis records, not station measurements."
    )


def render_map(frame: pd.DataFrame) -> None:
    """Render the atmospheric atlas."""
    map_frame = frame.copy()

    map_frame["color"] = map_frame["pm25"].apply(atlas_color)

    map_frame["pm25_label"] = map_frame["pm25"].map(lambda value: f"{value:.1f}")

    map_frame["radius"] = 3500 + map_frame["pm25"].clip(0, 150) * 70

    map_frame["timestamp_label"] = map_frame["timestamp_utc"].astype(str)

    markers = pdk.Layer(
        "ScatterplotLayer",
        data=map_frame,
        get_position="[longitude, latitude]",
        get_fill_color="color",
        get_radius="radius",
        pickable=True,
        stroked=True,
        get_line_color=[255, 255, 255, 240],
        line_width_min_pixels=2,
        radius_min_pixels=9,
        radius_max_pixels=40,
    )

    labels = pdk.Layer(
        "TextLayer",
        data=map_frame,
        get_position="[longitude, latitude]",
        get_text="city_name",
        get_size=14,
        get_color=[32, 56, 45, 255],
        get_pixel_offset=[0, -27],
        pickable=False,
    )

    deck = pdk.Deck(
        layers=[markers, labels],
        initial_view_state=pdk.ViewState(
            latitude=44.15,
            longitude=17.8,
            zoom=6.7,
            pitch=0,
        ),
        map_provider="carto",
        map_style=("https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"),
        tooltip={
            "text": (
                "{city_name}\nPM2.5: {pm25_label} µg/m³\n{timestamp_label}\nCAMS modelled estimate"
            ),
            "style": {
                "backgroundColor": "#285943",
                "color": "#FFFFFF",
            },
        },
    )

    st.pydeck_chart(deck, height=580)

    st.markdown(
        """
        <div style="
            display:flex;
            flex-wrap:wrap;
            gap:20px;
            padding:12px 0;
            font-size:12px;
            color:#708176;
        ">
            <span style="color:#80A67B;">
                ● Below 10
            </span>
            <span style="color:#246B78;">
                ● 10–25
            </span>
            <span style="color:#B48A30;">
                ● 25–50
            </span>
            <span style="color:#C47B49;">
                ● 50–100
            </span>
            <span style="color:#A44747;">
                ● 100+
            </span>
            <span>PM2.5 · µg/m³</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption(
        "Marker size and color represent concentration. "
        "These visualization bands are not an official AQI "
        "or health risk classification."
    )


def render_city_profiles(frame: pd.DataFrame) -> None:
    """Render environmental profiles and concentration data."""
    st.subheader("The cities in focus")

    st.caption("Latest available modelled concentrations for each city.")

    left, right = st.columns([1, 1])

    with left:
        figure = px.bar(
            frame.sort_values("pm25"),
            x="pm25",
            y="city_name",
            orientation="h",
            labels={
                "pm25": "PM2.5 (µg/m³)",
                "city_name": "",
            },
            title="PM2.5 concentration",
            color_discrete_sequence=[PRIMARY],
            hover_data=["timestamp_utc"],
        )

        figure.update_traces(
            marker_line_width=0,
            width=0.55,
        )

        st.plotly_chart(
            style_figure(figure, height=430),
            use_container_width=True,
        )

    with right:
        figure = px.scatter(
            frame,
            x="wind_speed",
            y="pm25",
            hover_name="city_name",
            hover_data=["timestamp_utc"],
            labels={
                "wind_speed": "Wind speed (km/h)",
                "pm25": "PM2.5 (µg/m³)",
            },
            title="Wind and particulate matter",
            color_discrete_sequence=[SECONDARY],
        )

        figure.update_traces(
            marker={
                "size": 13,
                "opacity": 0.85,
                "line": {
                    "width": 1,
                    "color": "#FFFFFF",
                },
            },
        )

        st.plotly_chart(
            style_figure(figure, height=430),
            use_container_width=True,
        )

        st.caption("Exploratory association only. This chart does not establish causation.")

    with st.expander("Explore the environmental data table"):
        columns = [
            "city_name",
            "timestamp_utc",
            "pm25",
            "pm10",
            "no2",
            "so2",
            "co",
            "o3",
            "temperature",
            "relative_humidity",
            "wind_speed",
        ]

        st.dataframe(
            frame[columns],
            hide_index=True,
            use_container_width=True,
            column_config={
                "city_name": "City",
                "timestamp_utc": "Timestamp (UTC)",
                "pm25": "PM2.5 (µg/m³)",
                "pm10": "PM10 (µg/m³)",
                "no2": "NO₂ (µg/m³)",
                "so2": "SO₂ (µg/m³)",
                "co": "CO (µg/m³)",
                "o3": "O₃ (µg/m³)",
                "temperature": "Temperature (°C)",
                "relative_humidity": "Humidity (%)",
                "wind_speed": "Wind speed (km/h)",
            },
        )

        st.download_button(
            "Download snapshot data",
            data=frame[columns].to_csv(index=False),
            file_name="airsense_city_snapshots.csv",
            mime="text/csv",
        )


def render_coverage(coverage: dict) -> None:
    """Render the historical dataset availability section."""
    st.subheader("Behind the data")

    st.caption("Historical dataset completeness, January 2024 – December 2025.")

    frame = pd.DataFrame(coverage["records"])

    if frame.empty:
        st.info("Coverage information is unavailable.")
        return

    frame["availability"] = frame["is_complete"].map(
        {
            True: "Complete",
            False: "Incomplete",
        }
    )

    figure = px.bar(
        frame.sort_values("coverage_pct"),
        x="coverage_pct",
        y="city_name",
        orientation="h",
        color="availability",
        color_discrete_map={
            "Complete": PRIMARY,
            "Incomplete": "#A8BFA3",
        },
        labels={
            "coverage_pct": "Historical coverage (%)",
            "city_name": "",
            "availability": "Dataset",
        },
        hover_data=[
            "joined_hours",
            "expected_hours",
        ],
    )

    figure.update_traces(width=0.5)
    figure.update_xaxes(range=[0, 105])

    st.plotly_chart(
        style_figure(figure, height=420),
        use_container_width=True,
    )


def render_sources() -> None:
    """Describe the environmental data provenance."""
    st.subheader("Built on transparent data")

    columns = st.columns(3)

    with columns[0]:
        st.markdown("### CAMS")
        st.caption("MODELLED AIR QUALITY")
        st.write("European atmospheric composition estimates accessed through Open-Meteo.")

    with columns[1]:
        st.markdown("### ERA5")
        st.caption("WEATHER REANALYSIS")
        st.write("Historical meteorological conditions used for environmental analytics.")

    with columns[2]:
        st.markdown("### OpenAQ")
        st.caption("OBSERVED MEASUREMENTS")
        st.write("Selected station measurements for modelled-versus-observed comparisons.")


def render() -> None:
    """Render the national environmental observatory."""
    render_hero()

    try:
        overview = get_overview()
        coverage = get_coverage()

    except APIError as exc:
        show_api_error(exc)
        return

    render_statistics(coverage)

    st.divider()

    st.subheader("Atmospheric atlas")

    st.caption("PM2.5 / Latest available historical city snapshots")

    frame = pd.DataFrame(overview["records"])

    if not frame.empty:
        timestamps = pd.to_datetime(
            frame["timestamp_utc"],
            utc=True,
        )

        st.caption(
            f"Available timestamps: "
            f"{timestamps.min():%Y-%m-%d %H:%M} – "
            f"{timestamps.max():%Y-%m-%d %H:%M} UTC"
        )

        if timestamps.nunique() > 1:
            st.warning(
                "City snapshots have different timestamps. "
                "Cross-city concentrations are not simultaneous."
            )

        render_map(frame)

        st.caption(
            "Historical intelligence, not live monitoring. "
            "Air quality values are CAMS modelled estimates."
        )

        st.divider()

        render_city_profiles(frame)

    else:
        st.info("No historical city snapshots are available.")

    st.divider()

    render_coverage(coverage)

    st.divider()

    render_sources()
