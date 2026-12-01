"""
Unit tests for engine/token_demand.py — calculate_token_demand.

Characterization + behavior tests for the token-demand forecast extracted from
app.py's presentation layer. The characterization tests reproduce the original
inline arithmetic independently and assert the engine matches exactly, so the
extraction is provably behavior-preserving. Behavior tests cover the weighted
output-% fallback, subscription-year capping, growth compounding, and cloud
price escalation.
"""

import pytest

from engine.token_demand import calculate_token_demand
from engine.models import WorkloadProfile
from data.constants import CLOUD_MODEL_PRICES, CODEGEN_TOOLS


# ── Fixtures ────────────────────────────────────────────────────────────────────

@pytest.fixture
def workload():
    """A representative mixed workload (all four demand sources non-zero)."""
    return WorkloadProfile(
        chatbot_users=500,
        chatbot_tokens_per_user_day=8_000,
        dev_seats=120,
        codegen_tokens_per_dev_day=50_000,
        ext_dau=2_000,
        ext_tokens_per_session=1_500,
        ext_sessions_per_day=3,
        agentic_multiplier=8,
        agentic_pct=0.10,
        chatbot_out_pct=0.75,
        codegen_out_pct=0.65,
        custchat_out_pct=0.60,
        agentic_out_pct=0.50,
    )


PRIMARY = "Claude Opus 4.8"
SECONDARY = "Claude Sonnet 5"
TOOL = "GitHub Copilot"


# ── Reference implementation (the original app.py arithmetic) ────────────────────

def _reference(wl, cloud_model_names, primary, years, growth, price_growth, tool):
    """Independent re-implementation of the pre-extraction inline math."""
    chatbot_daily = wl.chatbot_users * wl.chatbot_tokens_per_user_day
    codegen_daily = wl.dev_seats * wl.codegen_tokens_per_dev_day
    ext_daily = wl.ext_dau * wl.ext_tokens_per_session * wl.ext_sessions_per_day
    agentic_daily = chatbot_daily * wl.agentic_pct * (wl.agentic_multiplier - 1)
    base_daily = chatbot_daily + codegen_daily + ext_daily + agentic_daily

    if base_daily > 0:
        out_pct = (
            chatbot_daily * wl.chatbot_out_pct
            + codegen_daily * wl.codegen_out_pct
            + ext_daily * wl.custchat_out_pct
            + agentic_daily * wl.agentic_out_pct
        ) / base_daily
    else:
        out_pct = 0.50

    yr1 = base_daily * 365
    all_yr = [yr1]
    for _ in range(4):
        all_yr.append(all_yr[-1] * (1 + growth))
    total_tokens = sum(all_yr[:years])

    def cost(tokens, in_p, out_p):
        return (tokens * (1 - out_pct) / 1e6) * in_p + (tokens * out_pct / 1e6) * out_p

    models_cost = {}
    for mn in cloud_model_names:
        mp = CLOUD_MODEL_PRICES[mn]
        yr_costs = [
            cost(all_yr[y], mp["input"] * (1 + price_growth) ** y, mp["output"] * (1 + price_growth) ** y)
            for y in range(5)
        ]
        models_cost[mn] = {f"yr{i + 1}": yr_costs[i] for i in range(5)}
        models_cost[mn]["total"] = sum(yr_costs[:years])

    seat = CODEGEN_TOOLS[tool]
    return {
        "base_daily": base_daily,
        "out_pct": out_pct,
        "all_yr": all_yr,
        "total_tokens": total_tokens,
        "models_cost": models_cost,
        "seat_savings": wl.dev_seats * seat * 12 * years,
        "seat": seat,
    }


# ── Characterization: engine matches the original arithmetic exactly ─────────────

class TestCharacterization:

    @pytest.mark.parametrize("years", [3, 5])
    @pytest.mark.parametrize("growth", [0.0, 0.40])
    @pytest.mark.parametrize("price_growth", [0.0, 0.10, -0.10])
    def test_matches_reference(self, workload, years, growth, price_growth):
        names = [PRIMARY, SECONDARY]
        ref = _reference(workload, names, PRIMARY, years, growth, price_growth, TOOL)
        res = calculate_token_demand(
            workload=workload,
            cloud_model_names=names,
            primary_model_name=PRIMARY,
            subscription_years=years,
            annual_growth_rate=growth,
            cloud_price_growth_pct=price_growth,
            codegen_tool=TOOL,
        )

        assert res.base_daily == pytest.approx(ref["base_daily"])
        assert res.output_token_pct == pytest.approx(ref["out_pct"])
        assert res.yearly_tokens == pytest.approx(ref["all_yr"])
        assert res.total_tokens == pytest.approx(ref["total_tokens"])
        assert res.codegen_seat_savings == pytest.approx(ref["seat_savings"])
        assert res.seat_cost_per_mo == ref["seat"]
        for mn in names:
            for key in ("yr1", "yr2", "yr3", "yr4", "yr5", "total"):
                assert res.models_cost[mn][key] == pytest.approx(ref["models_cost"][mn][key])
        # Primary passthrough fields track the primary model's trajectory
        assert res.yr1_cloud == pytest.approx(ref["models_cost"][PRIMARY]["yr1"])
        assert res.total_cloud == pytest.approx(ref["models_cost"][PRIMARY]["total"])
        assert res.final_yr_cloud == pytest.approx(ref["models_cost"][PRIMARY][f"yr{years}"])


# ── Daily volume math ────────────────────────────────────────────────────────────

class TestDailyVolumes:

    def test_component_volumes(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.0, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert res.chatbot_daily == 500 * 8_000
        assert res.codegen_daily == 120 * 50_000
        assert res.ext_daily == 2_000 * 1_500 * 3
        # agentic = chatbot_daily * agentic_pct * (multiplier - 1)
        assert res.agentic_daily == pytest.approx(500 * 8_000 * 0.10 * (8 - 1))
        assert res.base_daily == pytest.approx(
            res.chatbot_daily + res.codegen_daily + res.ext_daily + res.agentic_daily
        )

    def test_year1_tokens_is_base_times_365(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=5, annual_growth_rate=0.25, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert res.yearly_tokens[0] == pytest.approx(res.base_daily * 365)


# ── Weighted output-token pct ────────────────────────────────────────────────────

class TestOutputTokenPct:

    def test_zero_demand_falls_back_to_half(self):
        empty = WorkloadProfile()  # all zeros
        res = calculate_token_demand(
            workload=empty, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.4, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert res.base_daily == 0
        assert res.output_token_pct == 0.50
        assert res.total_tokens == 0
        assert res.total_cloud == 0
        assert res.codegen_seat_savings == 0

    def test_single_workload_output_pct_equals_that_workload(self):
        # Only chatbot demand → weighted output pct is exactly chatbot_out_pct
        wl = WorkloadProfile(
            chatbot_users=10, chatbot_tokens_per_user_day=1_000,
            chatbot_out_pct=0.8, agentic_pct=0.0,
        )
        res = calculate_token_demand(
            workload=wl, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.0, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert res.output_token_pct == pytest.approx(0.8)

    def test_weighted_between_workload_extremes(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.0, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        # blended value must sit within the min/max of the per-workload fractions
        assert 0.50 <= res.output_token_pct <= 0.75


# ── Growth compounding + term capping ────────────────────────────────────────────

class TestGrowthAndTerm:

    def test_growth_compounds(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=5, annual_growth_rate=0.40, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        for i in range(1, 5):
            assert res.yearly_tokens[i] == pytest.approx(res.yearly_tokens[i - 1] * 1.40)

    def test_total_caps_at_subscription_years(self, workload):
        r3 = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.40, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        r5 = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=5, annual_growth_rate=0.40, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert r3.total_tokens == pytest.approx(sum(r3.yearly_tokens[:3]))
        assert r5.total_tokens > r3.total_tokens
        # yearly volumes are term-independent; only the summed total differs
        assert r3.yearly_tokens == pytest.approx(r5.yearly_tokens)

    def test_final_yr_cloud_tracks_term(self, workload):
        r3 = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.40, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert r3.final_yr_cloud == pytest.approx(r3.models_cost[PRIMARY]["yr3"])


# ── Cloud price escalation ───────────────────────────────────────────────────────

class TestPriceEscalation:

    def test_positive_escalation_raises_later_years(self, workload):
        flat = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=5, annual_growth_rate=0.0, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        rising = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=5, annual_growth_rate=0.0, cloud_price_growth_pct=0.10, codegen_tool=TOOL,
        )
        # Year 1 (exponent 0) is unaffected; later years cost more under escalation
        assert rising.models_cost[PRIMARY]["yr1"] == pytest.approx(flat.models_cost[PRIMARY]["yr1"])
        assert rising.models_cost[PRIMARY]["yr5"] > flat.models_cost[PRIMARY]["yr5"]

    def test_escalation_matches_compound_factor(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=5, annual_growth_rate=0.0, cloud_price_growth_pct=0.10, codegen_tool=TOOL,
        )
        # With zero demand growth, yearly tokens are flat, so cost ratio yr5/yr1 == 1.10**4
        ratio = res.models_cost[PRIMARY]["yr5"] / res.models_cost[PRIMARY]["yr1"]
        assert ratio == pytest.approx(1.10 ** 4)


# ── Codegen seat savings ─────────────────────────────────────────────────────────

class TestSeatSavings:

    def test_seat_savings_formula(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.0, cloud_price_growth_pct=0.0, codegen_tool=TOOL,
        )
        assert res.seat_cost_per_mo == CODEGEN_TOOLS[TOOL]
        assert res.codegen_seat_savings == 120 * CODEGEN_TOOLS[TOOL] * 12 * 3

    def test_no_tool_means_no_savings(self, workload):
        res = calculate_token_demand(
            workload=workload, cloud_model_names=[PRIMARY], primary_model_name=PRIMARY,
            subscription_years=3, annual_growth_rate=0.0, cloud_price_growth_pct=0.0,
            codegen_tool="None — not using managed tools",
        )
        assert res.seat_cost_per_mo == 0
        assert res.codegen_seat_savings == 0
