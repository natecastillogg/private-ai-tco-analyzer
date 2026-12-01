"""
engine/token_demand.py — the token-demand forecast, as a pure function.

Extracted from app.py's presentation layer so the projected token volumes and
the multi-year per-model cloud-cost trajectory — numbers that flow into the
Results tab and every export — are computed in the tested engine rather than
inline in the UI.

Pure function. No Streamlit imports, no I/O. Mirrors the arithmetic that
previously lived in app.py (the "Derived workload totals" block) exactly.
"""

from typing import List

from .models import WorkloadProfile, TokenDemandResult
from data.constants import CLOUD_MODEL_PRICES, CODEGEN_TOOLS


def calculate_token_demand(
    workload: WorkloadProfile,
    cloud_model_names: List[str],
    primary_model_name: str,
    subscription_years: int,
    annual_growth_rate: float,
    cloud_price_growth_pct: float,
    codegen_tool: str,
) -> TokenDemandResult:
    """
    Project token demand and per-model cloud-cost trajectory over the term.

    Args:
        workload: Daily workload volumes + per-workload output-token fractions.
        cloud_model_names: Selected cloud comparison models (keys in CLOUD_MODEL_PRICES).
        primary_model_name: Primary model for the headline trajectory (usually cloud_model_names[0]).
        subscription_years: Term length in years (3 or 5); caps the totals.
        annual_growth_rate: Annual token-demand growth (e.g. 0.40 for 40%/yr).
        cloud_price_growth_pct: Annual cloud price escalation (e.g. 0.05, may be negative).
        codegen_tool: Current managed codegen tool (key in CODEGEN_TOOLS).

    Returns:
        TokenDemandResult with daily volumes, weighted output %, 5-year token
        volumes, per-model cost trajectory, and codegen seat savings.
    """
    # ── Derived workload totals (daily token volumes) ──
    chatbot_daily = workload.chatbot_users * workload.chatbot_tokens_per_user_day
    codegen_daily = workload.dev_seats * workload.codegen_tokens_per_dev_day
    ext_daily = workload.ext_dau * workload.ext_tokens_per_session * workload.ext_sessions_per_day
    agentic_daily = chatbot_daily * workload.agentic_pct * (workload.agentic_multiplier - 1)
    base_daily = chatbot_daily + codegen_daily + ext_daily + agentic_daily

    # Weighted output-token pct from the workload mix (0.50 fallback when no demand)
    if base_daily > 0:
        output_token_pct = (
            chatbot_daily * workload.chatbot_out_pct
            + codegen_daily * workload.codegen_out_pct
            + ext_daily * workload.custchat_out_pct
            + agentic_daily * workload.agentic_out_pct
        ) / base_daily
    else:
        output_token_pct = 0.50

    # ── Year-over-year token volumes with compounding growth (up to 5 years) ──
    yr1_tokens = base_daily * 365
    yr2_tokens = yr1_tokens * (1 + annual_growth_rate)
    yr3_tokens = yr2_tokens * (1 + annual_growth_rate)
    yr4_tokens = yr3_tokens * (1 + annual_growth_rate)
    yr5_tokens = yr4_tokens * (1 + annual_growth_rate)
    yearly_tokens = [yr1_tokens, yr2_tokens, yr3_tokens, yr4_tokens, yr5_tokens]
    total_tokens = sum(yearly_tokens[:subscription_years])

    # ── Year-over-year cloud API cost, per selected model ──
    def _cloud_cost_for(tokens, in_price, out_price):
        return (tokens * (1 - output_token_pct) / 1e6) * in_price \
             + (tokens * output_token_pct / 1e6) * out_price

    models_cost = {}
    for model_name in cloud_model_names:
        prices = CLOUD_MODEL_PRICES[model_name]
        yr_costs = [
            _cloud_cost_for(
                yearly_tokens[yr],
                prices["input"] * (1 + cloud_price_growth_pct) ** yr,
                prices["output"] * (1 + cloud_price_growth_pct) ** yr,
            )
            for yr in range(5)
        ]
        models_cost[model_name] = {f"yr{i + 1}": yr_costs[i] for i in range(5)}
        models_cost[model_name]["total"] = sum(yr_costs[:subscription_years])

    # Primary model values (headline trajectory + tokenomics engine input)
    primary = models_cost[primary_model_name]

    # ── Codegen seat savings ──
    seat_cost_per_mo = CODEGEN_TOOLS[codegen_tool]
    codegen_seat_savings = workload.dev_seats * seat_cost_per_mo * 12 * subscription_years

    return TokenDemandResult(
        chatbot_daily=chatbot_daily,
        codegen_daily=codegen_daily,
        ext_daily=ext_daily,
        agentic_daily=agentic_daily,
        base_daily=base_daily,
        output_token_pct=output_token_pct,
        yearly_tokens=yearly_tokens,
        total_tokens=total_tokens,
        models_cost=models_cost,
        primary_model=primary_model_name,
        yr1_cloud=primary["yr1"],
        yr2_cloud=primary["yr2"],
        yr3_cloud=primary["yr3"],
        total_cloud=primary["total"],
        final_yr_cloud=primary[f"yr{subscription_years}"],
        seat_cost_per_mo=seat_cost_per_mo,
        codegen_seat_savings=codegen_seat_savings,
    )
