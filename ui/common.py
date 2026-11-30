"""Composants partagés de l'interface."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import plotly.express as px
import streamlit as st

from config import settings
from database import db

PALETTE = ["#168052", "#123C32", "#4CC38A", "#0B1F44", "#E0A100", "#7A8896", "#B4432F"]

_ICONS = {
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.5-4 3-6 6.5-6s6 2 6.500 6M16 5a3.5 3.5 0 010 6.5M18 14.500c2 .7 3.200 2.500 3.500 5.500"/>',
    "pulse": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12.500l3 3 5-6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.500 2"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/>',
    "send": '<path d="M21 3L3 10.500l7 3 3 7z M10 13.500L21 3"/>',
    "alert": '<path d="M12 3l10 18H2z M12 10v5 M12 18v.01"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/>',
}


@contextmanager
def database():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def load_css() -> None:
    st.markdown(f"<style>{settings.CSS_PATH.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def logo_uri() -> str:
    if not settings.LOGO_PATH.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(settings.LOGO_PATH.read_bytes()).decode()


def header(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="page-head"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
                unsafe_allow_html=True)
    message = st.session_state.pop("flash", None)
    if message:
        st.success(message)


def done(message: str) -> None:
    """Message de succès puis rafraîchissement de la page."""
    st.session_state["flash"] = message
    st.rerun()


def cards(items: list[tuple]) -> None:
    parts = []
    for item in items:
        label, value, icon = item[:3]
        extra = " warn" if len(item) > 3 and item[3] else ""
        parts.append(
            f'<div class="card{extra}"><div class="top"><span class="label">{escape(label)}</span>'
            f'<span class="icon"><svg viewBox="0 0 24 24">{_ICONS[icon]}</svg></span></div>'
            f'<div class="value">{escape(str(value))}</div></div>')
    st.markdown(f'<div class="cards">{"".join(parts)}</div>', unsafe_allow_html=True)


def style_figure(figure, height: int = 300):
    figure.update_layout(
        height=height, margin=dict(l=8, r=8, t=12, b=8), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#263445", size=12),
        legend=dict(orientation="h", y=-0.2, title_text=""))
    figure.update_xaxes(gridcolor="#E6ECE9")
    figure.update_yaxes(gridcolor="#E6ECE9")
    return figure


def chart(title: str, frame, builder, empty: str) -> None:
    with st.container(border=True):
        st.markdown(f"**{title}**")
        if frame.empty:
            st.caption(empty)
        else:
            st.plotly_chart(style_figure(builder(frame)), width="stretch",
                            config={"displayModeBar": False})


def bar_h(frame, x: str, y: str):
    figure = px.bar(frame, x=x, y=y, orientation="h", text=x, color_discrete_sequence=PALETTE)
    figure.update_yaxes(autorange="reversed", title=None)
    return figure


def local_time(conn, iso: str) -> str:
    zone = ZoneInfo(settings.get(conn, "timezone"))
    return datetime.fromisoformat(iso).astimezone(zone).strftime("%d/%m %H:%M")


def tester_label(row: dict) -> str:
    return f"{row['name']} ({row['email']})" if row["name"] else row["email"]
