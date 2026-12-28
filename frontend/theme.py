"""Visual identity for the AirSense environmental observatory."""

import plotly.graph_objects as go
import streamlit as st

BACKGROUND = "#F5F7F0"
SURFACE = "#FFFFFF"
PRIMARY = "#145A3C"
SECONDARY = "#246B78"
WARNING = "#C49A42"
DANGER = "#A44747"
TEXT = "#123D2B"
MUTED = "#465C4D"
BORDER = "#CEDDCA"

CHART_COLORS = [
    "#145A3C",
    "#26774D",
    "#246B78",
    "#83AA75",
    "#C49A42",
    "#C47B49",
    "#829EAB",
    "#A44747",
    "#787A9B",
    "#536C5B",
]


def apply_theme() -> None:
    """Apply the environmental observatory design system."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #F7F8F3;
            color: #20382D;
        }

        .block-container {
            max-width: 1440px;
            padding-top: 2rem;
            padding-bottom: 4rem;
            padding-left: 3rem;
            padding-right: 3rem;
        }

        [data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
        }

        [data-testid="stHeader"] {
            background: transparent;
        }

        h1, h2, h3 {
            font-family: Georgia, "Times New Roman", serif;
            font-weight: 400 !important;
            letter-spacing: -0.035em;
            color: #20382D;
        }

        h1 {
            font-size: 3.2rem !important;
            line-height: 1.12 !important;
        }

        h2 {
            font-size: 2rem !important;
        }

        h3 {
            font-size: 1.45rem !important;
        }

        [data-testid="stCaptionContainer"] {
            color: #708176;
        }

        [data-testid="stMetric"] {
            background: transparent;
            border: none;
            border-left: 1px solid #DCE4D8;
            border-radius: 0;
            padding: 0.4rem 1.5rem;
        }

        [data-testid="stMetricValue"] {
            color: #285943;
            font-family: Georgia, serif;
            font-weight: 400;
            font-size: 2.5rem;
        }

        [data-testid="stMetricLabel"] {
            color: #708176;
            font-size: 0.8rem;
            letter-spacing: 0.02em;
        }

        [data-testid="stButton"] button {
            border-radius: 4px;
            border: 1px solid #DCE4D8;
            font-weight: 500;
        }

        [data-testid="stRadio"] [role="radiogroup"] {
            gap: 1.5rem;
            flex-wrap: wrap;
        }

        [data-testid="stRadio"] label {
            font-size: 0.92rem;
        }

        [data-testid="stAlert"] {
            border-radius: 4px;
        }

        [data-testid="stPlotlyChart"] {
            border: 1px solid #DCE4D8;
            border-radius: 6px;
            background: #FFFFFF;
            overflow: hidden;
        }

        [data-testid="stDeckGlJsonChart"] {
            border: 1px solid #DCE4D8;
            border-radius: 6px;
            overflow: hidden;
        }

        .observatory-brand {
            font-family: Georgia, serif;
            font-size: 2.8rem;
            line-height: 1;
            color: #285943;
            letter-spacing: -0.075em;
            font-weight: 700;
        }

        .observatory-brand span {
            color: #9CB49A;
        }

        .observatory-label {
            font-size: 0.68rem;
            font-weight: 600;
            letter-spacing: 0.16em;
            text-transform: uppercase;
            color: #708176;
            margin-top: 0.5rem;
        }

        .hero-eyebrow {
            font-size: 0.72rem;
            letter-spacing: 0.18em;
            font-weight: 600;
            color: #708176;
            margin-top: 1.5rem;
            margin-bottom: 0.8rem;
        }

        .hero-title {
            font-family: Georgia, serif;
            font-size: clamp(2.6rem, 5vw, 4.5rem);
            line-height: 1.08;
            letter-spacing: -0.055em;
            color: #20382D;
            max-width: 950px;
            margin-bottom: 1rem;
        }

        .hero-description {
            font-size: 1.05rem;
            color: #708176;
            line-height: 1.7;
            max-width: 800px;
            margin-bottom: 1.5rem;
        }

        .system-online {
            font-size: 0.8rem;
            color: #285943;
            text-align: right;
        }

        .system-offline {
            font-size: 0.8rem;
            color: #A44747;
            text-align: right;
        }

        .footer-text {
            font-size: 0.75rem;
            color: #708176;
            letter-spacing: 0.04em;
        }

        hr {
            border-color: #DCE4D8 !important;
        }

        @media (max-width: 768px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }

            .hero-title {
                font-size: 2.6rem;
            }
        }

        .stApp {
            background-color: #F5F7F0;
            color: #123D2B;
        }

        .block-container {
            padding-top: 1.5rem;
        }

        h1, h2, h3 {
            color: #123D2B !important;
            font-weight: 700 !important;
        }

        h2 {
            border-left: 5px solid #26774D;
            padding-left: 14px !important;
        }

        .observatory-brand {
            color: #145A3C;
            font-size: 3rem;
            font-weight: 800;
        }

        .observatory-brand span {
            color: #83AA75;
        }

        .observatory-label {
            color: #26774D;
            font-weight: 700;
        }

        .hero-eyebrow {
            color: #26774D;
            font-weight: 800;
            margin-top: 0.5rem;
        }

        .hero-title {
            color: #123D2B;
            font-size: clamp(2.5rem, 4vw, 3.8rem);
            font-weight: 700;
            max-width: 1100px;
        }

        .hero-description {
            color: #465C4D;
            font-weight: 500;
            margin-bottom: 1rem;
        }

        [data-testid="stCaptionContainer"] {
            color: #465C4D;
        }

        [data-testid="stMetric"] {
            background: #E3EDDF;
            border: none;
            border-top: 3px solid #26774D;
            border-radius: 4px;
            padding: 1.2rem;
        }

        [data-testid="stMetricValue"] {
            color: #145A3C;
            font-weight: 700;
        }

        [data-testid="stMetricLabel"] p {
            color: #365A43;
            font-weight: 700;
        }

        .st-key-main_navigation {
            background: #145A3C;
            border-radius: 5px;
            padding: 0.8rem 1.2rem;
        }

        .st-key-main_navigation [role="radiogroup"] {
            gap: 1.5rem;
        }

        .st-key-main_navigation label {
            padding: 0.4rem 0.6rem;
            border-bottom: 3px solid transparent;
        }

        .st-key-main_navigation label p {
            color: #D2E6D5 !important;
            font-weight: 600;
        }

        .st-key-main_navigation label:has(input:checked) {
            border-bottom-color: #B6D99C;
        }

        .st-key-main_navigation label:has(input:checked) p {
            color: #FFFFFF !important;
            font-weight: 700;
        }

        .st-key-main_navigation label > div:first-child {
            display: none;
        }

        [data-testid="stButton"] button {
            background: #145A3C;
            color: #FFFFFF;
            border: 1px solid #145A3C;
            font-weight: 600;
        }

        [data-testid="stButton"] button:hover {
            background: #26774D;
            color: #FFFFFF;
            border-color: #26774D;
        }

        [data-testid="stDivider"] {
            margin-top: -0.6rem;
            margin-bottom: -0.6rem;
        }

        .system-online {
            color: #145A3C;
            font-weight: 700;
        }

        .footer-text {
            color: #145A3C;
            font-weight: 700;
        }


        .st-key-workspace_navigation {
            background: #145A3C;
            padding: 10px 14px;
            border-radius: 6px;
            width: 100%;
        }

        .st-key-workspace_navigation [role="group"] {
            width: 100%;
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }

        .st-key-workspace_navigation button {
            flex: 1;
            background: transparent !important;
            border: none !important;
            color: #D2E6D5 !important;
            font-weight: 600 !important;
            border-radius: 4px !important;
            min-height: 42px;
        }

        .st-key-workspace_navigation button p {
            color: inherit !important;
            font-weight: 600 !important;
        }

        .st-key-workspace_navigation button[aria-pressed="true"] {
            background: #26774D !important;
            color: #FFFFFF !important;
            box-shadow: inset 0 -3px 0 #B6D99C;
        }

        .st-key-workspace_navigation button:hover {
            background: #26774D !important;
            color: #FFFFFF !important;
        }

        hr {
            margin-top: 0.8rem !important;
            margin-bottom: 0.8rem !important;
        }

        .hero-eyebrow {
            margin-top: 0;
        }

        .hero-title {
            font-size: clamp(2.3rem, 3.8vw, 3.5rem);
        }

        [data-testid="stCaptionContainer"] p {
            color: #465C4D !important;
        }


        .st-key-workspace_navigation [data-testid="stButtonGroup"] {
            width: 100% !important;
        }

        .st-key-workspace_navigation [role="group"] {
            width: 100% !important;
            display: flex !important;
            justify-content: space-between;
        }

        .st-key-workspace_navigation button {
            flex: 1 1 0 !important;
            min-width: max-content !important;
            padding: 0.65rem 1rem !important;
            white-space: nowrap !important;
        }

        .st-key-workspace_navigation button p {
            white-space: nowrap !important;
            overflow: visible !important;
            text-overflow: clip !important;
        }

        .st-key-workspace_navigation button[aria-pressed="true"],
        .st-key-workspace_navigation button[data-testid*="Active"] {
            background: #26774D !important;
            color: #FFFFFF !important;
            box-shadow: inset 0 -3px 0 #B6D99C;
        }

        .stApp [data-testid="stCaptionContainer"] * {
            color: #536C5B !important;
        }



        </style>
        """,
        unsafe_allow_html=True,
    )


def style_figure(
    figure: go.Figure,
    height: int = 420,
) -> go.Figure:
    """Apply the shared scientific visualization style."""
    figure.update_layout(
        template="plotly_white",
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font={
            "family": "Arial, sans-serif",
            "color": TEXT,
            "size": 12,
        },
        title_font={
            "family": "Georgia, serif",
            "size": 21,
            "color": TEXT,
        },
        colorway=CHART_COLORS,
        height=height,
        margin={
            "l": 30,
            "r": 30,
            "t": 60,
            "b": 35,
        },
        legend={
            "orientation": "h",
            "y": 1.12,
        },
        hoverlabel={
            "bgcolor": SURFACE,
            "font_color": TEXT,
            "bordercolor": BORDER,
        },
    )

    figure.update_xaxes(
        gridcolor="#EDF1E8",
        zerolinecolor=BORDER,
        showline=False,
    )

    figure.update_yaxes(
        gridcolor="#EDF1E8",
        zerolinecolor=BORDER,
        showline=False,
    )

    return figure
