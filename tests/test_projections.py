"""
Unit tests for engine/projections.py — chart-backing projection math.

Characterization + behavior tests for the cumulative-spend amortization (CapEx +
Consumption), the payback/crossover detection, the savings value-driver
decomposition, and blended per-1M pricing — all extracted from app.py's chart
builders. The characterization tests re-implement the original inline arithmetic
independently and assert the engine matches exactly.
"""

import pytest

from engine.projections import (
    cumulative_spend_series,
    consumption_cumulative_series,
    value_driver_breakdown,
    blended_price_per_1m,
    cost_waterfall_buildup,
)


# ── Reference re-implementations (original inline chart math) ─────────────────────

def _ref_cumulative(platform_total, platform_hw, cloud_total, diy_hw, diy_eng, diy_total, years, pg):
    total_months = years * 12
    months = list(range(total_months + 1))
    platform_ongoing = (platform_total - platform_hw) / total_months
    platform_cum = [platform_hw + m * platform_ongoing for m in months]
    if pg != 0.0:
        g = 1.0 + pg
        yr0 = cloud_total / sum(g**yr for yr in range(years))
        monthly_by_year = [yr0 / 12 * g**yr for yr in range(years)]
        cloud_cum = [0.0]
        for m in range(1, total_months + 1):
            cloud_cum.append(cloud_cum[-1] + monthly_by_year[(m - 1) // 12])
    else:
        cloud_monthly = cloud_total / total_months
        cloud_cum = [m * cloud_monthly for m in months]
    diy_upfront = diy_hw + diy_eng
    diy_ongoing = max(0, (diy_total - diy_upfront) / total_months)
    diy_cum = [diy_upfront + m * diy_ongoing for m in months]
    crossover = next((m for m in months[1:] if platform_cum[m] <= cloud_cum[m]), None)
    return months, platform_cum, cloud_cum, diy_cum, crossover


# ── cumulative_spend_series ──────────────────────────────────────────────────────

class TestCumulativeSpend:

    ARGS = dict(
        platform_3yr_total=1_200_000, platform_hardware_cost=700_000,
        cloud_3yr_total=2_000_000,
        diy_hardware_est=945_000, diy_engineering=400_000, diy_3yr_total=2_500_000,
    )

    @pytest.mark.parametrize("years", [3, 5])
    @pytest.mark.parametrize("pg", [0.0, 0.10, -0.08])
    def test_matches_reference(self, years, pg):
        res = cumulative_spend_series(**self.ARGS, subscription_years=years, cloud_price_growth_pct=pg)
        months, platform, cloud, diy, cross = _ref_cumulative(
            self.ARGS["platform_3yr_total"], self.ARGS["platform_hardware_cost"],
            self.ARGS["cloud_3yr_total"], self.ARGS["diy_hardware_est"],
            self.ARGS["diy_engineering"], self.ARGS["diy_3yr_total"], years, pg,
        )
        assert res.months == months
        assert res.platform_cumulative == pytest.approx(platform)
        assert res.cloud_cumulative == pytest.approx(cloud)
        assert res.diy_cumulative == pytest.approx(diy)
        assert res.crossover_month == cross

    def test_month_zero_endpoints(self):
        res = cumulative_spend_series(**self.ARGS, subscription_years=3)
        assert res.platform_cumulative[0] == self.ARGS["platform_hardware_cost"]      # capex spike
        assert res.cloud_cumulative[0] == 0.0                                  # no upfront
        assert res.diy_cumulative[0] == self.ARGS["diy_hardware_est"] + self.ARGS["diy_engineering"]

    def test_series_length_matches_term(self):
        r3 = cumulative_spend_series(**self.ARGS, subscription_years=3)
        r5 = cumulative_spend_series(**self.ARGS, subscription_years=5)
        assert len(r3.months) == 37 and len(r3.platform_cumulative) == 37
        assert len(r5.months) == 61 and len(r5.cloud_cumulative) == 61

    def test_final_month_totals(self):
        res = cumulative_spend_series(**self.ARGS, subscription_years=3)
        assert res.platform_cumulative[-1] == pytest.approx(self.ARGS["platform_3yr_total"])
        assert res.cloud_cumulative[-1] == pytest.approx(self.ARGS["cloud_3yr_total"])

    def test_crossover_detected_when_platform_wins(self):
        # Cloud far more expensive → Platform must cross under it before term end
        res = cumulative_spend_series(
            platform_3yr_total=1_000_000, platform_hardware_cost=700_000,
            cloud_3yr_total=3_000_000,
            diy_hardware_est=900_000, diy_engineering=400_000, diy_3yr_total=2_000_000,
            subscription_years=3,
        )
        assert res.crossover_month is not None
        assert res.platform_cumulative[res.crossover_month] <= res.cloud_cumulative[res.crossover_month]
        # month just before crossover, Platform was still above cloud
        assert res.platform_cumulative[res.crossover_month - 1] > res.cloud_cumulative[res.crossover_month - 1]

    def test_no_crossover_when_cloud_cheaper(self):
        res = cumulative_spend_series(
            platform_3yr_total=2_000_000, platform_hardware_cost=700_000,
            cloud_3yr_total=500_000,
            diy_hardware_est=900_000, diy_engineering=400_000, diy_3yr_total=2_000_000,
            subscription_years=3,
        )
        assert res.crossover_month is None

    def test_escalation_raises_cloud_endpoint_stays_fixed(self):
        # Escalation redistributes cloud spend across years but the term total is preserved
        flat = cumulative_spend_series(**self.ARGS, subscription_years=5, cloud_price_growth_pct=0.0)
        rising = cumulative_spend_series(**self.ARGS, subscription_years=5, cloud_price_growth_pct=0.15)
        assert rising.cloud_cumulative[-1] == pytest.approx(flat.cloud_cumulative[-1])
        # early months cheaper under escalation (back-loaded), so cross later or not at all
        assert rising.cloud_cumulative[12] < flat.cloud_cumulative[12]


# ── consumption_cumulative_series ──────────────────────────────────────────────────

class TestConsumptionCumulative:

    def test_matches_reference_flat(self):
        res = consumption_cumulative_series(term_months=36, monthly_payment=40_000, colo_total=36_000, cloud_total=2_000_000)
        colo_monthly = 36_000 / 36
        gl_monthly = 40_000 + colo_monthly
        cloud_monthly = 2_000_000 / 36
        assert res.consumption_cumulative[-1] == pytest.approx(gl_monthly * 36)
        assert res.cloud_cumulative[-1] == pytest.approx(cloud_monthly * 36)
        assert res.consumption_cumulative[0] == 0.0 and res.cloud_cumulative[0] == 0.0

    def test_matches_reference_escalation(self):
        term, mp, colo, cloud, pg = 36, 40_000, 0, 2_000_000, 0.10
        res = consumption_cumulative_series(term_months=term, monthly_payment=mp, colo_total=colo, cloud_total=cloud, cloud_price_growth_pct=pg)
        g = 1.0 + pg
        yr0 = cloud / sum(g**yr for yr in range(term // 12))
        cloud_cum = [0.0]
        for m in range(1, term + 1):
            cloud_cum.append(cloud_cum[-1] + yr0 / 12 * g**((m - 1) // 12))
        assert res.cloud_cumulative == pytest.approx(cloud_cum)

    def test_crossover_consumption_cheaper(self):
        res = consumption_cumulative_series(term_months=36, monthly_payment=20_000, colo_total=0, cloud_total=2_000_000)
        # Consumption is linear and cheaper from month 1 → crossover at month 1
        assert res.crossover_month == 1

    def test_zero_term_is_safe(self):
        res = consumption_cumulative_series(term_months=0, monthly_payment=40_000, colo_total=0, cloud_total=1_000_000)
        assert res.months == [0]
        assert res.consumption_cumulative == [0.0]
        assert res.crossover_month is None


# ── value_driver_breakdown ───────────────────────────────────────────────────────

class TestValueDrivers:

    def test_decomposition(self):
        res = value_driver_breakdown(savings_vs_cloud_gross=1_000_000, cloud_egress_3yr=120_000, savings_vs_cloud_adjusted=800_000)
        assert res.egress_savings == 120_000
        assert res.compute_savings == 1_000_000 - 120_000
        assert res.mgmt_deduction == -(1_000_000 - 800_000)
        assert res.net_adjusted == 800_000

    def test_reconciles_gross_to_net(self):
        # compute + egress = gross;  gross + mgmt_deduction = net
        res = value_driver_breakdown(savings_vs_cloud_gross=1_000_000, cloud_egress_3yr=120_000, savings_vs_cloud_adjusted=800_000)
        assert res.compute_savings + res.egress_savings == pytest.approx(1_000_000)
        assert 1_000_000 + res.mgmt_deduction == pytest.approx(res.net_adjusted)

    def test_no_egress(self):
        res = value_driver_breakdown(savings_vs_cloud_gross=500_000, cloud_egress_3yr=0.0, savings_vs_cloud_adjusted=400_000)
        assert res.egress_savings == 0.0
        assert res.compute_savings == 500_000


# ── blended_price_per_1m ─────────────────────────────────────────────────────────

class TestBlendedPrice:

    def test_all_output(self):
        assert blended_price_per_1m(3.0, 15.0, 1.0) == pytest.approx(15.0)

    def test_all_input(self):
        assert blended_price_per_1m(3.0, 15.0, 0.0) == pytest.approx(3.0)

    def test_mix(self):
        assert blended_price_per_1m(3.0, 15.0, 0.25) == pytest.approx(3.0 * 0.75 + 15.0 * 0.25)


# ── cost_waterfall_buildup ───────────────────────────────────────────────────────

class TestCostWaterfall:

    def test_reconciles_by_construction(self):
        # The defining property: the labeled total equals the sum of segment bars.
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_186_000, platform_expansion_cost=150_000, colo_3yr=36_000,
            platform_power_3yr=40_000, platform_residual_value=98_000, term_years=3,
        )
        assert wf.total == pytest.approx(sum(s.amount for s in wf.segments))

    def test_total_is_platform_total_minus_residual(self):
        # Power and ops labor are inside platform_3yr_total now, so the waterfall total
        # differs from the headline total by the residual credit alone.
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_186_000, platform_expansion_cost=150_000, colo_3yr=36_000,
            platform_power_3yr=40_000, platform_residual_value=98_000, term_years=3,
        )
        assert wf.total == pytest.approx(1_186_000 - 98_000)

    def test_subscription_bar_is_quote_net_of_every_other_cost_line(self):
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_186_000, platform_expansion_cost=150_000, colo_3yr=36_000,
            platform_power_3yr=40_000, platform_residual_value=98_000, term_years=3,
            platform_fte_3yr=60_000,
        )
        sub = next(s for s in wf.segments if s.label.startswith("Platform Subscription"))
        assert sub.amount == pytest.approx(1_186_000 - 150_000 - 36_000 - 40_000 - 60_000)

    def test_power_is_not_double_counted(self):
        # Regression: power lives in platform_3yr_total, so it must be netted out of the
        # subscription bar rather than added on top of it.
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_000_000, platform_expansion_cost=0, colo_3yr=0,
            platform_power_3yr=30_000, platform_residual_value=0, term_years=3,
        )
        assert wf.total == pytest.approx(1_000_000)

    def test_ops_labor_bar_present_only_when_costed(self):
        with_labor = cost_waterfall_buildup(
            platform_3yr_total=1_060_000, platform_expansion_cost=0, colo_3yr=0,
            platform_power_3yr=30_000, platform_residual_value=0, term_years=3,
            platform_fte_3yr=60_000,
        )
        without = cost_waterfall_buildup(
            platform_3yr_total=1_000_000, platform_expansion_cost=0, colo_3yr=0,
            platform_power_3yr=30_000, platform_residual_value=0, term_years=3,
        )
        assert any("GPU Ops Labor" in s.label for s in with_labor.segments)
        assert not any("GPU Ops Labor" in s.label for s in without.segments)

    def test_residual_is_a_negative_credit(self):
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_000_000, platform_expansion_cost=0, colo_3yr=0,
            platform_power_3yr=30_000, platform_residual_value=98_000, term_years=3,
        )
        residual = next(s for s in wf.segments if s.kind == "credit")
        assert residual.amount == pytest.approx(-98_000)
        assert residual.label == "Residual (credit)"

    def test_zero_lines_dropped_but_total_unchanged(self):
        # No expansion, no colo → those bars are absent, but the total still reconciles.
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_000_000, platform_expansion_cost=0, colo_3yr=0,
            platform_power_3yr=30_000, platform_residual_value=98_000, term_years=3,
        )
        labels = [s.label for s in wf.segments]
        assert "Expansion" not in labels
        assert not any(l.startswith("Colocation") for l in labels)
        assert wf.total == pytest.approx(sum(s.amount for s in wf.segments))
        assert wf.total == pytest.approx(1_000_000 - 98_000)

    def test_no_support_bar(self):
        # Support is deliberately excluded (it is inside the quote already).
        wf = cost_waterfall_buildup(
            platform_3yr_total=1_000_000, platform_expansion_cost=0, colo_3yr=0,
            platform_power_3yr=30_000, platform_residual_value=98_000, term_years=3,
        )
        assert not any("Support" in s.label for s in wf.segments)

    def test_total_label_reflects_term(self):
        wf3 = cost_waterfall_buildup(1_000_000, 0, 0, 30_000, 98_000, term_years=3)
        wf5 = cost_waterfall_buildup(1_000_000, 0, 0, 30_000, 98_000, term_years=5)
        assert wf3.total_label == "Platform 3-yr TCO"
        assert wf5.total_label == "Platform 5-yr TCO"
