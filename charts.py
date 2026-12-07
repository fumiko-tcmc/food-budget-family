"""Interactive Plotly charts for budget progress, luxury dining surplus, and spending analytics."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import plotly.graph_objects as go

from config import CLOSING_DAY, DEFAULT_MONTHLY_BUDGET, WEEKDAY_NAMES_JA
from cycle_utils import format_cycle_label, get_cycle_range, today_jst

COLOR_EMERALD = "#0F766E"
COLOR_GOLD = "#D97706"
COLOR_RED = "#DC2626"
COLOR_SLATE = "#64748B"
COLOR_BG = "#FFFFFF"


def build_cycle_pace_chart(
    cycle_key: str,
    receipts: list[dict[str, Any]],
    budget: int = DEFAULT_MONTHLY_BUDGET,
    as_of: date | None = None,
) -> go.Figure:
    """Cumulative spend vs ideal linear pace line for a billing cycle."""
    start_d, end_d = get_cycle_range(cycle_key, CLOSING_DAY)
    ref = as_of or today_jst()
    total_days = (end_d - start_d).days + 1

    # Daily totals map
    daily_spend: dict[date, int] = {}
    for r in receipts:
        try:
            d = date.fromisoformat(str(r["purchase_date"])[:10])
        except ValueError:
            continue
        daily_spend[d] = daily_spend.get(d, 0) + int(r.get("total_amount", 0) or 0)

    dates = [start_d + timedelta(days=i) for i in range(total_days)]
    ideal_vals = [round(budget * ((i + 1) / total_days)) for i in range(total_days)]

    actual_dates: list[date] = []
    actual_cum: list[int] = []
    running = 0
    last_actual_date = min(ref, end_d)
    for d in dates:
        if d <= last_actual_date or d in daily_spend:
            running += daily_spend.get(d, 0)
            actual_dates.append(d)
            actual_cum.append(running)

    fig = go.Figure()

    # Budget ceiling
    fig.add_hline(
        y=budget,
        line_dash="dot",
        line_color=COLOR_RED,
        line_width=1.5,
        annotation_text=f"月予算上限 ¥{budget:,}",
        annotation_position="top left",
        annotation_font_color=COLOR_RED,
    )

    # Ideal pace line
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=ideal_vals,
            mode="lines",
            name="理想消化ペース",
            line=dict(color=COLOR_SLATE, width=2, dash="dash"),
            hovertemplate="%{x|%m/%d}<br>理想累計: ¥%{y:,.0f}<extra></extra>",
        )
    )

    # Actual cumulative line
    line_color = COLOR_RED if (actual_cum and actual_cum[-1] > budget) else COLOR_EMERALD
    fig.add_trace(
        go.Scatter(
            x=actual_dates,
            y=actual_cum,
            mode="lines+markers",
            name="実累計支出",
            line=dict(color=line_color, width=3),
            marker=dict(size=6),
            fill="tozeroy",
            fillcolor="rgba(15, 118, 110, 0.08)" if line_color == COLOR_EMERALD else "rgba(220, 38, 38, 0.08)",
            hovertemplate="%{x|%m/%d}<br>実累計: ¥%{y:,.0f}<extra></extra>",
        )
    )

    fig.update_layout(
        title=dict(text=f"消化ペース推移（{format_cycle_label(cycle_key)}）", font=dict(size=15)),
        margin=dict(l=10, r=10, t=46, b=10),
        height=310,
        paper_bgcolor=COLOR_BG,
        plot_bgcolor=COLOR_BG,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(tickprefix="¥", tickformat=",", gridcolor="#E2E8F0", rangemode="tozero"),
        xaxis=dict(tickformat="%m/%d", gridcolor="#F1F5F9"),
        hovermode="x unified",
    )
    return fig


def build_monthly_surplus_chart(
    cycle_summaries: list[dict[str, Any]],
) -> go.Figure:
    """Bar chart of monthly confirmed luxury dining out budget (surplus)."""
    if not cycle_summaries:
        fig = go.Figure()
        fig.update_layout(height=280, paper_bgcolor=COLOR_BG, plot_bgcolor=COLOR_BG)
        return fig

    df = pd.DataFrame(cycle_summaries)
    labels = [f"{int(k.split('-')[1])}月度\n({k[:4]})" for k in df["cycle_key"]]
    surpluses = df["remaining_budget"].tolist()
    spent = df["total_spent"].tolist()
    colors = [COLOR_GOLD if s >= 15000 else (COLOR_EMERALD if s >= 0 else COLOR_RED) for s in surpluses]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=labels,
            y=surpluses,
            marker_color=colors,
            text=[f"¥{s:,}" for s in surpluses],
            textposition="outside",
            name="豪華外食 確定枠",
            customdata=spent,
            hovertemplate="%{x}<br>確定外食枠: ¥%{y:,.0f}<br>累計支出: ¥%{customdata:,.0f}<extra></extra>",
        )
    )

    fig.add_hline(y=0, line_color="#94A3B8", line_width=1)
    y_max = max([max(surpluses), 20000]) * 1.22
    y_min = min([min(surpluses), 0]) * 1.15

    fig.update_layout(
        title=dict(text="月別「豪華外食」確定枠（余剰予算）推移", font=dict(size=15)),
        margin=dict(l=10, r=10, t=46, b=10),
        height=310,
        paper_bgcolor=COLOR_BG,
        plot_bgcolor=COLOR_BG,
        yaxis=dict(tickprefix="¥", tickformat=",", gridcolor="#E2E8F0", range=[y_min, y_max]),
        xaxis=dict(gridcolor="#F8FAFC"),
        showlegend=False,
    )
    return fig


def build_store_share_chart(receipts: list[dict[str, Any]]) -> go.Figure:
    """Donut chart of spending share by store."""
    totals: dict[str, int] = {}
    for r in receipts:
        st_name = r.get("store_name") or "その他"
        totals[st_name] = totals.get(st_name, 0) + int(r.get("total_amount", 0) or 0)

    if not totals:
        fig = go.Figure()
        fig.update_layout(height=280, paper_bgcolor=COLOR_BG)
        return fig

    sorted_items = sorted(totals.items(), key=lambda x: x[1], reverse=True)
    fig = go.Figure(
        data=[
            go.Pie(
                labels=[k for k, _ in sorted_items],
                values=[v for _, v in sorted_items],
                hole=0.48,
                textinfo="label+percent",
                hovertemplate="%{label}<br>¥%{value:,.0f} (%{percent})<extra></extra>",
                marker=dict(colors=["#0F766E", "#D97706", "#2563EB", "#7C3AED", "#DB2777", "#64748B"]),
            )
        ]
    )
    fig.update_layout(
        title=dict(text="店舗別 支出シェア", font=dict(size=15)),
        margin=dict(l=10, r=10, t=46, b=10),
        height=290,
        paper_bgcolor=COLOR_BG,
        showlegend=False,
    )
    return fig


def build_weekday_chart(receipts: list[dict[str, Any]]) -> go.Figure:
    """Bar chart of spending by day of week (highlighting Mon-Thu weekday leaks)."""
    sums = [0] * 7
    counts = [0] * 7
    for r in receipts:
        dow = int(r.get("day_of_week", 0))
        if 0 <= dow <= 6:
            sums[dow] += int(r.get("total_amount", 0) or 0)
            counts[dow] += 1

    colors = [COLOR_RED if i <= 3 else COLOR_EMERALD for i in range(7)]
    fig = go.Figure(
        data=[
            go.Bar(
                x=WEEKDAY_NAMES_JA,
                y=sums,
                marker_color=colors,
                text=[f"{c}回" if c > 0 else "" for c in counts],
                textposition="outside",
                customdata=counts,
                hovertemplate="%{x}曜日<br>合計: ¥%{y:,.0f}<br>回数: %{customdata}回<extra></extra>",
            )
        ]
    )
    fig.update_layout(
        title=dict(text="曜日別 支出＆来店回数（赤＝平日接触 月〜木）", font=dict(size=15)),
        margin=dict(l=10, r=10, t=46, b=10),
        height=290,
        paper_bgcolor=COLOR_BG,
        plot_bgcolor=COLOR_BG,
        yaxis=dict(tickprefix="¥", tickformat=",", gridcolor="#E2E8F0", rangemode="tozero"),
        showlegend=False,
    )
    return fig


def build_item_price_trend_chart(items: list[dict[str, Any]], query: str) -> go.Figure:
    """Line chart of unit price history for a searched item."""
    if len(items) < 2:
        fig = go.Figure()
        fig.update_layout(height=220, paper_bgcolor=COLOR_BG)
        return fig

    ordered = sorted(items, key=lambda x: str(x.get("purchase_date", "")))
    fig = go.Figure(
        data=[
            go.Scatter(
                x=[str(it.get("purchase_date", ""))[:10] for it in ordered],
                y=[int(it.get("unit_price", 0) or 0) for it in ordered],
                mode="lines+markers",
                text=[f"{it.get('store_name', '')} / {it.get('item_name', '')}" for it in ordered],
                line=dict(color=COLOR_EMERALD, width=2.5),
                marker=dict(size=8, color=COLOR_GOLD),
                hovertemplate="%{x}<br>単価: ¥%{y:,.0f}<br>%{text}<extra></extra>",
            )
        ]
    )
    fig.update_layout(
        title=dict(text=f"「{query}」の単価推移", font=dict(size=14)),
        margin=dict(l=10, r=10, t=42, b=10),
        height=240,
        paper_bgcolor=COLOR_BG,
        plot_bgcolor=COLOR_BG,
        yaxis=dict(tickprefix="¥", tickformat=",", gridcolor="#E2E8F0"),
        xaxis=dict(gridcolor="#F1F5F9"),
    )
    return fig
