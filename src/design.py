"""Zippto Insights ledger design system."""
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.clean import ROOT

# Zippto Insights semantic palette (shared across every page and chart)
PRIMARY = "#0B6B4D"          # Emerald Ledger accent
PRIMARY_HOVER = "#08523A"
PRIMARY_SUBTLE = "#E6F1EC"
BG = "#F6F8F5"               # Warm sage-paper ledger canvas
SURFACE = "#FFFFFF"
PANEL = "#EFF3F0"
TEXT = "#0E1B16"             # Deep forest-obsidian ink
MUTED = "#6B7A73"            # Calm slate-sage
BORDER = "#DCE3DE"
GRID = "#E9EEEA"

DAY = "#C27803"              # Warm ledger amber (04:00–24:00 IST)
NIGHT = "#1D4ED8"            # Reference ledger blue (00:00–04:00 IST)
POSITIVE = "#0B6B4D"         # Emerald positive
NEGATIVE = "#B91C1C"         # Ledger crimson negative
WARNING = "#B45309"
CONTROL = "#6B7A73"          # Muted sage control
FREE_DELIVERY = "#0B6B4D"    # Emerald treatment

CITY_PALETTE = [PRIMARY, NIGHT, DAY, "#3A4A43"]
FONT_STACK = "Hanken Grotesk, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
DISPLAY_STACK = "Bricolage Grotesque, Hanken Grotesk, system-ui, sans-serif"
MONO_STACK = "IBM Plex Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

THEME_CSS = ROOT / "assets" / "theme.css"


def inject_theme() -> None:
    """Apply the scoped Zippto Insights stylesheet."""
    if THEME_CSS.exists():
        st.markdown(f"<style>{THEME_CSS.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def style_fig(
    fig: go.Figure,
    *,
    title: str | None = None,
    yaxis_title: str = "",
    xaxis_title: str = "",
    height: int = 330,
    show_legend: bool = True,
    legend_top: bool = True,
    hovermode: str = "x unified",
) -> go.Figure:
    """Apply consistent ledger typography, hairline gridlines, and hover formatting."""
    layout = dict(
        font=dict(family=FONT_STACK, size=12, color=TEXT),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin=dict(l=8, r=14, t=42 if title else 22, b=8),
        hovermode=hovermode,
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=BORDER, font=dict(family=FONT_STACK, size=12, color=TEXT)),
        xaxis=dict(
            title=xaxis_title,
            showgrid=False,
            linecolor=BORDER,
            linewidth=1,
            tickfont=dict(family=MONO_STACK, size=10.5, color=MUTED),
            title_font=dict(family=MONO_STACK, size=10.5, color=MUTED),
        ),
        yaxis=dict(
            title=yaxis_title,
            showgrid=True,
            gridcolor=GRID,
            gridwidth=1,
            zerolinecolor=BORDER,
            zerolinewidth=1,
            tickfont=dict(family=MONO_STACK, size=10.5, color=MUTED),
            title_font=dict(family=MONO_STACK, size=10.5, color=MUTED),
        ),
        showlegend=show_legend,
    )
    if title:
        layout["title"] = dict(text=title, x=0, xanchor="left", font=dict(size=13.5, color=TEXT, family=DISPLAY_STACK))
    if show_legend and legend_top:
        layout["legend"] = dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="left",
            x=0,
            title_text="",
            font=dict(family=MONO_STACK, size=10.5, color=MUTED),
        )
    fig.update_layout(**layout)
    return fig


def fmt_inr_exact(value: float, digits: int = 2) -> str:
    if pd.isna(value):
        return "n/a"
    sign = "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{digits}f}"


def fmt_num(value: float, digits: int = 0) -> str:
    if pd.isna(value):
        return "n/a"
    return f"{value:,.{digits}f}"


def fmt_signed_pp(value: float, digits: int = 1) -> str:
    if pd.isna(value):
        return "n/a"
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return f"{sign}{abs(value):.{digits}f} pp"


def fmt_p(value: float) -> str:
    if pd.isna(value):
        return "—"
    if value < 0.001:
        return "<0.001"
    return f"{value:.4f}"


def pill(text: str, tone: str = "neutral") -> str:
    cls = {
        "brand": "zi-pill zi-pill-brand",
        "pos": "zi-pill zi-pill-pos",
        "neg": "zi-pill zi-pill-neg",
        "warn": "zi-pill zi-pill-warn",
    }.get(tone, "zi-pill")
    return f'<span class="{cls}">{escape(text)}</span>'


def page_header(
    title: str,
    subtitle: str,
    *,
    eyebrow: str | None = None,
    pills: list[tuple[str, str]] | None = None,
    right_slot=None,
) -> None:
    """Spacious editorial page header with square cell-cursor eyebrow."""
    inject_theme()
    label = eyebrow or title.split("—")[0].strip()
    st.markdown(
        f'<div class="zi-eyebrow" style="margin:0.35rem 0 0.45rem 0;">{escape(label)}</div>',
        unsafe_allow_html=True,
    )
    if right_slot is None:
        st.title(title)
    else:
        left, right = st.columns([4.1, 1.3], vertical_alignment="center")
        with left:
            st.title(title)
        with right:
            right_slot()
    st.markdown(
        f'<p class="zi-subtitle" style="margin:0.4rem 0 0.9rem 0;line-height:1.6;">{escape(subtitle)}</p>',
        unsafe_allow_html=True,
    )
    if pills:
        html = "".join(pill(p_text, tone) for p_text, tone in pills)
        st.markdown(
            f'<div class="zi-pill-row" style="margin:0.15rem 0 0.55rem 0;">{html}</div>',
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="zi-topbar-rule" style="margin:1rem 0 1.25rem 0;"></div>',
        unsafe_allow_html=True,
    )


def scope_banner(text: str, tone: str = "warn") -> None:
    cls = "zi-info-banner" if tone == "info" else "zi-note-banner"
    st.markdown(f'<div class="{cls}">{escape(text)}</div>', unsafe_allow_html=True)


def decision_card(headline: str, evidence: list[tuple[str, str]], uncertainty: str) -> None:
    ev_html = "".join(
        f'<div class="zi-evidence-item"><strong>{escape(t)}</strong>{escape(body)}</div>'
        for t, body in evidence
    )
    html = (
        '<div class="zi-decision-box">'
        '<div class="zi-decision-kicker">Evidence-Based Recommendation</div>'
        f'<div class="zi-decision-headline">{escape(headline)}</div>'
        f'<div class="zi-evidence-grid">{ev_html}</div>'
        f'<div style="margin-top:0.7rem;font-size:0.79rem;color:{MUTED};">'
        f'<strong style="color:{TEXT};">Principal uncertainty:</strong> {escape(uncertainty)}'
        "</div></div>"
    )
    st.markdown(html, unsafe_allow_html=True)


def filter_pills(filters: dict, period_label: str) -> list[tuple[str, str]]:
    out = [(f"Period: {period_label}", "brand")]
    if filters.get("city"):
        out.append((f"City: {', '.join(filters['city'])}", "neutral"))
    if filters.get("hour_band"):
        out.append((f"Hours: {', '.join(b.title() for b in filters['hour_band'])}", "neutral"))
    if filters.get("week_start"):
        out.append((f"Weeks: {len(filters['week_start'])} selected", "neutral"))
    if filters.get("experiment_group"):
        groups = [g.replace("_", " ").title() for g in filters["experiment_group"]]
        out.append((f"Group: {', '.join(groups)}", "neutral"))
    return out
