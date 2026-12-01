"""
Unit tests for engine/results_metrics.py — Results-tab display metrics.

Characterization + behavior tests for the small metrics that were computed
inline (and duplicated) in app.py's CapEx and Consumption result blocks:
primary blended $/1M with fallback, savings + %, time-to-next-token, and annual
power cost.
"""

import pytest

from engine.results_metrics import (
    primary_blended_per_1m,
    savings_and_pct,
    time_to_next_token_ms,
    annual_power_cost,
)
from engine.projections import blended_price_per_1m
from data.constants import BILLING_CONSTANTS


# ── primary_blended_per_1m ───────────────────────────────────────────────────────

class TestPrimaryBlended:

    def test_uses_model_price_when_present(self):
        mp = {"input": 3.0, "output": 15.0}
        assert primary_blended_per_1m(mp, 0.25, fallback=99.0) == pytest.approx(
            blended_price_per_1m(3.0, 15.0, 0.25)
        )

    def test_falls_back_when_price_missing(self):
        assert primary_blended_per_1m(None, 0.25, fallback=7.5) == 7.5

    def test_falls_back_on_empty_dict(self):
        # `.get()` returning an empty/false-y mapping must use the fallback, not KeyError
        assert primary_blended_per_1m({}, 0.5, fallback=4.2) == 4.2

    def test_matches_old_inline_formula(self):
        mp = {"input": 2.0, "output": 10.0}
        out_pct = 0.6
        old = mp["input"] * (1 - out_pct) + mp["output"] * out_pct
        assert primary_blended_per_1m(mp, out_pct, fallback=0.0) == pytest.approx(old)


# ── savings_and_pct ──────────────────────────────────────────────────────────────

class TestSavingsAndPct:

    def test_positive_savings(self):
        savings, pct = savings_and_pct(reference=10.0, ours=4.0)
        assert savings == pytest.approx(6.0)
        assert pct == pytest.approx(60.0)

    def test_negative_savings_when_we_cost_more(self):
        savings, pct = savings_and_pct(reference=4.0, ours=10.0)
        assert savings == pytest.approx(-6.0)
        assert pct == pytest.approx(-150.0)

    def test_zero_reference_gives_zero_pct(self):
        savings, pct = savings_and_pct(reference=0.0, ours=5.0)
        assert savings == pytest.approx(-5.0)
        assert pct == 0.0

    def test_negative_reference_gives_zero_pct(self):
        _, pct = savings_and_pct(reference=-3.0, ours=1.0)
        assert pct == 0.0

    def test_matches_old_inline_guarded_formula(self):
        reference, ours = 12.5, 4.0
        savings = reference - ours
        pct = (savings / reference * 100) if reference > 0 else 0.0
        got_s, got_p = savings_and_pct(reference, ours)
        assert (got_s, got_p) == pytest.approx((savings, pct))


# ── time_to_next_token_ms ────────────────────────────────────────────────────────

class TestTimeToNextToken:

    def test_inverse_relationship(self):
        assert time_to_next_token_ms(100.0) == pytest.approx(10.0)
        assert time_to_next_token_ms(50.0) == pytest.approx(20.0)

    def test_zero_throughput_is_zero(self):
        assert time_to_next_token_ms(0.0) == 0.0

    def test_negative_throughput_is_zero(self):
        assert time_to_next_token_ms(-5.0) == 0.0


# ── annual_power_cost ────────────────────────────────────────────────────────────

class TestAnnualPowerCost:

    def test_formula(self):
        hrs = BILLING_CONSTANTS["hours_per_year"]
        assert annual_power_cost(system_tdp_kw=10.0, pue=1.4, kwh_usd=0.12) == pytest.approx(
            10.0 * 1.4 * hrs * 0.12
        )

    def test_scales_linearly_with_each_factor(self):
        base = annual_power_cost(10.0, 1.4, 0.12)
        assert annual_power_cost(20.0, 1.4, 0.12) == pytest.approx(2 * base)
        assert annual_power_cost(10.0, 2.8, 0.12) == pytest.approx(2 * base)
        assert annual_power_cost(10.0, 1.4, 0.24) == pytest.approx(2 * base)

    def test_zero_tdp_zero_cost(self):
        assert annual_power_cost(0.0, 1.4, 0.12) == 0.0
