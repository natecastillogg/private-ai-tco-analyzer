import streamlit as st
from pathlib import Path
from datetime import date, datetime
import io

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

# ─── Engine imports (pure functions) ───
from engine.models import (
    PlatformPricingInputs,
    TCOBaseline,
    ColoInputs,
    ConsumptionInputs,
    WorkloadProfile,
)
from engine.tco import calculate_tco, calculate_consumption
from engine.tokenomics import calculate_tokenomics
from engine.token_demand import calculate_token_demand
from engine.projections import (
    cumulative_spend_series,
    consumption_cumulative_series,
    value_driver_breakdown,
    blended_price_per_1m,
    cost_waterfall_buildup,
)
from engine.results_metrics import (
    primary_blended_per_1m,
    savings_and_pct,
    time_to_next_token_ms,
    annual_power_cost,
)
from engine.config_validator import (
    model_fit_table,
    finetune_table,
    peak_throughput,
)
from engine.pricing_fetcher import hyperscaler_pricing_for_model, cloud_provider_label

# ─── Data constants ───
from data.constants import (
    BILLING_CONSTANTS,
    PLATFORM_CONFIGS,
    GPU_SPECS,
    EXPANSION_RACKS,
    MODEL_VRAM_GB,
    PRECISION_SPECS,
    CLOUD_MODEL_PRICES,
    OSS_MODELS,
    OSS_MODEL_META,
    CODEGEN_TOOLS,
    WORKLOAD_OUTPUT_PCT,
)

# ─── Export functions ───
from exports.excel_export import generate_excel, generate_consumption_excel
from exports.csv_export import generate_csv, generate_consumption_csv
from exports.pdf_export import generate_pdf, generate_consumption_pdf
from exports.pptx_export import generate_pptx, generate_consumption_pptx


@st.cache_data(ttl=3600, show_spinner=False)
def _hyperscaler_pricing_cached(model_name: str, output_token_pct: float) -> object:
    return hyperscaler_pricing_for_model(model_name, output_token_pct)


# ─────────────────────────────────────────────────────────────────────────────
# CHART BUILDERS
# ─────────────────────────────────────────────────────────────────────────────

def build_tco_grouped_bar(tco, provider="Cloud", term_years=3):
    """Grouped bars: Platform, Cloud, DIY term totals. Platform bar stacks colo as a distinct segment."""
    has_colo = tco.colo_3yr > 0
    platform_base = tco.platform_3yr_total - tco.colo_3yr
    _yr_label = f"{term_years}-Year"

    bars = []
    if has_colo:
        bars.append(go.Bar(
            x=[f"Platform {_yr_label}"],
            y=[platform_base],
            name="Platform (infrastructure)",
            marker_color="#0099FF",
            hovertemplate="Platform Infrastructure: $%{y:,.0f}<extra></extra>",
        ))
        bars.append(go.Bar(
            x=[f"Platform {_yr_label}"],
            y=[tco.colo_3yr],
            name="Colocation",
            marker_color="#2B4A7A",
            text=[f"${tco.platform_3yr_total:,.0f}"],
            textposition="outside",
            textfont=dict(color="#263040", size=12, family="Inter, sans-serif"),
            hovertemplate="Colocation: $%{y:,.0f}<extra></extra>",
        ))
    else:
        bars.append(go.Bar(
            x=[f"Platform {_yr_label}"],
            y=[tco.platform_3yr_total],
            name="Platform",
            marker_color="#0099FF",
            text=[f"${tco.platform_3yr_total:,.0f}"],
            textposition="outside",
            textfont=dict(color="#263040", size=12, family="Inter, sans-serif"),
        ))

    bars.append(go.Bar(
        x=[f"{provider} {_yr_label}"],
        y=[tco.cloud_3yr_total],
        name=provider,
        marker_color="#FF6B35",
        text=[f"${tco.cloud_3yr_total:,.0f}"],
        textposition="outside",
        textfont=dict(color="#263040", size=12, family="Inter, sans-serif"),
    ))
    bars.append(go.Bar(
        x=[f"DIY {_yr_label}"],
        y=[tco.diy_3yr_total],
        name="DIY",
        marker_color="#614767",
        text=[f"${tco.diy_3yr_total:,.0f}"],
        textposition="outside",
        textfont=dict(color="#263040", size=12, family="Inter, sans-serif"),
    ))

    fig = go.Figure(data=bars)
    fig.update_yaxes(tickformat="$,.0f", showgrid=True, gridcolor="#F2F2F2", tickfont=dict(color="#4A5568"))
    fig.update_xaxes(tickfont=dict(size=13, color="#263040", family="Inter, sans-serif"))
    fig.update_layout(
        barmode="stack",
        height=380,
        showlegend=has_colo,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.28,
            xanchor="center",
            x=0.5,
            font=dict(size=11),
        ),
        margin=dict(l=20, r=20, t=40, b=45 if has_colo else 20),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color="#333333"),
    )
    return fig


def build_cumulative_spend_chart(tco, subscription_years=3, provider="Cloud", cloud_price_growth_pct=0.0):
    """Line chart: cumulative spend over subscription term — Platform vs Cloud vs DIY, month by month."""
    total_months = subscription_years * 12

    _series = cumulative_spend_series(
        platform_3yr_total=tco.platform_3yr_total,
        platform_hardware_cost=tco.platform_hardware_cost,
        cloud_3yr_total=tco.cloud_3yr_total,
        diy_hardware_est=tco.diy_hardware_est,
        diy_engineering=tco.diy_engineering,
        diy_3yr_total=tco.diy_3yr_total,
        subscription_years=subscription_years,
        cloud_price_growth_pct=cloud_price_growth_pct,
    )
    months = _series.months
    platform_cumulative = _series.platform_cumulative
    cloud_cumulative = _series.cloud_cumulative
    diy_cumulative = _series.diy_cumulative
    crossover_month = _series.crossover_month

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=months, y=platform_cumulative,
        name="Platform (subscription)",
        mode="lines",
        line=dict(color="#0099FF", width=3),
        hovertemplate="Month %{x}: $%{y:,.0f}<extra>Platform</extra>",
    ))
    fig.add_trace(go.Scatter(
        x=months, y=cloud_cumulative,
        name=provider,
        mode="lines",
        line=dict(color="#FF6B35", width=2, dash="dash"),
        hovertemplate="Month %{x}: $%{y:,.0f}<extra>" + provider + "</extra>",
    ))
    fig.add_trace(go.Scatter(
        x=months, y=diy_cumulative,
        name="DIY build",
        mode="lines",
        line=dict(color="#614767", width=2, dash="dot"),
        hovertemplate="Month %{x}: $%{y:,.0f}<extra>DIY</extra>",
    ))

    if crossover_month:
        crossover_val = platform_cumulative[crossover_month]
        fig.add_vline(
            x=crossover_month,
            line_width=1, line_dash="solid", line_color="#263040",
            annotation_text=f"  Payback: Mo. {crossover_month}",
            annotation_position="top right",
            annotation_font=dict(color="#263040", size=11),
        )
        fig.add_scatter(
            x=[crossover_month], y=[crossover_val],
            mode="markers",
            marker=dict(color="#263040", size=10, symbol="circle"),
            showlegend=False,
            hoverinfo="skip",
        )

    step = 6 if total_months <= 36 else 12
    tick_vals = list(range(0, total_months + 1, step))
    tick_text = [f"Mo {m}" for m in tick_vals]

    fig.update_yaxes(tickformat="$,.0f", showgrid=True, gridcolor="#F2F2F2", tickfont=dict(color="#4A5568"))
    fig.update_xaxes(
        title="Month",
        tickvals=tick_vals,
        ticktext=tick_text,
        tickfont=dict(color="#263040"),
    )
    fig.update_layout(
        height=400,
        margin=dict(l=20, r=20, t=20, b=40),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color="#333333"),
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="left", x=0),
    )
    return fig


def build_consumption_cumulative_chart(gl, provider="Cloud", cloud_price_growth_pct=0.0):
    """Line chart: Consumption vs cloud cumulative spend — both linear (no capex spike)."""
    _series = consumption_cumulative_series(
        term_months=gl.term_months,
        monthly_payment=gl.monthly_payment,
        colo_total=gl.colo_total,
        cloud_total=gl.cloud_total,
        cloud_price_growth_pct=cloud_price_growth_pct,
    )
    months = _series.months
    gl_cumulative = _series.consumption_cumulative
    cloud_cumulative = _series.cloud_cumulative
    crossover_month = _series.crossover_month

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=months, y=gl_cumulative,
        name="Platform Consumption",
        mode="lines",
        line=dict(color="#0099FF", width=3),
        hovertemplate="Month %{x}: $%{y:,.0f}<extra>Consumption</extra>",
    ))
    fig.add_trace(go.Scatter(
        x=months, y=cloud_cumulative,
        name=provider,
        mode="lines",
        line=dict(color="#FF6B35", width=2, dash="dash"),
        hovertemplate="Month %{x}: $%{y:,.0f}<extra>" + provider + "</extra>",
    ))

    if crossover_month:
        fig.add_vline(
            x=crossover_month,
            line_width=1, line_dash="solid", line_color="#263040",
            annotation_text=f"  Crossover: Mo. {crossover_month}",
            annotation_position="top right",
            annotation_font=dict(color="#263040", size=11),
        )

    step = 6 if gl.term_months <= 36 else 12
    tick_vals = list(range(0, gl.term_months + 1, step))
    tick_text = [f"Mo {m}" for m in tick_vals]

    fig.update_yaxes(tickformat="$,.0f", showgrid=True, gridcolor="#F2F2F2", tickfont=dict(color="#4A5568"))
    fig.update_xaxes(
        title="Month",
        tickvals=tick_vals,
        ticktext=tick_text,
        tickfont=dict(color="#263040"),
    )
    fig.update_layout(
        height=400,
        margin=dict(l=20, r=20, t=20, b=40),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color="#333333"),
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="left", x=0),
    )
    return fig


def build_value_drivers_chart(tco, provider="Cloud"):
    """Horizontal bar: what drives Platform savings vs cloud — from gross to net adjusted."""
    _drivers = value_driver_breakdown(
        savings_vs_cloud_gross=tco.savings_vs_cloud_gross,
        cloud_egress_3yr=getattr(tco, "cloud_egress_3yr", 0.0),
        savings_vs_cloud_adjusted=tco.savings_vs_cloud_adjusted,
    )
    egress_savings = _drivers.egress_savings
    compute_savings = _drivers.compute_savings
    mgmt_deduction = _drivers.mgmt_deduction
    net_adjusted = _drivers.net_adjusted

    drivers = []
    values = []
    colors = []
    texts = []

    if compute_savings > 0:
        drivers.append(f"{provider} Compute Avoidance")
        values.append(compute_savings)
        colors.append("#2B4A7A")
        texts.append(f"${compute_savings:,.0f}")

    if egress_savings > 0:
        drivers.append("Data Transfer Avoided")
        values.append(egress_savings)
        colors.append("#0099FF")
        texts.append(f"${egress_savings:,.0f}")

    drivers.append("IT Management Overhead")
    values.append(mgmt_deduction)
    colors.append("#C05621")
    texts.append(f"(${abs(mgmt_deduction):,.0f})")

    drivers.append("Net Adjusted Savings")
    values.append(net_adjusted)
    colors.append("#263040")
    texts.append(f"${net_adjusted:,.0f}")

    fig = go.Figure(go.Bar(
        x=values,
        y=drivers,
        orientation="h",
        marker_color=colors,
        text=texts,
        textposition="outside",
        textfont=dict(family="Inter, sans-serif", size=11),
        hovertemplate="%{y}: %{text}<extra></extra>",
    ))
    fig.add_vline(x=0, line_width=1, line_color="#CBD5E0")
    fig.update_xaxes(tickformat="$,.0f", showgrid=True, gridcolor="#F2F2F2", zeroline=False)
    fig.update_yaxes(tickfont=dict(color="#263040", size=11))
    fig.update_layout(
        height=max(200, len(drivers) * 60 + 60),
        margin=dict(l=20, r=120, t=20, b=20),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color="#333333"),
        showlegend=False,
    )
    return fig


def build_cost_waterfall(tco, term_years=3):
    """Waterfall: Platform total-cost-of-ownership build-up.

    Renders engine.projections.cost_waterfall_buildup: subscription (quote) +
    expansion + colocation + power + ops labor - residual = 'Platform {term}-yr TCO'.
    The segment amounts sum exactly to the labeled total, so the bars reconcile by
    construction (the total differs from the headline Platform total by the residual
    credit only). Zero-value items are dropped to avoid connector gaps.
    """
    wf = cost_waterfall_buildup(
        platform_3yr_total=tco.platform_3yr_total,
        platform_expansion_cost=getattr(tco, "platform_expansion_cost", 0.0),
        colo_3yr=getattr(tco, "colo_3yr", 0.0),
        platform_power_3yr=tco.platform_power_3yr,
        platform_residual_value=tco.platform_residual_value,
        term_years=term_years,
        platform_fte_3yr=getattr(tco, "platform_fte_3yr", 0.0),
    )

    labels = [s.label for s in wf.segments] + [wf.total_label]
    values = [s.amount for s in wf.segments] + [0]
    measures = ["relative"] * len(wf.segments) + ["total"]
    text_labels = [f"${abs(s.amount):,.0f}" for s in wf.segments] + [f"${wf.total:,.0f}"]

    fig = go.Figure(
        go.Waterfall(
            x=labels,
            y=values,
            measure=measures,
            text=text_labels,
            textposition="outside",
            connector={"line": {"color": "#CBD5E0", "width": 1, "dash": "dot"}},
            increasing={"marker": {"color": "#2B4A7A"}},
            decreasing={"marker": {"color": "#0099FF"}},
            totals={"marker": {"color": "#263040"}},
            textfont=dict(family="Inter, sans-serif", size=11, color="#263040"),
        )
    )
    fig.update_yaxes(
        tickformat="$,.0f",
        showgrid=True,
        gridcolor="#F2F2F2",
        tickfont=dict(color="#4A5568"),
        rangemode="tozero",
    )
    fig.update_xaxes(tickfont=dict(color="#263040", family="Inter, sans-serif"))
    fig.update_layout(
        height=440,
        margin=dict(l=20, r=20, t=30, b=20),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color="#333333"),
        showlegend=False,
    )
    return fig


def build_gpu_hr_dataframe(tco, config_name, hyperscaler, term_years=3):
    """DataFrame: GPU/hr economics comparison"""
    _yr = term_years
    data = {
        "Scenario": ["Platform (Amortized)", f"{hyperscaler.provider} (Public Rate)", "DIY (Equivalent)"],
        f"{_yr}-Year Total": [
            f"${tco.platform_3yr_total:,.0f}",
            f"${tco.cloud_3yr_total:,.0f}",
            f"${tco.diy_3yr_total:,.0f}",
        ],
        f"GPU Hours ({_yr}yr)": [
            f"{tco.platform_gpu_hours_3yr:,.0f}",
            f"{tco.cloud_gpu_hours_3yr:,.0f}",
            f"{tco.diy_gpu_hours_3yr:,.0f}",
        ],
        "$/GPU Hour": [
            f"${tco.platform_cost_per_gpu_hr:.2f}",
            f"${hyperscaler.gpu_hr_equivalent:.2f}",
            f"${tco.diy_cost_per_gpu_hr:.2f}",
        ]
    }
    return pd.DataFrame(data)


def build_tokenomics_chart(tok, extra_models=None, output_token_pct=0.50):
    """Grouped bar: cost per 1M tokens — Platform at 3 utilization levels vs selected cloud models.

    extra_models: list of (model_name, CLOUD_MODEL_PRICES entry) for additional model bars.
    """
    _CLOUD_COLORS = ["#FF6B35", "#D4455E", "#9B59B6", "#E67E22", "#2980B9", "#16A085"]
    bars = [
        go.Bar(
            name="Platform @ 50% util",
            x=["Cost / 1M Tokens"],
            y=[tok.platform_cost_at_50pct_util],
            marker_color="#9AAFBA",
            text=[f"${tok.platform_cost_at_50pct_util:.2f}"],
            textposition="outside",
            textfont=dict(family="Inter, sans-serif", color="#333333"),
        ),
        go.Bar(
            name="Platform @ 70% util",
            x=["Cost / 1M Tokens"],
            y=[tok.platform_cost_at_70pct_util],
            marker_color="#2B4A7A",
            text=[f"${tok.platform_cost_at_70pct_util:.2f}"],
            textposition="outside",
            textfont=dict(family="Inter, sans-serif", color="#333333"),
        ),
        go.Bar(
            name="Platform @ 90% util",
            x=["Cost / 1M Tokens"],
            y=[tok.platform_cost_at_90pct_util],
            marker_color="#0099FF",
            text=[f"${tok.platform_cost_at_90pct_util:.2f}"],
            textposition="outside",
            textfont=dict(family="Inter, sans-serif", color="#333333"),
        ),
    ]
    # Add a bar for each selected cloud model
    _models_to_chart = extra_models or [(tok.provider, {"input": tok.cloud_input_price_per_1m, "output": tok.cloud_output_price_per_1m})]
    for _idx, (_mname, _mp) in enumerate(_models_to_chart):
        _cost = blended_price_per_1m(_mp["input"], _mp["output"], output_token_pct)
        bars.append(go.Bar(
            name=_mname,
            x=["Cost / 1M Tokens"],
            y=[_cost],
            marker_color=_CLOUD_COLORS[_idx % len(_CLOUD_COLORS)],
            text=[f"${_cost:.2f}"],
            textposition="outside",
            textfont=dict(family="Inter, sans-serif", color="#333333"),
        ))
    fig = go.Figure(data=bars)
    fig.update_layout(
        barmode="group",
        height=400,
        yaxis_title="USD per 1M Tokens",
        margin=dict(l=20, r=20, t=20, b=60),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color="#333333"),
        yaxis=dict(showgrid=True, gridcolor="#F2F2F2", tickfont=dict(color="#4A5568")),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.25,
            xanchor="center",
            x=0.5,
            font=dict(size=11),
        ),
    )
    return fig


def _fig_to_png(fig, width=1050, height=None):
    """Convert a Plotly figure to PNG bytes via kaleido. Returns None on failure."""
    try:
        kwargs = {"format": "png", "width": width, "scale": 2}
        if height is not None:
            kwargs["height"] = height
        return pio.to_image(fig, **kwargs)
    except Exception:
        return None


def _build_chart_images(tco, hp, subscription_years, tok_result=None, tok_demand=None, cloud_price_growth_pct=0.0):
    """Render all PDF/PPTX charts to PNG bytes. Returns dict keyed by chart name."""
    # TCO-comparison charts name the cloud provider, not the model.
    provider = getattr(tco, "cloud_provider_label", None) or getattr(hp, "provider", "Cloud")
    charts = {}
    charts["tco_bar"] = _fig_to_png(build_tco_grouped_bar(tco, provider, subscription_years), height=280)
    charts["cumulative_spend"] = _fig_to_png(
        build_cumulative_spend_chart(tco, subscription_years, provider, cloud_price_growth_pct), height=300
    )
    charts["value_drivers"] = _fig_to_png(build_value_drivers_chart(tco, provider), height=250)
    charts["cost_waterfall"] = _fig_to_png(build_cost_waterfall(tco, subscription_years), height=320)
    if tok_result:
        _extra = [(mn, CLOUD_MODEL_PRICES[mn]) for mn in (tok_demand or {}).get("cloud_models", []) if mn in CLOUD_MODEL_PRICES]
        charts["tokenomics"] = _fig_to_png(
            build_tokenomics_chart(tok_result, extra_models=_extra or None, output_token_pct=tok_result.output_token_pct),
            height=280,
        )
    return {k: v for k, v in charts.items() if v is not None}


def _build_consumption_chart_images(gl, tok_result=None, tok_demand=None, cloud_price_growth_pct=0.0):
    """Render Consumption-mode PDF/PPTX charts to PNG bytes."""
    provider = gl.provider if hasattr(gl, "provider") else "Cloud"
    charts = {}
    charts["consumption_cumulative"] = _fig_to_png(
        build_consumption_cumulative_chart(gl, provider, cloud_price_growth_pct), height=300
    )
    if tok_result:
        _extra = [(mn, CLOUD_MODEL_PRICES[mn]) for mn in (tok_demand or {}).get("cloud_models", []) if mn in CLOUD_MODEL_PRICES]
        charts["tokenomics"] = _fig_to_png(
            build_tokenomics_chart(tok_result, extra_models=_extra or None, output_token_pct=tok_result.output_token_pct),
            height=280,
        )
    return {k: v for k, v in charts.items() if v is not None}


# ─────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Private AI Platform TCO Analyzer",
    layout="wide",
    page_icon="🖥️",
    initial_sidebar_state="expanded"
)

# ─────────────────────────────────────────────────────────────────────────────
# THEME CSS (dark)
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');

/* Theme tokens (edit here to retheme):
   bg #04070D · surface #10131C · border #1D2431 · text #D5DBE6 · muted #A3ABB9 · accent #0099FF */

html, body, [class*="css"], .stApp {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
.stApp { background-color: #04070D; color: #D5DBE6; }

/* Sidebar */
[data-testid="stSidebar"] { background-color: #0A0D14 !important; border-right: 1px solid #1D2431; }
[data-testid="stSidebar"] .stMarkdown p, [data-testid="stSidebar"] .stMarkdown h2,
[data-testid="stSidebar"] .stMarkdown h3, [data-testid="stSidebar"] .stCaption,
[data-testid="stSidebar"] label, [data-testid="stSidebar"] p { color: #D5DBE6 !important; }
[data-testid="stSidebar"] .stSelectbox label, [data-testid="stSidebar"] .stRadio label,
[data-testid="stSidebar"] .stTextInput label, [data-testid="stSidebar"] .stNumberInput label {
    color: #A3ABB9 !important; font-size: 0.85rem; font-weight: 600; letter-spacing: 0.03em; text-transform: uppercase;
}
[data-testid="stSidebar"] .stInfo { background-color: rgba(0, 153, 255, 0.12) !important; border-left: 3px solid #0099FF !important; }
[data-testid="stSidebar"] .stInfo p { color: #D5DBE6 !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p { color: #A3ABB9 !important; }
[data-testid="stSidebar"] hr { border-color: rgba(0, 153, 255, 0.3) !important; }

/* Headings */
h1 { color: #D5DBE6; font-weight: 700; letter-spacing: -0.02em; }
h2 { color: #D5DBE6; font-weight: 700; border-bottom: 1px solid #1D2431; padding-bottom: 6px; }
h3 { color: #E4E9F2; font-weight: 600; }

/* Tabs */
.stTabs [data-baseweb="tab-list"] { gap: 2px; background-color: #10131C; border-radius: 6px 6px 0 0; padding: 4px 4px 0 4px; border-bottom: 1px solid #1D2431; }
.stTabs [data-baseweb="tab"] { color: #A3ABB9; font-weight: 600; font-size: 0.88rem; letter-spacing: 0.02em; padding: 8px 16px; border-radius: 4px 4px 0 0; background-color: transparent; }
.stTabs [aria-selected="true"] { background-color: #04070D !important; color: #0099FF !important; border-bottom: 3px solid #0099FF !important; }
.stTabs [data-baseweb="tab"]:hover { color: #0099FF !important; background-color: rgba(0, 153, 255, 0.08) !important; }

/* Metric cards */
[data-testid="metric-container"] { background-color: #10131C; border: 1px solid #1D2431; border-top: 3px solid #0099FF; border-radius: 4px; padding: 16px 12px 12px 12px; }
[data-testid="metric-container"] [data-testid="stMetricLabel"] { color: #A3ABB9; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; }
[data-testid="metric-container"] [data-testid="stMetricValue"] { color: #D5DBE6; font-size: 1.6rem; font-weight: 700; }

/* Buttons */
.stButton > button[kind="primary"] { background-color: #0099FF !important; border: none !important; color: #04070D !important; font-weight: 700 !important; font-size: 0.9rem !important; letter-spacing: 0.04em !important; border-radius: 4px !important; padding: 10px 20px !important; transition: background-color 0.15s ease !important; }
.stButton > button[kind="primary"]:hover { background-color: #0080D6 !important; }
.stButton > button[kind="secondary"] { border: 1.5px solid #2B3446 !important; color: #D5DBE6 !important; font-weight: 600 !important; border-radius: 4px !important; }
.stButton > button[kind="secondary"]:hover { border-color: #0099FF !important; color: #0099FF !important; }
[data-testid="stSidebar"] .stButton > button { background-color: transparent !important; border: 1.5px solid #2B3446 !important; color: #D5DBE6 !important; font-weight: 600 !important; border-radius: 4px !important; }
[data-testid="stSidebar"] .stButton > button:hover { background-color: rgba(0, 153, 255, 0.15) !important; border-color: #0099FF !important; color: #0099FF !important; }

[data-testid="stNotification"] { border-radius: 4px !important; border-left-width: 4px !important; }
hr { border: none; border-top: 1px solid #1D2431; margin: 16px 0; }
[data-testid="stDataFrame"] { border: 1px solid #1D2431; border-radius: 4px; overflow: hidden; }
.stApp h3 { margin-top: 24px; }

/* Input labels */
.stTextInput label, .stNumberInput label, .stSelectbox label, .stSlider label, .stMultiSelect label,
.stCheckbox label, .stRadio label, .stTextArea label { color: #A3ABB9 !important; font-weight: 600 !important; font-size: 0.85rem !important; letter-spacing: 0.02em !important; }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR — CUSTOMER & SESSION SETUP
# ─────────────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("""
<div style="padding: 8px 0 16px 0;">
  <div style="color:#0099FF; font-size:0.72rem; font-weight:700; letter-spacing:0.12em; text-transform:uppercase; margin-bottom:4px;">Private AI Platform</div>
  <div style="color:#FFFFFF; font-size:1.3rem; font-weight:700; line-height:1.2;">TCO Analyzer</div>
  <div style="color:#9AAFBA; font-size:0.78rem; margin-top:4px;">v0.9 · Illustrative demo</div>
</div>
""", unsafe_allow_html=True)
    st.divider()

    # ── Pricing Mode ──
    st.markdown("### Pricing Mode")
    pricing_mode = st.radio(
        "Select pricing motion",
        ["CapEx", "Consumption (OpEx)"],
        label_visibility="collapsed",
        help="CapEx: one-time subscription SKU. Consumption: monthly OpEx metered by GPU/hr at committed utilization."
    )
    subscription_years = st.radio("Subscription Term", [3, 5], horizontal=True)
    st.divider()

    # ── Use Cases ──
    st.markdown("### Use Cases")
    use_cases = st.multiselect(
        "Select all that apply",
        [
            "Knowledge Worker Productivity",
            "Software Development & Code Generation",
            "Customer & Employee Service Automation",
            "Document Intelligence & Contract Analysis",
            "Research & Data Science",
            "Predictive Analytics & Traditional ML",
            "Multi-Agent Automation",
            "Market & Competitive Intelligence",
            "Security Operations (SecOps)",
            "Healthcare & Clinical AI",
            "Medical Imaging & Diagnostics",
            "Financial Risk & Compliance",
            "Supply Chain & Operations",
        ],
        default=["Knowledge Worker Productivity"],
    )
    st.divider()

    # ── Platform Config selector ──
    st.markdown("### Platform Configuration")
    selected_config = st.selectbox(
        "T-Shirt Size",
        options=list(PLATFORM_CONFIGS.keys())
    )
    cfg = PLATFORM_CONFIGS[selected_config]

    st.info(
        f"**{cfg['gpu_count']}x {cfg['gpu_type']}**  \n"
        f"VRAM: {cfg['total_vram_gb']} GB  \n"
        f"Storage: {cfg['storage_tb']} TB  \n"
        f"Air-gapped: {'✅' if cfg['air_gapped'] else '❌'}  \n"
        f"*{cfg['best_for']}*"
    )

    # ── Run & Reset buttons ──
    run_btn = st.button(
        "▶ Run Analysis",
        type="primary",
        use_container_width=True,
    )
    reset_btn = st.button("↺ Reset Form", use_container_width=True)
    if reset_btn:
        st.session_state.clear()
        st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PANEL — 2 TABS
# ─────────────────────────────────────────────────────────────────────────────

tabs = st.tabs([
    "💰 Pricing & Baseline",
    "🖥 Config Validator",
    "📊 Results"
])

# ── Cloud services session state ──
if "cloud_services" not in st.session_state:
    st.session_state.cloud_services = []


# ─── TAB 1: Pricing & Baseline ───
with tabs[0]:
    st.header("Pricing & Baseline")

    # ── Consumption Pricing (top when in GL mode) ──
    gl_gpu_hr_rate = 0.0
    gl_committed_util = 0.70

    if pricing_mode == "Consumption (OpEx)":
        st.info(
            "Consumption bills monthly based on contracted GPU utilization. "
            "Enter the GPU/hr rate from your consumption-pricing estimate and the committed utilization tier."
        )
        gl_col1, gl_col2, gl_col3 = st.columns(3)
        with gl_col1:
            gl_gpu_hr_rate = st.number_input(
                "Consumption GPU/hr rate ($)",
                min_value=0.0, max_value=100.0, value=0.0, step=0.01, format="%.4f",
                help="Per-GPU-hour rate from your consumption-pricing estimate."
            )
        with gl_col2:
            gl_committed_util_pct = st.selectbox(
                "Committed utilization tier",
                [50, 60, 70, 80],
                index=2,
                format_func=lambda x: f"{x}%",
                help="The contracted utilization rate that sets your monthly bill."
            )
            gl_committed_util = gl_committed_util_pct / 100
        with gl_col3:
            if gl_gpu_hr_rate > 0:
                cfg_gl = PLATFORM_CONFIGS[selected_config]
                gl_monthly_preview = cfg_gl["gpu_count"] * BILLING_CONSTANTS["hours_per_month"] * gl_committed_util * gl_gpu_hr_rate
                gl_tcv_preview = gl_monthly_preview * subscription_years * 12
                st.metric("Est. monthly payment", f"${gl_monthly_preview:,.0f}")
                st.caption(f"{subscription_years}-yr TCV: **${gl_tcv_preview:,.0f}**")
            else:
                st.caption("Enter GPU/hr rate above to preview monthly payment.")
        st.divider()
    else:
        st.info("Enter your Private AI Platform estimated costs. All calculations use the figures you provide.")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Private AI Platform Estimated Costs")
        quoted_total = st.number_input(
            f"Total Platform estimated cost ({subscription_years}-year term) — Single SKU (USD)",
            0, 10000000, 0, 50000, format="%d",
            help="Your complete Private AI Platform estimated cost for this configuration, including hardware, software, and support",
            disabled=(pricing_mode == "Consumption (OpEx)"),
        )
        if quoted_total > 0 and pricing_mode == "CapEx":
            monthly_equiv = quoted_total / (subscription_years * 12)
            st.success(f"**Monthly equivalent**: ${monthly_equiv:,.0f}/mo")
        elif pricing_mode == "Consumption (OpEx)":
            st.caption("Not used in Consumption mode — TCV is derived from the GPU/hr rate above.")

        # ── Alt-term comparison quote (CapEx only) ──
        _alt_years = 5 if subscription_years == 3 else 3
        comparison_quote = 0
        if pricing_mode == "CapEx":
            st.divider()
            comparison_quote = st.number_input(
                f"{_alt_years}-year estimated cost for term comparison (optional)",
                0, 10000000, 0, 50000, format="%d",
                help=(
                    f"Enter your {_alt_years}-year all-in estimated cost to display a "
                    f"{subscription_years}yr vs {_alt_years}yr side-by-side breakdown in Results. "
                    "Leave at 0 to run single-term only."
                ),
            )
            if comparison_quote > 0:
                st.info(
                    f"**{_alt_years}-yr monthly equivalent**: "
                    f"${comparison_quote / (_alt_years * 12):,.0f}/mo — run analysis to compare terms."
                )

    with col2:
        st.subheader("Cloud AI Spend")
        monthly_spend = sum(s["monthly_usd"] for s in st.session_state.cloud_services)
        if monthly_spend > 0:
            by_category = {}
            for s in st.session_state.cloud_services:
                cat = s.get("category", "Other")
                by_category[cat] = by_category.get(cat, 0) + s["monthly_usd"]
            st.success(
                f"✅ **${monthly_spend:,.0f}/mo** across {len(st.session_state.cloud_services)} line(s)  \n"
                f"{subscription_years}-year run rate: **${monthly_spend * subscription_years * 12:,.0f}**"
            )
            for cat, amt in sorted(by_category.items(), key=lambda x: -x[1]):
                st.caption(f"{cat}: **${amt:,.0f}/mo**")
        else:
            st.info("No services added — cloud TCO will use the GPU/hr rate for the cloud model selected below.")

    # ── Expansion Rack(s) — CapEx only, if config supports it ──
    _compatible_rack = next(
        (rack for rack in EXPANSION_RACKS.values() if selected_config in rack["compatible_base"]),
        None,
    )
    expansion_rack_cost = 0.0
    expansion_gpu_count = 0
    expansion_gpu_hours = 0.0

    if _compatible_rack and pricing_mode == "CapEx":
        st.divider()
        max_racks = _compatible_rack["max_racks_by_config"].get(selected_config, 1)
        gpus_per_rack = _compatible_rack["gpus_per_rack"]
        rack_name = _compatible_rack["display_name"]
        nodes_per_rack = _compatible_rack["nodes_per_rack"]
        gpu_type = _compatible_rack["gpu_type"]
        gpus_per_node = gpus_per_rack // nodes_per_rack
        term_months = subscription_years * 12

        st.subheader("Expansion Rack(s)")
        st.caption(
            f"**{rack_name}** — {nodes_per_rack}× AI-optimized server nodes × {gpus_per_node}× {gpu_type} per node. "
            f"Includes 42U rack, PDUs, Platform + NVAIE licensing & support. "
            f"Enter each rack's estimated cost separately for its remaining term length."
        )

        # Month options scoped to subscription term
        _month_labels = {
            0: "Start of term (Month 0)",
            6: "Month 6",
            12: f"Month 12{' (Year 2)' if subscription_years >= 2 else ''}",
            18: "Month 18",
            24: f"Month 24{' (Year 3)' if subscription_years >= 3 else ''}",
            30: "Month 30",
            36: f"Month 36{' (Year 4)' if subscription_years >= 4 else ''}",
            42: "Month 42",
            48: f"Month 48{' (Year 5)' if subscription_years >= 5 else ''}",
            54: "Month 54",
        }
        _month_options = [m for m in sorted(_month_labels) if m < term_months]

        # Header row
        rh0, rh1, rh2, rh3, rh4 = st.columns([0.5, 1.5, 1.8, 1.8, 1.4])
        rh0.markdown("**Add**")
        rh1.markdown("**Rack**")
        rh2.markdown("**Add at**")
        rh3.markdown("**Estimated Cost (USD)**")
        rh4.markdown("**GPUs added**")

        rack_rows = []
        for i in range(max_racks):
            rc0, rc1, rc2, rc3, rc4 = st.columns([0.5, 1.5, 1.8, 1.8, 1.4])
            with rc0:
                enabled = st.checkbox(
                    "", value=(i == 0 and max_racks == 1),
                    key=f"rack_en_{i}",
                    label_visibility="collapsed",
                )
            with rc1:
                st.markdown(f"Rack {i + 1}")
            with rc2:
                start_month = st.selectbox(
                    "",
                    options=_month_options,
                    format_func=lambda m: _month_labels.get(m, f"Month {m}"),
                    key=f"rack_month_{i}",
                    label_visibility="collapsed",
                    disabled=not enabled,
                )
            with rc3:
                rack_cost = st.number_input(
                    "",
                    min_value=0, max_value=5_000_000, value=0, step=25_000, format="%d",
                    key=f"rack_cost_{i}",
                    label_visibility="collapsed",
                    disabled=not enabled,
                )
            with rc4:
                if enabled:
                    months_active = term_months - start_month
                    st.markdown(
                        f"+{gpus_per_rack} GPUs  \n"
                        f"<span style='font-size:0.8em;color:#666;'>{months_active} months active</span>",
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown("—")

            rack_rows.append({"enabled": enabled, "start_month": start_month, "cost": rack_cost})

        # Aggregate totals
        active_racks = [r for r in rack_rows if r["enabled"]]
        expansion_rack_cost = sum(r["cost"] for r in active_racks)
        expansion_gpu_count = len(active_racks) * gpus_per_rack
        # GPU-hours: each rack's GPUs × hours active in the term
        expansion_gpu_hours = sum(
            (term_months - r["start_month"]) * gpus_per_rack * BILLING_CONSTANTS["hours_per_month"]
            for r in active_racks
        )

        if active_racks:
            base_gpu_count = cfg["gpu_count"]
            total_gpus = base_gpu_count + expansion_gpu_count
            st.markdown(
                f"**{len(active_racks)} rack(s) planned · +{expansion_gpu_count} GPUs · "
                f"${expansion_rack_cost:,.0f} total · {total_gpus} GPUs at full build-out**"
            )
            # Timeline summary
            timeline_parts = [f"Base: {base_gpu_count} GPUs (Month 0)"]
            cumulative = base_gpu_count
            for r in sorted(active_racks, key=lambda x: x["start_month"]):
                cumulative += gpus_per_rack
                label = _month_labels.get(r["start_month"], f"Month {r['start_month']}")
                timeline_parts.append(f"{label}: {cumulative} GPUs")
            st.caption("Capacity timeline: " + " → ".join(timeline_parts))

    st.divider()

    # ── Cloud AI Spend Builder ──
    _SPEND_CATEGORIES = [
        "LLM Inference API",
        "GPU Instances",
        "Inference Endpoints",
        "Notebook / Studio",
        "Serverless Compute",
        "Storage",
        "Data Transfer / Egress",
        "Managed ML Platform",
        "Other",
    ]

    st.subheader("Cloud AI Spend Builder")
    st.caption(
        "Capture every AI and compute cost bucket — inference APIs, GPU instances, SageMaker/Vertex notebooks, "
        "serverless, storage, egress. Pull actuals from your cloud bills for the most defensible comparison."
    )

    with st.form("add_cloud_service", clear_on_submit=True):
        fr1, fr2, fr3 = st.columns([1.8, 2.5, 1.0])
        with fr1:
            new_category = st.selectbox("Category", _SPEND_CATEGORIES)
        with fr2:
            new_service = st.text_input(
                "Service / Instance Name",
                placeholder="e.g. SageMaker ml.p4d.24xlarge, GPT-4o, S3 model storage",
            )
        with fr3:
            new_provider = st.selectbox("Provider", ["AWS", "Azure", "GCP", "Other"])

        fb1, fb2, fb3 = st.columns([1.8, 1.0, 0.8])
        with fb1:
            new_pricing_model = st.selectbox("Billing Model", [
                "Per token", "Per GPU/hr", "Per instance/hr", "Per request",
                "Per GB stored", "Per GB transferred", "Flat subscription", "Other",
            ])
        with fb2:
            new_monthly = st.number_input("Monthly Spend ($)", min_value=0, max_value=5_000_000, value=0, step=500)
        with fb3:
            st.markdown("<br>", unsafe_allow_html=True)
            add_clicked = st.form_submit_button("＋ Add", use_container_width=True)

        if add_clicked:
            if not new_service:
                st.warning("Enter a service or instance name.")
            elif new_monthly <= 0:
                st.warning("Enter a monthly spend greater than $0.")
            else:
                st.session_state.cloud_services.append({
                    "category": new_category,
                    "service": new_service,
                    "provider": new_provider,
                    "pricing_model": new_pricing_model,
                    "monthly_usd": new_monthly,
                })
                st.rerun()

    if "editing_svc_idx" not in st.session_state:
        st.session_state.editing_svc_idx = None

    if st.session_state.cloud_services:
        hc1, hc2, hc3, hc4, hc5, hc6, hc7 = st.columns([1.5, 2.1, 1.0, 1.4, 1.0, 0.55, 0.55])
        for label, col in zip(["Category", "Service / Instance", "Provider", "Billing", "$/mo", "", ""],
                               [hc1, hc2, hc3, hc4, hc5, hc6, hc7]):
            col.markdown(f"**{label}**")

        _billing_opts = ["Per token", "Per GPU/hr", "Per instance/hr", "Per request",
                          "Per GB stored", "Per GB transferred", "Flat subscription", "Other"]
        _provider_opts = ["AWS", "Azure", "GCP", "Other"]

        for i, svc in enumerate(st.session_state.cloud_services):
            rc1, rc2, rc3, rc4, rc5, rc6, rc7 = st.columns([1.5, 2.1, 1.0, 1.4, 1.0, 0.55, 0.55])
            if st.session_state.editing_svc_idx == i:
                # ── Inline edit — same columns, widgets replace text ──
                with rc1:
                    e_cat = st.selectbox("Cat", _SPEND_CATEGORIES,
                                         index=_SPEND_CATEGORIES.index(svc.get("category", _SPEND_CATEGORIES[0]))
                                               if svc.get("category") in _SPEND_CATEGORIES else 0,
                                         key=f"e_cat_{i}", label_visibility="collapsed")
                with rc2:
                    e_svc = st.text_input("Svc", value=svc["service"], key=f"e_svc_{i}",
                                          label_visibility="collapsed")
                with rc3:
                    e_prov = st.selectbox("Prov", _provider_opts,
                                          index=_provider_opts.index(svc.get("provider", "AWS"))
                                                if svc.get("provider") in _provider_opts else 3,
                                          key=f"e_prov_{i}", label_visibility="collapsed")
                with rc4:
                    e_billing = st.selectbox("Bill", _billing_opts,
                                              index=_billing_opts.index(svc.get("pricing_model", "Other"))
                                                    if svc.get("pricing_model") in _billing_opts else 7,
                                              key=f"e_bill_{i}", label_visibility="collapsed")
                with rc5:
                    e_monthly = st.number_input("$/mo", min_value=0, max_value=5_000_000,
                                                value=int(svc["monthly_usd"]), step=500,
                                                key=f"e_mo_{i}", label_visibility="collapsed")
                with rc6:
                    if st.button("💾", key=f"save_svc_{i}", help="Save", use_container_width=True):
                        if e_svc and e_monthly > 0:
                            st.session_state.cloud_services[i] = {
                                "category": e_cat,
                                "service": e_svc,
                                "provider": e_prov,
                                "pricing_model": e_billing,
                                "monthly_usd": e_monthly,
                            }
                            st.session_state.editing_svc_idx = None
                            st.rerun()
                with rc7:
                    if st.button("✕", key=f"cancel_svc_{i}", help="Cancel edit", use_container_width=True):
                        st.session_state.editing_svc_idx = None
                        st.rerun()
            else:
                # ── Read-only row ──
                rc1.write(svc.get("category", "Other"))
                rc2.write(svc["service"])
                rc3.write(svc["provider"])
                rc4.write(svc["pricing_model"])
                rc5.write(f"${svc['monthly_usd']:,.0f}")
                if rc6.button("✏", key=f"edit_svc_{i}", help="Edit this line"):
                    st.session_state.editing_svc_idx = i
                    st.rerun()
                if rc7.button("✕", key=f"del_svc_{i}", help="Remove this line"):
                    st.session_state.cloud_services.pop(i)
                    if st.session_state.editing_svc_idx == i:
                        st.session_state.editing_svc_idx = None
                    st.rerun()

        total_monthly = sum(s["monthly_usd"] for s in st.session_state.cloud_services)
        st.markdown(f"**Total: ${total_monthly:,.0f}/mo · ${total_monthly * subscription_years * 12:,.0f} over {subscription_years} years**")

        if st.button("Clear all", key="clear_all_services"):
            st.session_state.cloud_services = []
            st.session_state.editing_svc_idx = None
            st.rerun()
    else:
        st.caption("No spend lines added yet.")

    st.divider()
    st.subheader("Data Transfer & Egress")
    st.caption(
        "Cloud providers charge per-GB for data leaving their network. "
        "Platform workloads run on your private network — egress cost is zero. "
        "Estimate your daily outbound data to add this to the cloud baseline."
    )
    eg_col1, eg_col2, eg_col3 = st.columns(3)
    with eg_col1:
        egress_gb_per_day = st.number_input(
            "Daily cloud data transfer (GB/day)",
            0.0, 100000.0, 0.0, 10.0,
            help=(
                "Outbound data from cloud to users or downstream systems per day. "
                "Includes API response payloads, RAG retrieval results, pipeline outputs. "
                "Common rates: AWS $0.09/GB, Azure $0.087/GB, GCP $0.08/GB."
            ),
        )
    with eg_col2:
        egress_cost_per_gb = st.number_input(
            "Egress cost per GB ($)",
            0.0, 1.0, 0.09, 0.01, format="%.3f",
            help="Per-GB outbound data transfer charge from your cloud provider."
        )
    with eg_col3:
        if egress_gb_per_day > 0:
            egress_3yr_est = egress_gb_per_day * 365 * 3 * egress_cost_per_gb
            st.metric("Estimated 3-yr egress cost", f"${egress_3yr_est:,.0f}")
        else:
            st.caption("Enter daily GB above to see 3-year egress cost estimate.")

    st.divider()
    st.subheader("AI Economics")
    st.caption(
        "Model cost per token comparison and projected demand growth. "
        "Does not affect TCO — used to show token-level economics and break-even analysis."
    )

    with st.expander("Token ratio assumptions — click to review or override"):
        st.caption(
            "Output tokens cost 4–8× more than input tokens on cloud APIs. "
            "These ratios determine blended cost per workload type. "
            "Getting them wrong understates or overstates Platform savings."
        )
        _tr1, _tr2, _tr3, _tr4 = st.columns(4)
        _chatbot_out_pct = _tr1.slider(
            "Chatbot output %", 40, 95, 75, step=5,
            help="Chatbots generate lengthy prose from short queries. 1 input : 3–5 output tokens → ~75%.",
        ) / 100
        _codegen_out_pct = _tr2.slider(
            "Code generation output %", 40, 90, 65, step=5,
            help="Large completions dominate; input is the prompt + context window.",
        ) / 100
        _agentic_out_pct = _tr3.slider(
            "Agentic output %", 30, 80, 50, step=5,
            help="Multi-step agents: output of step N becomes input of step N+1. Converges to ~1:1 over the workflow.",
        ) / 100
        _custchat_out_pct = _tr4.slider(
            "Customer chat output %", 40, 85, 60, step=5,
            help="External-facing chatbots generate structured answers. Slightly less output-heavy than internal chatbot.",
        ) / 100
        st.caption(
            f"Effective blended ratio will depend on your workload mix above. "
            f"Agentic at **{_agentic_out_pct*100:.0f}%** output reflects equal input/output chains across multi-turn reasoning. "
            f"Chatbot at **{_chatbot_out_pct*100:.0f}%** reflects consumer-style answer generation."
        )

    # ── Model Selection ──
    ms1, ms2, ms3, ms4 = st.columns([2, 2, 1.5, 1.5])
    with ms1:
        _all_model_names = list(CLOUD_MODEL_PRICES.keys())
        cloud_model_names = st.multiselect(
            "Cloud API models (public) — select to compare",
            options=_all_model_names,
            default=[],
            help="Select one or more public API models to compare per-token costs against Platform.",
        )
        if not cloud_model_names:
            st.info("Select at least one cloud model to see cost comparisons.")
            cloud_model_names = ["GPT-5.5"]
        primary_model_name = cloud_model_names[0]
        cmp = CLOUD_MODEL_PRICES[primary_model_name]
        for _mn in cloud_model_names:
            _mp = CLOUD_MODEL_PRICES[_mn]
            st.caption(f"**{_mn}**: ${_mp['input']:.2f} in / ${_mp['output']:.2f} out per 1M tokens")
    with ms2:
        oss_model_names = st.multiselect(
            "Private models on Platform (OSS) — select to compare",
            options=OSS_MODELS,
            default=[],
            help="Open-source models running privately on Platform. All are included in the subscription — $0 marginal token cost regardless of which you select.",
        )
        if not oss_model_names:
            st.info("Select at least one Platform model to see cost comparisons.")
            oss_model_names = ["Qwen 3.7"]
        st.caption(f"Included in Platform subscription · $0 marginal token cost · {len(oss_model_names)} model{'s' if len(oss_model_names) != 1 else ''} selected")
    with ms3:
        precision_name = st.selectbox(
            "Inference precision (Platform)",
            options=list(PRECISION_SPECS.keys()),
            index=1,  # FP8 default
            help="Quantization level for Platform inference. FP8 is recommended — native tensor cores on RTX Pro 6000 Blackwell and H200 NVL give ~2× throughput vs FP16 at near-identical quality.",
        )
        _prec = PRECISION_SPECS[precision_name]
        st.caption(
            f"Throughput: **{_prec['throughput_multiplier']}× FP16** · "
            f"VRAM: **{_prec['vram_multiplier']}× FP16**  \n"
            f"{_prec['note']}"
        )
    with ms4:
        gpu_utilization_assumption = st.slider(
            "Avg GPU utilization %", 40, 95, 70,
            help="Average GPU utilization over the term. Higher = lower amortized cost/token.",
        ) / 100

    _cu_col, _ctx_col = st.columns(2)
    with _cu_col:
        concurrent_users_input = st.number_input(
            "Concurrent users (peak)",
            min_value=1, max_value=10_000, value=50, step=10,
            help=(
                "Peak simultaneous users sending requests. "
                "Used to compute tokens/user/second — the per-user throughput each person experiences. "
                "Platform serves these from dedicated GPUs; cloud APIs add network RTT and shared-tenant queuing."
            ),
        )
    with _ctx_col:
        avg_context_tokens_input = st.number_input(
            "Avg context tokens / request (cloud)",
            min_value=1_000, max_value=200_000, value=8_000, step=1_000,
            help=(
                "How many input tokens your cloud API calls actually use on average. "
                "Cloud users truncate context to control cost — every input token has a price. "
                "Platform has zero marginal context cost, so it always uses the full model window. "
                "Typical ranges: 4K (simple chat), 16K (RAG with 2–3 chunks), 64K+ (full-doc analysis)."
            ),
        )

    st.divider()

    # ── Internal Workforce ──
    st.markdown("**Internal Workforce**")
    iw1, iw2, iw3, iw4 = st.columns(4)
    with iw1:
        chatbot_users = st.number_input(
            "Knowledge worker users", min_value=0, max_value=500_000, value=200, step=50,
            help="Employees using internal AI chatbot, search, or knowledge assistant.",
        )
    with iw2:
        chatbot_tokens_per_user_day = st.slider(
            "Tokens / user / day", 1_000, 100_000, 15_000, step=1_000,
            format="%d",
            help="Includes system prompt, retrieved context, conversation history, and model response per session.",
        )
    with iw3:
        dev_seats = st.number_input(
            "Developer codegen seats", min_value=0, max_value=50_000, value=30, step=5,
            help="Developers using AI coding assistance (completions, chat, code review).",
        )
    with iw4:
        codegen_tokens_per_dev_day = st.slider(
            "Tokens / dev / day", 10_000, 500_000, 150_000, step=10_000,
            format="%d",
            help="Codegen workloads are token-heavy: large code context + completions. Cursor/heavy users average 100K–300K/day.",
        )

    # ── External / Customer-Facing ──
    st.markdown("**Customer-Facing (External)**")
    ef1, ef2, ef3 = st.columns(3)
    with ef1:
        ext_dau = st.number_input(
            "Daily active users", min_value=0, max_value=10_000_000, value=0, step=100,
            help="External customers or end-users interacting with your AI-powered product.",
        )
    with ef2:
        ext_tokens_per_session = st.slider(
            "Tokens / session", 500, 20_000, 3_000, step=500,
            format="%d",
            help="Average tokens per customer interaction including system prompt, context, and response.",
        )
    with ef3:
        ext_sessions_per_day = st.slider(
            "Sessions / user / day", 1, 20, 2,
            help="Average number of interactions per external user per day.",
        )

    st.divider()

    # ── Agentic & Growth ──
    st.markdown("**Agentic Workloads & Growth**")
    ag1, ag2, ag3, ag4, ag5 = st.columns(5)
    with ag1:
        agentic_multiplier = st.slider(
            "Agentic token multiplier vs chatbot", 1, 20, 8,
            help="Agentic workflows (multi-step reasoning, tool calls, re-planning) use far more tokens per task than a single chatbot turn. Typical range: 5–15×.",
        )
    with ag2:
        agentic_pct = st.slider(
            "% of workload that is agentic", 0, 60, 10,
            help="What fraction of internal AI usage will be multi-step agentic tasks vs simple single-turn chat?",
        ) / 100
    with ag3:
        annual_growth_rate = st.slider(
            "Annual token demand growth %", 0, 150, 40,
            help="Token consumption typically grows 30–80%/year as adoption expands and agentic use cases mature.",
        ) / 100
    with ag4:
        cloud_price_growth_pct = st.slider(
            "Cloud price escalation % / yr", -10, 30, 0, step=2,
            help="Annual change in cloud API / GPU-hour pricing. "
                 "0% = flat (most conservative). Positive = cloud gets more expensive "
                 "(e.g. demand surge, capacity constraints). Negative = cloud deflation "
                 "(competition drives prices down). Platform subscription is locked — only cloud costs change.",
        ) / 100
    with ag5:
        codegen_tool = st.selectbox(
            "Current managed codegen tool",
            options=list(CODEGEN_TOOLS.keys()),
            index=0,
            help="Per-seat cost of managed coding assistant the team currently pays. Platform eliminates this by self-hosting.",
        )

    # ── Derived workload totals + forecast (engine.token_demand) ──
    _workload = WorkloadProfile(
        chatbot_users=chatbot_users,
        chatbot_tokens_per_user_day=chatbot_tokens_per_user_day,
        dev_seats=dev_seats,
        codegen_tokens_per_dev_day=codegen_tokens_per_dev_day,
        ext_dau=ext_dau,
        ext_tokens_per_session=ext_tokens_per_session,
        ext_sessions_per_day=ext_sessions_per_day,
        agentic_multiplier=agentic_multiplier,
        agentic_pct=agentic_pct,
        chatbot_out_pct=_chatbot_out_pct,
        codegen_out_pct=_codegen_out_pct,
        custchat_out_pct=_custchat_out_pct,
        agentic_out_pct=_agentic_out_pct,
    )
    _td = calculate_token_demand(
        workload=_workload,
        cloud_model_names=cloud_model_names,
        primary_model_name=primary_model_name,
        subscription_years=subscription_years,
        annual_growth_rate=annual_growth_rate,
        cloud_price_growth_pct=cloud_price_growth_pct,
        codegen_tool=codegen_tool,
    )
    _chatbot_daily = _td.chatbot_daily
    _codegen_daily = _td.codegen_daily
    _ext_daily     = _td.ext_daily
    _agentic_daily = _td.agentic_daily
    _base_daily    = _td.base_daily
    output_token_pct = _td.output_token_pct

    # ── Cloud comparison rate — derived from the selected model + actual workload mix ──
    hp = _hyperscaler_pricing_cached(primary_model_name, output_token_pct)
    st.caption(
        f"📋 Cloud comparison: **{hp.provider}** · {hp.fetch_timestamp}  \n"
        f"GPU/hr equivalent: **${hp.gpu_hr_equivalent:.4f}**"
    )

    # Year-over-year token volumes + per-model cloud cost (from engine.token_demand)
    _all_yr_tokens = _td.yearly_tokens
    _yr1_tokens, _yr2_tokens, _yr3_tokens, _yr4_tokens, _yr5_tokens = _all_yr_tokens
    _total_tokens = _td.total_tokens
    _models_cost = _td.models_cost

    # Primary model values (used for tok engine and backward compat display)
    _yr1_cloud   = _td.yr1_cloud
    _yr2_cloud   = _td.yr2_cloud
    _yr3_cloud   = _td.yr3_cloud
    _total_cloud = _td.total_cloud
    _final_yr_cloud = _td.final_yr_cloud

    # Codegen seat savings
    _seat_cost_per_mo = _td.seat_cost_per_mo
    _codegen_seat_savings = _td.codegen_seat_savings

    # Store for run-time use and results display
    st.session_state["tok_demand"] = {
        "cloud_model": primary_model_name,
        "cloud_models": cloud_model_names,
        "models_cost": _models_cost,
        "oss_models": oss_model_names,
        "yr1_tokens": _yr1_tokens,
        "yr2_tokens": _yr2_tokens,
        "yr3_tokens": _yr3_tokens,
        "yr4_tokens": _yr4_tokens,
        "yr5_tokens": _yr5_tokens,
        "yr1_cloud": _yr1_cloud,
        "yr2_cloud": _yr2_cloud,
        "yr3_cloud": _yr3_cloud,
        "total_cloud": _total_cloud,
        "codegen_tool": codegen_tool,
        "codegen_seat_savings": _codegen_seat_savings,
        "dev_seats": dev_seats,
        "seat_cost_per_mo": _seat_cost_per_mo,
        "subscription_years": subscription_years,
        "annual_growth_rate": annual_growth_rate,
        "cloud_price_growth_pct": cloud_price_growth_pct,
        "agentic_multiplier": agentic_multiplier,
        "agentic_pct": agentic_pct,
        "precision": precision_name,
        "throughput_multiplier": _prec["throughput_multiplier"],
        "concurrent_users": concurrent_users_input,
        "avg_context_tokens": avg_context_tokens_input,
        "primary_oss_quality_tier": OSS_MODEL_META.get(oss_model_names[0], {}).get("quality_tier", 4.0) if oss_model_names else 4.0,
        "primary_oss_context_window_k": OSS_MODEL_META.get(oss_model_names[0], {}).get("context_window_k", 128) if oss_model_names else 128,
    }

    if _base_daily > 0:
        _price_note = (
            f" · cloud prices escalating **{cloud_price_growth_pct*100:+.0f}%/yr**"
            if cloud_price_growth_pct != 0.0 else ""
        )
        st.caption(
            f"Year 1 token demand: **{_yr1_tokens/1e9:.2f}B tokens** · "
            f"demand growing at **{annual_growth_rate*100:.0f}%/yr**{_price_note} · "
            f"Cloud cost Y1: **${_yr1_cloud:,.0f}** → Y{subscription_years}: **${_final_yr_cloud:,.0f}**"
        )

    st.divider()

    # ── Colocation ──
    st.subheader("Colocation")
    st.caption(
        "If Platform hardware is hosted in a third-party data center, enter your facility costs here. "
        "Colocation fees are added to both Platform and DIY totals, so they reduce savings vs. cloud "
        "but cancel out in the Platform vs. DIY comparison. Leave at 0 for on-premises deployments."
    )
    colo_col1, colo_col2, colo_col3 = st.columns(3)
    with colo_col1:
        colo_rack_fee = st.number_input(
            "Monthly fee per rack ($/rack/mo)",
            min_value=0, max_value=20000, value=0, step=100,
            help="All-in rack fee including power, cooling, and space. Typical colo range: $800–$2,500/rack/mo."
        )
    with colo_col2:
        _suggested_racks = max(1, cfg.get("worker_nodes", 1) + cfg.get("control_nodes", 1) - 1)
        colo_rack_count = st.number_input(
            "Number of racks",
            min_value=0, max_value=50, value=0, step=1,
            help=f"Suggested for {selected_config}: ~{_suggested_racks} rack(s). Enter 0 to disable colocation costs."
        )
    with colo_col3:
        colo_cross_connect = st.number_input(
            "Cross-connect fee ($/mo)",
            min_value=0, max_value=50000, value=0, step=100,
            help="Monthly private circuit or cross-connect fee for network connectivity to the facility."
        )
    if colo_rack_count > 0 and colo_rack_fee > 0:
        colo_term_months = subscription_years * 12
        colo_preview = (colo_rack_fee * colo_rack_count + colo_cross_connect) * colo_term_months
        st.info(
            f"Estimated {subscription_years}-year colocation cost: **${colo_preview:,.0f}** "
            f"({colo_rack_count} rack(s) × ${colo_rack_fee:,}/mo + ${colo_cross_connect:,}/mo cross-connect × {colo_term_months} mo). "
            f"Added to both Platform and DIY totals."
        )

    st.divider()

    # ── Power & Facility ──
    st.subheader("Power & Facility")
    st.caption(
        "Power cost feeds directly into the 3-year TCO. "
        "Leave blank to use the illustrative default ($0.12/kWh, PUE 1.4)."
    )
    pw_col1, pw_col2, pw_col3 = st.columns(3)
    with pw_col1:
        custom_kwh = st.number_input(
            "Electricity rate ($/kWh)",
            min_value=0.0, max_value=1.0, value=0.0, step=0.01, format="%.3f",
            help="Leave at 0.00 to use the illustrative default of $0.12/kWh"
        )
        electricity_kwh_usd = custom_kwh if custom_kwh > 0 else None
        if electricity_kwh_usd is None:
            st.caption("Using default: $0.12/kWh")
    with pw_col2:
        custom_pue = st.number_input(
            "PUE (Power Usage Effectiveness)",
            min_value=0.0, max_value=3.0, value=0.0, step=0.05, format="%.2f",
            help="Leave at 0.00 to use the illustrative default of 1.4."
        )
        pue_val = custom_pue if custom_pue > 0 else None
        if pue_val is None:
            st.caption("Using default: PUE 1.4")
    with pw_col3:
        eff_kwh = electricity_kwh_usd or 0.12
        eff_pue = pue_val or 1.4
        st.metric("Effective annual power cost factor", f"${eff_kwh:.3f}/kWh × PUE {eff_pue:.2f}")

    st.divider()

    # ── Staffing Model ──
    st.subheader("GPU Infrastructure Staffing")
    st.caption(
        "Leave the loaded cost at $0 to keep staffing as a headcount-only input — existing GPU ops staff "
        "then simply reduce the management overhead applied to cloud savings. "
        "Enter a loaded cost to charge ops labor directly into the Platform total instead."
    )
    staff_col1, staff_col2, staff_col3 = st.columns([1, 1, 2])
    with staff_col1:
        gpu_ops_ftes = st.number_input(
            "Dedicated GPU ops FTEs on staff",
            min_value=0, max_value=50, value=0, step=1,
            help="Headcount currently dedicated to managing GPU/ML infrastructure (not general IT)"
        )
    with staff_col2:
        fte_annual_loaded_cost = st.number_input(
            "Fully-loaded cost / FTE / yr ($)",
            min_value=0, max_value=1_000_000, value=0, step=5_000,
            help=(
                "Salary plus benefits, taxes, and overhead for one GPU ops FTE. "
                "When set, ops labor is added to the Platform total as a real cost line and the "
                "15–25% management add-back is switched off, so the same headcount is not "
                "charged twice. Leave at $0 to keep the percentage-buffer approach."
            ),
        )
    with staff_col3:
        _fte_3yr_preview = gpu_ops_ftes * fte_annual_loaded_cost * subscription_years
        if _fte_3yr_preview > 0:
            st.success(
                f"{gpu_ops_ftes} FTE(s) × ${fte_annual_loaded_cost:,.0f}/yr × {subscription_years} yr = "
                f"**${_fte_3yr_preview:,.0f}** added to the Platform total. "
                "Management overhead add-back disabled (labor now counted explicitly)."
            )
        elif gpu_ops_ftes == 0:
            st.info("No dedicated GPU ops staff — applying 25% management overhead (illustrative midpoint).")
        elif gpu_ops_ftes <= 2:
            st.success(f"{gpu_ops_ftes} FTE(s) on staff — management overhead reduced to **20%**.")
        else:
            st.success(f"{gpu_ops_ftes} FTEs on staff — management overhead reduced to **15%** (team absorbed).")


# ─── TAB 2: Config Validator ───
with tabs[1]:
    st.header("Configuration Validator")
    st.caption(
        "Confirms which models load into this configuration's VRAM and what workloads are supported. "
        "Concurrent user throughput sizing is handled by your solutions engineer using the vendor's sizing tool."
    )

    gpu_spec = GPU_SPECS[cfg["gpu_type"]]
    single_gpu_vram = gpu_spec["vram_gb"]
    total_vram = cfg["total_vram_gb"]

    # ── Hardware specs card ──
    st.subheader("Hardware Summary")
    hw1, hw2, hw3, hw4 = st.columns(4)
    hw1.metric("GPUs", f"{cfg['gpu_count']}× {cfg['gpu_type']}")
    hw2.metric("Total VRAM", f"{total_vram} GB")
    hw3.metric("Storage", f"{cfg['storage_tb']} TB")
    hw4.metric("Air-gapped", "Yes" if cfg["air_gapped"] else "No")

    net_col, install_col, adv_col = st.columns(3)
    net_col.metric("Networking", cfg["networking"])
    install_col.metric("Installation", "Included" if cfg["includes_install"] else "Customer-furnished")
    adv_col.metric("Advisory Days", cfg["includes_advisory_days"])

    if cfg.get("expansion_supported"):
        _rack = next(
            (r for r in EXPANSION_RACKS.values() if selected_config in r["compatible_base"]),
            None,
        )
        if _rack:
            max_r = _rack["max_racks_by_config"].get(selected_config, 1)
            st.info(
                f"**{_rack['display_name']}** available — up to **{max_r} rack(s)**, "
                f"{_rack['gpus_per_rack']} {_rack['gpu_type']} GPUs per rack "
                f"({_rack['nodes_per_rack']}× AI-optimized server nodes, 42U rack, PDUs, Platform + NVAIE licensing).  \n"
                f"Max total GPUs: **{cfg['max_expanded_gpus']}** (base {cfg['gpu_count']} + {cfg['max_expanded_gpus'] - cfg['gpu_count']} expansion)."
            )
        else:
            st.info(
                f"Expansion supported — up to **{cfg['max_expanded_gpus']} GPUs** total. "
                f"Current base: {cfg['gpu_count']} GPUs."
            )

    # ── Workload tiers ──
    st.divider()
    st.subheader("Supported Workload Tiers")
    tier_cols = st.columns(len(cfg["workload_tiers"]))
    for col, tier in zip(tier_cols, cfg["workload_tiers"]):
        col.success(f"✅ {tier}")

    # ── Model fit table ──
    st.divider()
    st.subheader("Model Fit — VRAM Check")
    st.caption(
        f"Each row shows how many simultaneous model instances fit in **{total_vram} GB** total VRAM. "
        "Model weights are loaded once and shared across all inference requests (continuous batching). "
        "Tensor parallel is required when a single model exceeds one GPU's VRAM."
    )

    rows = []
    for size, mf in model_fit_table(total_vram, single_gpu_vram, MODEL_VRAM_GB).items():
        rows.append({
            "Model Size": size,
            "FP16 VRAM (GB)": mf.fp16_vram,
            "FP8 VRAM (GB)": mf.fp8_vram,
            "INT8 VRAM (GB)": mf.int8_vram,
            "INT4 VRAM (GB)": mf.int4_vram,
            "FP16 instances": mf.fp16_instances if mf.fp16_instances is not None else "—",
            "FP8 instances":  mf.fp8_instances if mf.fp8_instances is not None else "—",
            "INT4 instances": mf.int4_instances,
            "Tensor Parallel": "Required" if mf.tensor_parallel_required else "Not needed",
        })

    fit_df = pd.DataFrame(rows)
    st.dataframe(fit_df, use_container_width=True, hide_index=True)

    # ── Fine-tuning capacity ──
    st.divider()
    st.subheader("Fine-tuning Capacity")
    st.caption(
        "Full fine-tuning requires approximately 3× model weights in VRAM "
        "(model + gradients + optimizer state). "
        "LoRA / QLoRA dramatically reduces this — a solutions engineer can advise on exact requirements."
    )

    ft_rows = []
    for size, ff in finetune_table(total_vram, MODEL_VRAM_GB).items():
        ft_rows.append({
            "Model Size": size,
            "Full Fine-tune VRAM (GB)": ff.full_finetune_vram,
            "Can Fine-tune": "✅ Yes" if ff.can_finetune else "❌ Insufficient VRAM",
            "Inference + Fine-tune Simultaneously": "✅ Yes" if ff.can_infer_while_finetuning else "⚠️ Not simultaneously",
        })

    ft_df = pd.DataFrame(ft_rows)
    st.dataframe(ft_df, use_container_width=True, hide_index=True)

    # ── Quick narrative ──
    st.divider()
    st.subheader("What This Config Runs Well")

    # Determine what the config can comfortably handle
    _fit = model_fit_table(total_vram, single_gpu_vram, MODEL_VRAM_GB)
    _ft = finetune_table(total_vram, MODEL_VRAM_GB)
    _tps = peak_throughput(gpu_spec["tokens_per_sec_inference"], cfg["gpu_count"], PRECISION_SPECS)

    can_run_70b_fp16 = _fit["70B"].fp16_instances is not None
    can_run_30b_fp16 = _fit["30B"].fp16_instances is not None
    can_finetune_70b = _ft["70B"].can_finetune
    can_finetune_30b = _ft["30B"].can_finetune
    instances_70b_int4 = _fit["70B"].int4_instances
    instances_30b_fp16 = _fit["30B"].fp16_instances

    bullets = []
    if can_run_70b_fp16:
        bullets.append(f"Runs **{_fit['70B'].fp16_instances}× 70B model(s) simultaneously** at full fp16 precision")
    elif can_run_30b_fp16:
        bullets.append(f"Runs **{instances_30b_fp16}× 30B model(s)** at fp16 — 70B requires 4-bit quantization ({instances_70b_int4}× instances)")
    else:
        bullets.append(f"Runs **{instances_70b_int4}× 70B model(s)** with 4-bit quantization (fp16 requires larger config)")

    if can_finetune_70b:
        bullets.append("Supports **full fine-tuning of 70B models** (sufficient VRAM for weights + gradients + optimizer)")
    elif can_finetune_30b:
        bullets.append("Supports **full fine-tuning of up to 30B models** — 70B fine-tuning requires LoRA/QLoRA or larger config")
    else:
        bullets.append("Fine-tuning of large models recommended via **LoRA/QLoRA** to fit within available VRAM")

    bullets.append(
        f"**{_tps.fp16_tps:,} tokens/sec** peak inference at FP16 · "
        f"**{_tps.fp8_tps:,} tok/sec** at FP8 · "
        f"**{_tps.int4_tps:,} tok/sec** at INT4 AWQ"
    )
    bullets.append("Concurrent user capacity is workload-dependent — your solutions engineer will size this using the vendor's sizing tool")

    for b in bullets:
        st.markdown(f"- {b}")

    st.caption(
        "Note: VRAM figures are for model weights only. "
        "KV cache (conversation context), activation memory, and OS overhead are additional. "
        "Contact your solutions engineer for a full sizing analysis."
    )


# ─── TAB 3: Results ───
with tabs[2]:
    st.header("Results")

    # ── CONSUMPTION RESULTS ──
    if st.session_state.get("consumption_result"):
        gl = st.session_state.consumption_result

        # Consumption headline metrics
        st.subheader(f"Consumption {gl.term_years}-Year Analysis")
        if use_cases:
            st.caption(f"Use cases: {' · '.join(use_cases)}")

        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Monthly Payment", f"${gl.monthly_payment:,.0f}",
                  help=f"{gl.gpu_count} GPUs × {BILLING_CONSTANTS['hours_per_month']} hr/mo × {gl.committed_utilization_pct*100:.0f}% util × ${gl.gpu_hr_rate:.4f}/GPU-hr")
        g2.metric(f"{gl.term_years}-Year TCV", f"${gl.tcv_with_colo:,.0f}",
                  help="Total contract value including colocation" if gl.colo_total > 0 else "Total contract value")
        g3.metric(f"vs. {gl.provider} (Gross)", f"${gl.savings_vs_cloud_gross:,.0f}",
                  delta=f"{gl.savings_vs_cloud_pct:.1f}%")
        g4.metric("Effective GPU/hr", f"${gl.cost_per_gpu_hr_effective:.4f}",
                  help="Consumption contracted rate — what you pay per GPU-hr at committed utilization")

        if gl.colo_total > 0:
            st.info(f"Colocation included: **${gl.colo_total:,.0f}** over {gl.term_years} years added to TCV.")

        st.markdown("**Cumulative Spend Over Term**")
        _gl_cpg = st.session_state.get("tok_demand", {}).get("cloud_price_growth_pct", 0.0)
        _gl_cpg_note = f" Cloud prices escalating {_gl_cpg*100:+.0f}%/yr." if _gl_cpg != 0.0 else ""
        st.caption(
            "Consumption is pure OpEx — linear monthly payments from day one, no upfront capital. "
            f"Compare to cloud monthly run rate.{_gl_cpg_note}"
        )
        st.plotly_chart(build_consumption_cumulative_chart(gl, gl.provider, _gl_cpg), use_container_width=True)

        # GPU/hr economics
        st.subheader("GPU / Hour Economics")
        gl_hr_df = pd.DataFrame({
            "Scenario": [f"Platform Consumption ({gl.committed_utilization_pct*100:.0f}% committed)", f"{gl.provider} (Public Rate)"],
            f"{gl.term_years}-Year Total": [f"${gl.tcv_with_colo:,.0f}", f"${gl.cloud_total:,.0f}"],
            "$/GPU Hour": [f"${gl.cost_per_gpu_hr_effective:.4f}", f"${gl.cloud_gpu_hr_rate:.4f}"],
        })
        st.dataframe(gl_hr_df, use_container_width=True, hide_index=True)

        if gl.breakeven_utilization_pct is not None:
            st.info(
                f"Break-even utilization: Consumption matches {gl.provider} cost at "
                f"**{gl.breakeven_utilization_pct*100:.0f}% committed utilization**. "
                f"Above this, Consumption is cheaper than cloud."
            )
        else:
            if gl.savings_vs_cloud_gross > 0:
                st.success(f"Consumption is cheaper than {gl.provider} at all utilization levels at this GPU/hr rate.")
            else:
                st.warning(f"Consumption is more expensive than {gl.provider} at this GPU/hr rate and utilization tier.")

        # AI Economics
        if "tokenomics_result" in st.session_state and st.session_state.tokenomics_result:
            tok = st.session_state.tokenomics_result
            td = st.session_state.get("tok_demand", {})
            st.divider()
            st.subheader("AI Economics")
            cloud_model_label = td.get("cloud_model", tok.provider)
            _out_pct = tok.output_token_pct
            _primary_mp = CLOUD_MODEL_PRICES.get(cloud_model_label)
            _primary_blended = primary_blended_per_1m(_primary_mp, _out_pct, tok.cloud_cost_per_1m_tokens)
            _primary_savings, _primary_savings_pct = savings_and_pct(_primary_blended, tok.platform_cost_per_1m_tokens)

            # ── Cost per generated token ──────────────────────────────────────
            st.markdown("**Cost per Generated Token**")
            cpt1, cpt2, cpt3 = st.columns(3)
            cpt1.metric(
                "Platform Cost / Token",
                f"${tok.platform_cost_per_token:.8f}",
                help=f"= ${tok.platform_cost_per_1m_tokens:.4f} / 1M tokens at {tok.gpu_utilization_pct*100:.0f}% GPU utilization.",
            )
            cpt2.metric(
                "Platform Cost / Token (Max GPU)",
                f"${tok.platform_cost_per_token_max_gpu:.8f}",
                delta="at 100% utilization",
                delta_color="off",
                help="Theoretical floor — total subscription cost ÷ max tokens the GPU can physically generate over the term at 100% utilization.",
            )
            cpt3.metric(
                f"{cloud_model_label} Cost / Token",
                f"${tok.cloud_cost_per_token:.8f}",
                delta=f"${tok.cloud_cost_per_token - tok.platform_cost_per_token:+.8f} vs Platform",
                delta_color="inverse",
                help=f"Blended input/output at {_out_pct*100:.0f}% output ratio.",
            )

            tk1, tk2, tk3 = st.columns(3)
            tk1.metric(
                "Platform Consumption / 1M tokens", f"${tok.platform_cost_per_1m_tokens:.2f}",
                help=f"Amortized from {gl.term_years}-yr TCV at {tok.gpu_utilization_pct*100:.0f}% utilization. OSS models: {', '.join(td.get('oss_models', ['N/A']))}.",
            )
            tk2.metric(
                f"{cloud_model_label} / 1M tokens",
                f"${_primary_blended:.2f}",
                help=(
                    f"Input: ${_primary_mp['input']:.2f} · Output: ${_primary_mp['output']:.2f} per 1M "
                    f"({_out_pct*100:.0f}% output ratio)"
                ) if _primary_mp else None,
            )
            tk3.metric(
                "Savings / 1M tokens",
                f"${_primary_savings:.2f}",
                delta=f"{_primary_savings_pct:.1f}%",
                delta_color="normal" if _primary_savings >= 0 else "inverse",
            )

            # ── GPU Economics / Hour ──────────────────────────────────────────
            st.markdown("**GPU Economics / Hour**")
            _, _gl_gpu_savings_pct = savings_and_pct(gl.cloud_gpu_hr_rate, gl.cost_per_gpu_hr_effective)
            ggh1, ggh2, ggh3 = st.columns(3)
            ggh1.metric(
                "Consumption $/GPU-hr",
                f"${gl.cost_per_gpu_hr_effective:.4f}",
                help=f"Effective rate at {gl.committed_utilization_pct*100:.0f}% committed utilization. Includes all-in subscription cost.",
            )
            ggh2.metric(
                f"{gl.provider} $/GPU-hr",
                f"${gl.cloud_gpu_hr_rate:.2f}",
                delta=f"${gl.cloud_gpu_hr_rate - gl.cost_per_gpu_hr_effective:+.2f} vs Consumption",
                delta_color="inverse",
                help="Cloud on-demand GPU-hour rate used for comparison.",
            )
            ggh3.metric(
                "Consumption Savings vs Cloud",
                f"{_gl_gpu_savings_pct:.1f}%",
                delta=f"${gl.savings_vs_cloud_gross:,.0f} over {gl.term_years} yr",
                delta_color="normal" if _gl_gpu_savings_pct > 0 else "inverse",
                help="(Cloud total − Consumption TCV) over the full subscription term.",
            )

            # ── Token value analysis ──────────────────────────────────────────
            st.markdown("**Token Value Analysis**")
            _platform_ttnt_ms = time_to_next_token_ms(tok.platform_tok_per_user_per_sec)
            _cloud_ttnt_ms = time_to_next_token_ms(tok.cloud_tok_per_user_per_sec)
            tv1, tv2, tv3, tv4, tv5 = st.columns(5)
            tv1.metric(
                "Platform Time-to-First-Token",
                f"{tok.platform_ttft_ms:.0f} ms",
                delta=f"−{tok.cloud_ttft_ms - tok.platform_ttft_ms:.0f} ms vs {cloud_model_label}",
                delta_color="normal",
                help="On-prem GPU prefill — no internet RTT, no shared-tenant queuing.",
            )
            tv2.metric(
                f"{cloud_model_label} TTFT",
                f"{tok.cloud_ttft_ms:.0f} ms",
                help="Median TTFT including network round-trip and API queue latency.",
            )
            tv3.metric(
                "Platform Time-to-Next-Token",
                f"{_platform_ttnt_ms:.1f} ms",
                delta=f"vs {_cloud_ttnt_ms:.1f} ms cloud",
                delta_color="normal" if _platform_ttnt_ms <= _cloud_ttnt_ms else "inverse",
                help=f"Inter-token latency = 1000 / tok/s/user. At {tok.concurrent_users} concurrent users, {tok.gpu_utilization_pct*100:.0f}% utilization.",
            )
            tv4.metric(
                "Platform Tok/User/Sec",
                f"{tok.platform_tok_per_user_per_sec:.0f}",
                delta=f"vs {tok.cloud_tok_per_user_per_sec:.0f} cloud",
                delta_color="normal" if tok.platform_tok_per_user_per_sec >= tok.cloud_tok_per_user_per_sec else "inverse",
                help=f"System throughput ÷ {tok.concurrent_users} concurrent users. Cloud rate is per their published SLA.",
            )
            _ipd_delta = tok.platform_intelligence_per_dollar - tok.cloud_intelligence_per_dollar
            tv5.metric(
                "Intelligence / Dollar",
                f"{tok.platform_intelligence_per_dollar:,.0f}",
                delta=f"{_ipd_delta:+,.0f} vs cloud",
                delta_color="normal" if _ipd_delta >= 0 else "inverse",
                help=(
                    "quality_tier × (1M / cost_per_1M) × (100 / ttft_ms). "
                    f"Platform: {tok.platform_intelligence_per_dollar:,.0f} · {cloud_model_label}: {tok.cloud_intelligence_per_dollar:,.0f}"
                ),
            )

            # ── Context intelligence ──────────────────────────────────────────
            st.markdown("**Context Intelligence**")
            _yr1_req_estimate = (
                int(td.get("yr1_tokens", 0) / max(tok.avg_context_tokens, 1))
                if td.get("yr1_tokens", 0) > 0 else 0
            )
            _annual_ctx_cost = tok.cloud_context_cost_per_req * _yr1_req_estimate
            ci1, ci2, ci3, ci4 = st.columns(4)
            ci1.metric(
                "Platform Context / Request",
                f"{tok.platform_context_window_k:,}K tokens",
                delta="$0.00 marginal cost",
                delta_color="normal",
                help=(
                    f"Platform runs {tok.platform_context_window_k}K token context windows at zero marginal cost — "
                    "always fully utilized. No financial reason to truncate."
                ),
            )
            ci2.metric(
                f"{cloud_model_label} Context / Request",
                f"{tok.avg_context_tokens // 1000:,}K tokens (actual)",
                delta=f"${tok.cloud_context_cost_per_req:.4f} / request",
                delta_color="off",
                help=(
                    f"Your configured average. Cloud charges ${tok.cloud_input_price_per_1m:.2f}/1M input tokens — "
                    f"every context token has a price, creating pressure to truncate."
                ),
            )
            ci3.metric(
                "Context Intelligence Multiplier",
                f"{tok.platform_context_multiplier:.2f}×",
                delta=f"vs {tok.cloud_context_multiplier:.2f}× cloud",
                delta_color="normal" if tok.platform_context_multiplier >= tok.cloud_context_multiplier else "inverse",
                help=(
                    "1 + log₂(1 + context_K / 4). Captures the grounding and accuracy benefit of longer context. "
                    f"Platform at {tok.platform_context_window_k}K: {tok.platform_context_multiplier:.2f}× · "
                    f"Cloud at {tok.avg_context_tokens // 1000}K: {tok.cloud_context_multiplier:.2f}×"
                ),
            )
            ci4.metric(
                "Annual Cloud Context Overhead",
                f"${_annual_ctx_cost:,.0f}",
                delta="$0 on Platform",
                delta_color="normal",
                help=(
                    f"${tok.cloud_context_cost_per_req:.4f}/req × ~{_yr1_req_estimate:,} requests/yr. "
                    "This is money spent just to give the model context — not for the answer itself. "
                    "Platform eliminates this cost entirely."
                ),
            )

            # ── TFLOPS & power efficiency ─────────────────────────────────────
            st.markdown("**Compute Efficiency**")
            _eff_kwh = electricity_kwh_usd or 0.12
            _eff_pue = pue_val or 1.4
            _annual_power_cost = annual_power_cost(tok.platform_system_tdp_kw, _eff_pue, _eff_kwh)
            pe1, pe2, pe3 = st.columns(3)
            pe1.metric(
                "System TFLOPS (FP8)",
                f"{tok.platform_tflops_fp8:,.0f}",
                help="Total FP8 Tensor Core TFLOPS across all GPUs. FP8 is the standard inference precision on Blackwell and H200.",
            )
            pe2.metric(
                "TFLOPS / kW",
                f"{tok.platform_tflops_per_kw:,.0f}",
                help=(
                    "Standard IT architect efficiency metric. Measures compute delivered per kilowatt of GPU TDP. "
                    "Higher = more AI work per watt of power budget."
                ),
            )
            pe3.metric(
                "Est. Annual Power Cost",
                f"${_annual_power_cost:,.0f}",
                help=(
                    f"GPU TDP {tok.platform_system_tdp_kw:.1f} kW × PUE {_eff_pue:.2f} × 8,760 hrs × ${_eff_kwh:.3f}/kWh. "
                    "On-prem: power cost is visible and controllable. Cloud: embedded in per-token pricing, not broken out."
                ),
            )

            _extra_models_gl = [(mn, CLOUD_MODEL_PRICES[mn]) for mn in td.get("cloud_models", []) if mn in CLOUD_MODEL_PRICES]
            st.plotly_chart(build_tokenomics_chart(tok, extra_models=_extra_models_gl or None, output_token_pct=_out_pct), use_container_width=True)

            if td and td.get("yr1_tokens", 0) > 0:
                n_years = td["subscription_years"]
                yr_tokens = [td.get(f"yr{i+1}_tokens", 0) for i in range(n_years)]
                gl_fixed_per_yr = gl.tcv_with_colo / n_years
                _sel_models = td.get("cloud_models", [td.get("cloud_model", "")])
                _models_cost = td.get("models_cost", {})
                demand_rows = []
                for i in range(n_years):
                    row = {
                        "Year": f"Year {i+1}",
                        "Token Volume": f"{yr_tokens[i]/1e9:.2f}B",
                        "Consumption Cost (OSS, Annualized)": f"${gl_fixed_per_yr:,.0f}",
                    }
                    for _mn in _sel_models:
                        _mc = _models_cost.get(_mn, {})
                        row[_mn] = f"${_mc.get(f'yr{i+1}', 0):,.0f}"
                    demand_rows.append(row)
                total_row = {
                    "Year": "Total",
                    "Token Volume": f"{sum(yr_tokens)/1e9:.2f}B",
                    "Consumption Cost (OSS, Annualized)": f"${gl.tcv_with_colo:,.0f}",
                }
                for _mn in _sel_models:
                    _mc = _models_cost.get(_mn, {})
                    total_row[_mn] = f"${_mc.get('total', 0):,.0f}"
                demand_rows.append(total_row)
                st.dataframe(pd.DataFrame(demand_rows), use_container_width=True, hide_index=True)
                if td.get("codegen_seat_savings", 0) > 0:
                    st.info(
                        f"**Codegen seat savings**: {td['dev_seats']} devs × "
                        f"${td['seat_cost_per_mo']}/seat/mo ({td['codegen_tool']}) = "
                        f"**${td['codegen_seat_savings']:,.0f}** over {n_years} years."
                    )

        with st.expander("🔍 Methodology"):
            st.caption(gl.methodology_disclosure)

        st.divider()
        st.subheader("Export")
        gl_tok = st.session_state.get("tokenomics_result")
        _gl_td = st.session_state.get("tok_demand")
        _gl_cpg_export = (_gl_td or {}).get("cloud_price_growth_pct", 0.0)
        gl_charts = _build_consumption_chart_images(gl, gl_tok, _gl_td, _gl_cpg_export)
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.download_button(
                "📄 Download CSV",
                data=generate_consumption_csv(
                    gl,
                    cloud_services=st.session_state.get("cloud_services"),
                    tokenomics=gl_tok,
                    tok_demand=_gl_td,
                ),
                file_name=f"Platform_Consumption_TCO_{date.today()}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with col2:
            st.download_button(
                "📊 Download Excel",
                data=generate_consumption_excel(
                    selected_config, subscription_years, gl, hp,
                    cloud_services=st.session_state.get("cloud_services"),
                    tokenomics=gl_tok,
                    tok_demand=_gl_td,
                ),
                file_name=f"Platform_Consumption_TCO_{date.today()}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with col3:
            st.download_button(
                "📑 Download PDF",
                data=generate_consumption_pdf(
                    config_name=selected_config,
                    subscription_years=subscription_years,
                    gl=gl,
                    tokenomics=gl_tok,
                    charts=gl_charts,
                    cloud_services=st.session_state.get("cloud_services"),
                    tok_demand=_gl_td,
                ),
                file_name=f"Platform_Consumption_TCO_{date.today()}.pdf",
                mime="application/octet-stream",
                use_container_width=True,
            )
        with col4:
            st.download_button(
                "📊 Download PowerPoint",
                data=generate_consumption_pptx(
                    config_name=selected_config,
                    subscription_years=subscription_years,
                    gl=gl,
                    hyperscaler=hp,
                    tokenomics=gl_tok,
                    charts=gl_charts,
                    cloud_services=st.session_state.get("cloud_services"),
                    tok_demand=_gl_td,
                ),
                file_name=f"Platform_Consumption_TCO_{date.today()}.pptx",
                mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                use_container_width=True,
            )

    # ── CAPEX RESULTS ──
    elif "tco_result" not in st.session_state or not st.session_state.get("tco_result"):
        st.info("Complete the form and click **▶ Run Analysis** in the sidebar.")
    else:
        tco = st.session_state.tco_result

        # ── Term Comparison (shown when both term quotes were provided) ──
        _tco_alt = st.session_state.get("tco_result_alt")
        _years_alt = st.session_state.get("subscription_years_alt")
        if _tco_alt and _years_alt:
            st.subheader(f"{subscription_years}-Year vs {_years_alt}-Year Term Comparison")
            st.caption(
                f"Same {selected_config} configuration priced at both terms. "
                f"Detailed analysis below uses the {subscription_years}-year (primary) term."
            )

            # Sort so shorter term is always left column
            if subscription_years < _years_alt:
                _yr_l, _tco_l = subscription_years, tco
                _yr_r, _tco_r = _years_alt, _tco_alt
            else:
                _yr_l, _tco_l = _years_alt, _tco_alt
                _yr_r, _tco_r = subscription_years, tco

            _cmp_df = pd.DataFrame({
                "Metric": [
                    "Platform Total Cost",
                    "Monthly Equivalent",
                    "Cloud Equivalent",
                    f"Gross Savings vs Cloud",
                    f"Adjusted Savings vs Cloud",
                    "Payback Period",
                    "Platform Effective $/GPU-hr",
                ],
                f"{_yr_l}-Year": [
                    f"${_tco_l.platform_3yr_total:,.0f}",
                    f"${_tco_l.platform_3yr_total / (_yr_l * 12):,.0f}/mo",
                    f"${_tco_l.cloud_3yr_total:,.0f}",
                    f"${_tco_l.savings_vs_cloud_gross:,.0f}  ({_tco_l.savings_vs_cloud_gross_pct:.1f}%)",
                    f"${_tco_l.savings_vs_cloud_adjusted:,.0f}  ({_tco_l.savings_vs_cloud_adjusted_pct:.1f}%)",
                    f"{_tco_l.payback_months:.1f} mo" if _tco_l.payback_months < 120 else "> 120 mo",
                    f"${_tco_l.platform_cost_per_gpu_hr:.2f}",
                ],
                f"{_yr_r}-Year": [
                    f"${_tco_r.platform_3yr_total:,.0f}",
                    f"${_tco_r.platform_3yr_total / (_yr_r * 12):,.0f}/mo",
                    f"${_tco_r.cloud_3yr_total:,.0f}",
                    f"${_tco_r.savings_vs_cloud_gross:,.0f}  ({_tco_r.savings_vs_cloud_gross_pct:.1f}%)",
                    f"${_tco_r.savings_vs_cloud_adjusted:,.0f}  ({_tco_r.savings_vs_cloud_adjusted_pct:.1f}%)",
                    f"{_tco_r.payback_months:.1f} mo" if _tco_r.payback_months < 120 else "> 120 mo",
                    f"${_tco_r.platform_cost_per_gpu_hr:.2f}",
                ],
            })
            st.dataframe(_cmp_df, use_container_width=True, hide_index=True)
            st.divider()

        # ── A: TCO Comparison ──
        st.subheader(f"{subscription_years}-Year TCO Comparison")
        if use_cases:
            st.caption(f"Use cases: {' · '.join(use_cases)}")

        # TCO comparison is Platform vs a cloud provider — name the provider, not the model.
        _cloud_name = tco.cloud_provider_label

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            f"Platform {subscription_years}-Year Total",
            f"${tco.platform_3yr_total:,.0f}",
            help=(
                "Platform estimated costs plus every operator-borne cost line: "
                "power & cooling, colocation, and GPU ops labor when a loaded FTE rate is set."
            ),
        )
        c2.metric(f"vs. {_cloud_name} (Gross)", f"${tco.savings_vs_cloud_gross:,.0f}", delta=f"{tco.savings_vs_cloud_gross_pct:.1f}%")
        c3.metric(f"vs. {_cloud_name} (Adj.)", f"${tco.savings_vs_cloud_adjusted:,.0f}", delta=f"{tco.savings_vs_cloud_adjusted_pct:.1f}%")
        c4.metric("Payback Period", f"{tco.payback_months:.1f} mo" if tco.payback_months < 60 else "> 60 mo")

        _platform_lines = [f"Platform estimated costs ${tco.platform_3yr_total - tco.platform_power_3yr - tco.colo_3yr - tco.platform_fte_3yr:,.0f}"]
        _platform_lines.append(f"power & cooling ${tco.platform_power_3yr:,.0f}")
        if tco.colo_3yr > 0:
            _platform_lines.append(f"colocation ${tco.colo_3yr:,.0f}")
        if tco.platform_fte_3yr > 0:
            _platform_lines.append(f"GPU ops labor ${tco.platform_fte_3yr:,.0f}")
        st.caption(f"Platform {subscription_years}-year total = " + " + ".join(_platform_lines))

        st.plotly_chart(build_tco_grouped_bar(tco, _cloud_name, subscription_years), use_container_width=True)

        st.markdown(f"**Cumulative Spend Over {subscription_years * 12} Months**")
        _cpg = st.session_state.get("tok_demand", {}).get("cloud_price_growth_pct", 0.0)
        _cpg_note = f" Cloud prices escalating {_cpg*100:+.0f}%/yr (compounded)." if _cpg != 0.0 else ""
        st.caption(
            "Platform hardware as initial capex, remaining subscription costs amortized monthly. "
            f"Cloud cost accrues monthly. DIY is hardware + engineering upfront, then monthly ongoing.{_cpg_note}"
        )
        st.plotly_chart(build_cumulative_spend_chart(tco, subscription_years, _cloud_name, _cpg), use_container_width=True)

        st.markdown("**Savings Value Drivers**")
        st.caption(
            "Gross savings decomposed into compute avoidance, egress elimination, and net of IT management overhead."
        )
        st.plotly_chart(build_value_drivers_chart(tco, _cloud_name), use_container_width=True)

        if getattr(tco, "cloud_egress_3yr", 0.0) > 0:
            st.info(
                f"💾 Data transfer cost included in cloud baseline: **${tco.cloud_egress_3yr:,.0f}** over {subscription_years} years. "
                f"Platform avoids this entirely (private network)."
            )

        st.warning(f"📌 {tco.adjusted_savings_note}")

        if tco.cloud_based_on_actual_spend:
            st.success(f"✅ Cloud TCO based on customer actual {_cloud_name} spend (${monthly_spend:,}/mo)")
        else:
            # No actual spend entered, so the baseline really is the model's rate card.
            st.info(f"Cloud TCO based on public {hp.provider} API pricing (no {_cloud_name} spend entered)")

        with st.expander("🔍 Reference Range Check"):
            st.caption("Compares results to illustrative reference ranges. For calibration only.")
            st.info(tco.reference_cloud_savings_sanity_note)
            st.info(tco.reference_diy_savings_sanity_note)
            st.caption(tco.methodology_disclosure)

        st.divider()

        # ── B: GPU/Hr Economics ──
        st.subheader("GPU / Hour Economics")
        gpu_hr_df = build_gpu_hr_dataframe(tco, selected_config, hp, subscription_years)
        st.dataframe(gpu_hr_df, use_container_width=True, hide_index=True)
        st.divider()

        # ── C: AI Economics ──
        if "tokenomics_result" in st.session_state:
            tok = st.session_state.tokenomics_result
            td = st.session_state.get("tok_demand", {})
            st.subheader("AI Economics")

            # ── Cost/1M comparison ──
            cloud_model_label = td.get("cloud_model", tok.provider)
            _out_pct = tok.output_token_pct
            _primary_mp = CLOUD_MODEL_PRICES.get(cloud_model_label)
            _primary_blended = primary_blended_per_1m(_primary_mp, _out_pct, tok.cloud_cost_per_1m_tokens)
            _primary_savings, _primary_savings_pct = savings_and_pct(_primary_blended, tok.platform_cost_per_1m_tokens)

            # ── Cost per generated token ──────────────────────────────────────
            st.markdown("**Cost per Generated Token**")
            cpt1, cpt2, cpt3 = st.columns(3)
            cpt1.metric(
                "Platform Cost / Token",
                f"${tok.platform_cost_per_token:.8f}",
                help=f"= ${tok.platform_cost_per_1m_tokens:.4f} / 1M tokens at {tok.gpu_utilization_pct*100:.0f}% GPU utilization.",
            )
            cpt2.metric(
                "Platform Cost / Token (Max GPU)",
                f"${tok.platform_cost_per_token_max_gpu:.8f}",
                delta="at 100% utilization",
                delta_color="off",
                help="Theoretical floor — total subscription cost ÷ max tokens the GPU can physically generate over the term at 100% utilization.",
            )
            cpt3.metric(
                f"{cloud_model_label} Cost / Token",
                f"${tok.cloud_cost_per_token:.8f}",
                delta=f"${tok.cloud_cost_per_token - tok.platform_cost_per_token:+.8f} vs Platform",
                delta_color="inverse",
                help=f"Blended input/output at {_out_pct*100:.0f}% output ratio.",
            )

            tk1, tk2, tk3 = st.columns(3)
            tk1.metric(
                "Platform / 1M tokens",
                f"${tok.platform_cost_per_1m_tokens:.2f}",
                help=f"Amortized from {subscription_years}-yr estimated cost at {tok.gpu_utilization_pct*100:.0f}% GPU utilization. OSS models: {', '.join(td.get('oss_models', ['N/A']))} — $0 marginal token cost.",
            )
            tk2.metric(
                f"{cloud_model_label} / 1M tokens",
                f"${_primary_blended:.2f}",
                help=(
                    f"Input: ${_primary_mp['input']:.2f} · Output: ${_primary_mp['output']:.2f} per 1M "
                    f"({_out_pct*100:.0f}% output ratio)"
                ) if _primary_mp else f"Input: ${tok.cloud_input_price_per_1m:.2f} · Output: ${tok.cloud_output_price_per_1m:.2f} per 1M",
            )
            tk3.metric(
                "Savings / 1M tokens",
                f"${_primary_savings:.2f}",
                delta=f"{_primary_savings_pct:.1f}%",
                delta_color="normal" if _primary_savings >= 0 else "inverse",
            )

            # ── GPU Economics / Hour ──────────────────────────────────────────
            st.markdown("**GPU Economics / Hour**")
            _gpu_savings, _gpu_savings_pct = savings_and_pct(hp.gpu_hr_equivalent, tco.platform_cost_per_gpu_hr)
            gh1, gh2, gh3, gh4 = st.columns(4)
            gh1.metric(
                "Platform $/GPU-hr",
                f"${tco.platform_cost_per_gpu_hr:.2f}",
                help=f"Amortized from {subscription_years}-yr estimated cost ÷ total GPU-hours ({tco.platform_gpu_hours_3yr:,.0f} hrs over term).",
            )
            gh2.metric(
                f"{hp.provider} $/GPU-hr",
                f"${hp.gpu_hr_equivalent:.2f}",
                delta=f"${hp.gpu_hr_equivalent - tco.platform_cost_per_gpu_hr:+.2f} vs Platform",
                delta_color="inverse",
                help="Cloud rate normalized from published token pricing to a GPU-hour equivalent. On-demand pricing — no RI/commitment discount applied.",
            )
            gh3.metric(
                "DIY $/GPU-hr",
                f"${tco.diy_cost_per_gpu_hr:.2f}",
                delta=f"${tco.diy_cost_per_gpu_hr - tco.platform_cost_per_gpu_hr:+.2f} vs Platform",
                delta_color="inverse",
                help="Build-your-own: hardware + ops FTEs + power + networking amortized over term.",
            )
            gh4.metric(
                "Platform Savings vs Cloud",
                f"{_gpu_savings_pct:.1f}%",
                delta=f"${_gpu_savings * tco.platform_gpu_hours_3yr:,.0f} over {subscription_years} yr",
                delta_color="normal" if _gpu_savings_pct > 0 else "inverse",
                help=f"Savings × {tco.platform_gpu_hours_3yr:,.0f} GPU-hours over {subscription_years} years.",
            )

            # ── Token value analysis ──────────────────────────────────────────
            st.markdown("**Token Value Analysis**")
            _platform_ttnt_ms = time_to_next_token_ms(tok.platform_tok_per_user_per_sec)
            _cloud_ttnt_ms = time_to_next_token_ms(tok.cloud_tok_per_user_per_sec)
            tv1, tv2, tv3, tv4, tv5 = st.columns(5)
            tv1.metric(
                "Platform Time-to-First-Token",
                f"{tok.platform_ttft_ms:.0f} ms",
                delta=f"−{tok.cloud_ttft_ms - tok.platform_ttft_ms:.0f} ms vs {cloud_model_label}",
                delta_color="normal",
                help="On-prem GPU prefill — no internet RTT, no shared-tenant queuing.",
            )
            tv2.metric(
                f"{cloud_model_label} TTFT",
                f"{tok.cloud_ttft_ms:.0f} ms",
                help="Median TTFT including network round-trip and API queue latency.",
            )
            tv3.metric(
                "Platform Time-to-Next-Token",
                f"{_platform_ttnt_ms:.1f} ms",
                delta=f"vs {_cloud_ttnt_ms:.1f} ms cloud",
                delta_color="normal" if _platform_ttnt_ms <= _cloud_ttnt_ms else "inverse",
                help=f"Inter-token latency = 1000 / tok/s/user. At {tok.concurrent_users} concurrent users, {tok.gpu_utilization_pct*100:.0f}% utilization.",
            )
            tv4.metric(
                "Platform Tok/User/Sec",
                f"{tok.platform_tok_per_user_per_sec:.0f}",
                delta=f"vs {tok.cloud_tok_per_user_per_sec:.0f} cloud",
                delta_color="normal" if tok.platform_tok_per_user_per_sec >= tok.cloud_tok_per_user_per_sec else "inverse",
                help=f"System throughput ÷ {tok.concurrent_users} concurrent users. Cloud rate is per their published SLA.",
            )
            _ipd_delta = tok.platform_intelligence_per_dollar - tok.cloud_intelligence_per_dollar
            tv5.metric(
                "Intelligence / Dollar",
                f"{tok.platform_intelligence_per_dollar:,.0f}",
                delta=f"{_ipd_delta:+,.0f} vs cloud",
                delta_color="normal" if _ipd_delta >= 0 else "inverse",
                help=(
                    "quality_tier × (1M / cost_per_1M) × (100 / ttft_ms). "
                    f"Platform: {tok.platform_intelligence_per_dollar:,.0f} · {cloud_model_label}: {tok.cloud_intelligence_per_dollar:,.0f}"
                ),
            )

            # ── Context intelligence ──────────────────────────────────────────
            st.markdown("**Context Intelligence**")
            _yr1_req_estimate = (
                int(td.get("yr1_tokens", 0) / max(tok.avg_context_tokens, 1))
                if td.get("yr1_tokens", 0) > 0 else 0
            )
            _annual_ctx_cost = tok.cloud_context_cost_per_req * _yr1_req_estimate
            ci1, ci2, ci3, ci4 = st.columns(4)
            ci1.metric(
                "Platform Context / Request",
                f"{tok.platform_context_window_k:,}K tokens",
                delta="$0.00 marginal cost",
                delta_color="normal",
                help=(
                    f"Platform runs {tok.platform_context_window_k}K token context windows at zero marginal cost — "
                    "always fully utilized. No financial reason to truncate."
                ),
            )
            ci2.metric(
                f"{cloud_model_label} Context / Request",
                f"{tok.avg_context_tokens // 1000:,}K tokens (actual)",
                delta=f"${tok.cloud_context_cost_per_req:.4f} / request",
                delta_color="off",
                help=(
                    f"Your configured average. Cloud charges ${tok.cloud_input_price_per_1m:.2f}/1M input tokens — "
                    f"every context token has a price, creating pressure to truncate."
                ),
            )
            ci3.metric(
                "Context Intelligence Multiplier",
                f"{tok.platform_context_multiplier:.2f}×",
                delta=f"vs {tok.cloud_context_multiplier:.2f}× cloud",
                delta_color="normal" if tok.platform_context_multiplier >= tok.cloud_context_multiplier else "inverse",
                help=(
                    "1 + log₂(1 + context_K / 4). Captures the grounding and accuracy benefit of longer context. "
                    f"Platform at {tok.platform_context_window_k}K: {tok.platform_context_multiplier:.2f}× · "
                    f"Cloud at {tok.avg_context_tokens // 1000}K: {tok.cloud_context_multiplier:.2f}×"
                ),
            )
            ci4.metric(
                "Annual Cloud Context Overhead",
                f"${_annual_ctx_cost:,.0f}",
                delta="$0 on Platform",
                delta_color="normal",
                help=(
                    f"${tok.cloud_context_cost_per_req:.4f}/req × ~{_yr1_req_estimate:,} requests/yr. "
                    "This is money spent just to give the model context — not for the answer itself. "
                    "Platform eliminates this cost entirely."
                ),
            )

            # ── TFLOPS & power efficiency ─────────────────────────────────────
            st.markdown("**Compute Efficiency**")
            _eff_kwh = electricity_kwh_usd or 0.12
            _eff_pue = pue_val or 1.4
            _annual_power_cost = annual_power_cost(tok.platform_system_tdp_kw, _eff_pue, _eff_kwh)
            pe1, pe2, pe3 = st.columns(3)
            pe1.metric(
                "System TFLOPS (FP8)",
                f"{tok.platform_tflops_fp8:,.0f}",
                help="Total FP8 Tensor Core TFLOPS across all GPUs. FP8 is the standard inference precision on Blackwell and H200.",
            )
            pe2.metric(
                "TFLOPS / kW",
                f"{tok.platform_tflops_per_kw:,.0f}",
                help=(
                    "Standard IT architect efficiency metric. Compute delivered per kilowatt of GPU TDP. "
                    "Higher = more AI work per watt of power budget."
                ),
            )
            pe3.metric(
                "Est. Annual Power Cost",
                f"${_annual_power_cost:,.0f}",
                help=(
                    f"GPU TDP {tok.platform_system_tdp_kw:.1f} kW × PUE {_eff_pue:.2f} × 8,760 hrs × ${_eff_kwh:.3f}/kWh. "
                    "On-prem power cost is transparent and controllable; cloud embeds it silently in per-token pricing."
                ),
            )

            _extra_models_cap = [(mn, CLOUD_MODEL_PRICES[mn]) for mn in td.get("cloud_models", []) if mn in CLOUD_MODEL_PRICES]
            st.plotly_chart(build_tokenomics_chart(tok, extra_models=_extra_models_cap or None, output_token_pct=_out_pct), use_container_width=True)

            # ── Utilization sensitivity ──
            _util_scenarios = [
                "Platform @ 50% utilization",
                "Platform @ 70% utilization",
                "Platform @ 90% utilization",
            ]
            _util_costs = [
                tok.platform_cost_at_50pct_util,
                tok.platform_cost_at_70pct_util,
                tok.platform_cost_at_90pct_util,
            ]
            for _mn in td.get("cloud_models", [cloud_model_label]):
                _mp = CLOUD_MODEL_PRICES.get(_mn)
                if _mp:
                    _util_scenarios.append(_mn)
                    _util_costs.append(blended_price_per_1m(_mp["input"], _mp["output"], _out_pct))
            util_df = pd.DataFrame({
                "Scenario": _util_scenarios,
                "Cost / 1M Tokens": [f"${c:.2f}" for c in _util_costs],
            })
            st.dataframe(util_df, use_container_width=True, hide_index=True)


            # ── Demand & growth projection ──
            if td and td.get("yr1_tokens", 0) > 0:
                st.divider()
                st.markdown("**Projected Token Demand & Cloud Cost Trajectory**")
                n_years = td["subscription_years"]
                yr_tokens = [td.get(f"yr{i+1}_tokens", 0) for i in range(n_years)]
                total_tokens = sum(yr_tokens)
                # Platform total is the subscription price — fixed regardless of token volume
                platform_fixed = quoted_total + expansion_rack_cost if quoted_total > 0 else None
                _sel_models = td.get("cloud_models", [td.get("cloud_model", "")])
                _models_cost = td.get("models_cost", {})

                demand_rows = []
                for i in range(n_years):
                    row = {
                        "Year": f"Year {i+1}",
                        "Token Volume": f"{yr_tokens[i]/1e9:.2f}B",
                        "Platform Cost (OSS, Annualized)": f"${(platform_fixed / n_years):,.0f}" if platform_fixed else "—",
                    }
                    for _mn in _sel_models:
                        _mc = _models_cost.get(_mn, {})
                        row[_mn] = f"${_mc.get(f'yr{i+1}', 0):,.0f}"
                    demand_rows.append(row)
                total_row = {
                    "Year": "Total",
                    "Token Volume": f"{total_tokens/1e9:.2f}B",
                    "Platform Cost (OSS, Annualized)": f"${platform_fixed:,.0f}" if platform_fixed else "—",
                }
                for _mn in _sel_models:
                    _mc = _models_cost.get(_mn, {})
                    total_row[_mn] = f"${_mc.get('total', 0):,.0f}"
                demand_rows.append(total_row)
                st.dataframe(pd.DataFrame(demand_rows), use_container_width=True, hide_index=True)
                _models_label = ", ".join(_sel_models) if _sel_models else td.get("cloud_model", "")
                _td_cpg = td.get("cloud_price_growth_pct", 0.0)
                _price_esc_note = f" · Cloud price escalation: **{_td_cpg*100:+.0f}%/yr**" if _td_cpg != 0.0 else ""
                st.caption(
                    f"Token demand growth: **{td['annual_growth_rate']*100:.0f}%/yr**{_price_esc_note} · "
                    f"Agentic multiplier: **{td['agentic_multiplier']}×** at **{td['agentic_pct']*100:.0f}%** of workload · "
                    f"Cloud models: **{_models_label}** · Private models on Platform: **{', '.join(td.get('oss_models', []))}** ($0/token) · "
                    f"Inference precision: **{td.get('precision', 'FP16')}** ({td.get('throughput_multiplier', 1.0)}× throughput)"
                )

                # Codegen seat savings
                if td.get("codegen_seat_savings", 0) > 0:
                    st.info(
                        f"**Codegen seat savings**: {td['dev_seats']} developers × "
                        f"${td['seat_cost_per_mo']}/seat/mo ({td['codegen_tool']}) = "
                        f"**${td['codegen_seat_savings']:,.0f}** eliminated over {n_years} years "
                        f"by self-hosting on Platform."
                    )

            with st.expander("GPU throughput details"):
                st.caption(
                    f"GPU throughput: **{tok.total_tokens_per_sec:,.0f} tokens/sec** "
                    f"({cfg['gpu_count']}× {cfg['gpu_type']})  \n"
                    f"Tokens/day @ {tok.gpu_utilization_pct*100:.0f}%: **{tok.tokens_per_day:,.0f}**  \n"
                    f"Tokens over {subscription_years} years (supply): **{tok.tokens_3yr:,.0f}**"
                )
            st.divider()

        # ── Export ──
        st.subheader("Export")
        col1, col2, col3, col4 = st.columns(4)

        _tok_result = st.session_state.get("tokenomics_result", None)
        _tok_demand = st.session_state.get("tok_demand")
        _cpg_export = (_tok_demand or {}).get("cloud_price_growth_pct", 0.0)
        chart_images = _build_chart_images(tco, hp, subscription_years, _tok_result, _tok_demand, _cpg_export)

        with col1:
            excel_bytes = generate_excel(
                config_name=selected_config,
                subscription_years=subscription_years,
                tco=tco,
                hyperscaler=hp,
                provider=tco.cloud_provider_label,
                cloud_services=st.session_state.get("cloud_services"),
                tokenomics=_tok_result,
                tok_demand=_tok_demand,
            )
            st.download_button(
                "📊 Download Excel",
                data=excel_bytes,
                file_name=f"Platform_TCO_Analysis_{date.today()}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

        with col2:
            csv_str = generate_csv(
                tco, hp, provider=tco.cloud_provider_label,
                cloud_services=st.session_state.get("cloud_services"),
                tokenomics=_tok_result,
                tok_demand=_tok_demand,
            )
            st.download_button(
                "📄 Download CSV",
                data=csv_str,
                file_name=f"Platform_TCO_Analysis_{date.today()}.csv",
                mime="text/csv",
                use_container_width=True
            )

        with col3:
            pdf_bytes = generate_pdf(
                config_name=selected_config,
                subscription_years=subscription_years,
                tco=tco,
                hyperscaler=hp,
                tokenomics=_tok_result,
                electricity_kwh_usd=electricity_kwh_usd,
                pue=pue_val,
                gpu_ops_ftes=gpu_ops_ftes,
                charts=chart_images,
                cloud_services=st.session_state.get("cloud_services"),
                tok_demand=_tok_demand,
            )
            st.download_button(
                "📑 Download PDF",
                data=pdf_bytes,
                file_name=f"Platform_TCO_Analysis_{date.today()}.pdf",
                mime="application/octet-stream",
                use_container_width=True
            )

        with col4:
            pptx_bytes = generate_pptx(
                config_name=selected_config,
                subscription_years=subscription_years,
                tco=tco,
                hyperscaler=hp,
                tokenomics=_tok_result,
                charts=chart_images,
                cloud_services=st.session_state.get("cloud_services"),
                tok_demand=_tok_demand,
            )
            st.download_button(
                "📊 Download PowerPoint",
                data=pptx_bytes,
                file_name=f"Platform_TCO_Analysis_{date.today()}.pptx",
                mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                use_container_width=True
            )


# ─────────────────────────────────────────────────────────────────────────────
# RUN BUTTON LOGIC (in sidebar)
# ─────────────────────────────────────────────────────────────────────────────

if run_btn:
    with st.spinner("Running analysis..."):
        baseline_in = TCOBaseline(
            monthly_ai_spend_usd=monthly_spend,
            considering_public_cloud=False,
        )

        colo_in = ColoInputs(
            monthly_rack_fee_usd=colo_rack_fee,
            rack_count=colo_rack_count,
            cross_connect_monthly_usd=colo_cross_connect,
        )

        # TCO comparison names the provider; AI Economics keeps naming the model.
        cloud_label = cloud_provider_label(st.session_state.get("cloud_services"))

        if pricing_mode == "Consumption (OpEx)":
            if gl_gpu_hr_rate <= 0:
                st.error("Enter a Consumption GPU/hr rate in the Pricing & Baseline tab before running.")
                st.stop()

            gl_in = ConsumptionInputs(
                gpu_hr_rate=gl_gpu_hr_rate,
                committed_utilization_pct=gl_committed_util,
            )
            gl_result = calculate_consumption(
                PlatformPricingInputs(
                    config_name=selected_config,
                    subscription_years=subscription_years,
                    # quoted_total_price not used by calculate_consumption; TCV comes from GPU/hr rate
                ),
                hp,
                baseline_in,
                gl_in,
                egress_gb_per_day=egress_gb_per_day,
                egress_cost_per_gb=egress_cost_per_gb,
                colo=colo_in,
                cloud_price_growth_pct=st.session_state.get("tok_demand", {}).get("cloud_price_growth_pct", 0.0),
                cloud_provider_label=cloud_label,
            )


            # Tokenomics: amortize TCV over term
            platform_in_for_tok = PlatformPricingInputs(
                config_name=selected_config,
                subscription_years=subscription_years,
                quoted_total_price=gl_result.tcv_with_colo,
            )
            tokenomics_result = calculate_tokenomics(
                platform=platform_in_for_tok,
                hyperscaler=hp,
                gpu_utilization_pct=gpu_utilization_assumption,
                output_token_pct=output_token_pct,
                throughput_multiplier=_prec["throughput_multiplier"],
                concurrent_users=st.session_state.get("tok_demand", {}).get("concurrent_users", 50),
                cloud_model_meta=CLOUD_MODEL_PRICES.get(primary_model_name),
                platform_quality_tier=st.session_state.get("tok_demand", {}).get("primary_oss_quality_tier", 4.0),
                avg_context_tokens=st.session_state.get("tok_demand", {}).get("avg_context_tokens", 8000),
                platform_context_window_k=st.session_state.get("tok_demand", {}).get("primary_oss_context_window_k", 128),
            )

            st.session_state.consumption_result = gl_result
            st.session_state.tco_result = None
            st.session_state.tokenomics_result = tokenomics_result

        else:
            # CapEx mode
            if quoted_total <= 0:
                st.error("Enter the total Platform estimated cost in the Pricing & Baseline tab before running.")
                st.stop()
            platform_in = PlatformPricingInputs(
                config_name=selected_config,
                subscription_years=subscription_years,
                quoted_total_price=quoted_total,
                expansion_rack_cost=expansion_rack_cost,
                expansion_gpu_count=expansion_gpu_count,
                expansion_gpu_hours=expansion_gpu_hours,
            )
            tco_result = calculate_tco(
                platform_in,
                hp,
                baseline_in,
                egress_gb_per_day=egress_gb_per_day,
                egress_cost_per_gb=egress_cost_per_gb,
                electricity_kwh_usd=electricity_kwh_usd,
                pue=pue_val,
                gpu_ops_ftes=gpu_ops_ftes,
                colo=colo_in,
                cloud_price_growth_pct=st.session_state.get("tok_demand", {}).get("cloud_price_growth_pct", 0.0),
                fte_annual_loaded_cost=fte_annual_loaded_cost,
                cloud_provider_label=cloud_label,
            )
            tokenomics_result = calculate_tokenomics(
                platform=platform_in,
                hyperscaler=hp,
                gpu_utilization_pct=gpu_utilization_assumption,
                output_token_pct=output_token_pct,
                throughput_multiplier=_prec["throughput_multiplier"],
                concurrent_users=st.session_state.get("tok_demand", {}).get("concurrent_users", 50),
                cloud_model_meta=CLOUD_MODEL_PRICES.get(primary_model_name),
                platform_quality_tier=st.session_state.get("tok_demand", {}).get("primary_oss_quality_tier", 4.0),
                avg_context_tokens=st.session_state.get("tok_demand", {}).get("avg_context_tokens", 8000),
                platform_context_window_k=st.session_state.get("tok_demand", {}).get("primary_oss_context_window_k", 128),
            )

            # ── Alt-term comparison (if second quote was provided) ──
            _comparison_years = 5 if subscription_years == 3 else 3
            if comparison_quote > 0:
                _alt_platform_in = PlatformPricingInputs(
                    config_name=selected_config,
                    subscription_years=_comparison_years,
                    quoted_total_price=comparison_quote,
                    # expansion not separately tracked for alt term — should be baked into quote
                )
                _alt_tco = calculate_tco(
                    _alt_platform_in,
                    hp,
                    baseline_in,
                    egress_gb_per_day=egress_gb_per_day,
                    egress_cost_per_gb=egress_cost_per_gb,
                    electricity_kwh_usd=electricity_kwh_usd,
                    pue=pue_val,
                    gpu_ops_ftes=gpu_ops_ftes,
                    colo=colo_in,
                    cloud_price_growth_pct=st.session_state.get("tok_demand", {}).get("cloud_price_growth_pct", 0.0),
                    fte_annual_loaded_cost=fte_annual_loaded_cost,
                    cloud_provider_label=cloud_label,
                )
                st.session_state.tco_result_alt = _alt_tco
                st.session_state.subscription_years_alt = _comparison_years
            else:
                st.session_state.tco_result_alt = None
                st.session_state.subscription_years_alt = None

            st.session_state.tco_result = tco_result
            st.session_state.consumption_result = None
            st.session_state.tokenomics_result = tokenomics_result

    st.rerun()
