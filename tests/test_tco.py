"""
Unit tests for engine/tco.py — calculate_tco and calculate_consumption.

All tests use pure inputs and known expected values derived by hand.
No mocking: these are pure functions with no I/O.
"""

import pytest
from engine.tco import calculate_tco, calculate_consumption
from engine.models import (
    PlatformPricingInputs,
    HyperscalerPricing,
    TCOBaseline,
    ColoInputs,
    ConsumptionInputs,
)
from data.constants import BILLING_CONSTANTS


# ── Shared fixtures ────────────────────────────────────────────────────────────

@pytest.fixture
def platform_small():
    return PlatformPricingInputs(
        config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
        subscription_years=3,
        quoted_total_price=500_000,
    )


@pytest.fixture
def platform_large():
    return PlatformPricingInputs(
        config_name="Large Gen2 H200 (16x H200)",
        subscription_years=3,
        quoted_total_price=2_000_000,
    )


@pytest.fixture
def hyperscaler_aws():
    """AWS Bedrock curated rates."""
    return HyperscalerPricing(
        provider="AWS Bedrock",
        gpu_hr_equivalent=10.0,
        raw_token_price_input=3.00,
        raw_token_price_output=15.00,
        fetch_timestamp="Public API rate · Jun 2026",
    )


@pytest.fixture
def baseline_no_spend():
    return TCOBaseline(monthly_ai_spend_usd=0.0)


@pytest.fixture
def baseline_with_spend():
    return TCOBaseline(monthly_ai_spend_usd=50_000.0)


# ── calculate_tco: basic CapEx path ───────────────────────────────────────────

class TestCalculateTCO:

    def test_platform_total_is_quote_plus_power(self, platform_small, hyperscaler_aws, baseline_no_spend):
        """Platform 3-yr total = quote + power (no colo, no expansion, no costed labor)."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend)
        assert tco.platform_3yr_total == pytest.approx(500_000 + tco.platform_power_3yr, rel=1e-6)
        assert tco.platform_power_3yr > 0

    def test_power_included_in_platform_total(self, platform_small, hyperscaler_aws, baseline_no_spend):
        """Regression: power is a real operator cost and DIY already charges it.

        Leaving it out of the Platform total understated Platform and skewed the DIY
        comparison in Platform's favour by exactly the power amount.
        """
        cheap = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend,
                              electricity_kwh_usd=0.05, pue=1.2)
        pricey = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend,
                               electricity_kwh_usd=0.30, pue=1.2)
        assert pricey.platform_3yr_total > cheap.platform_3yr_total
        assert (pricey.platform_3yr_total - cheap.platform_3yr_total) == pytest.approx(
            pricey.platform_power_3yr - cheap.platform_power_3yr
        )

    def test_monthly_equivalent(self, platform_small, hyperscaler_aws, baseline_no_spend):
        """Monthly equivalent = full total / (years × 12), colo and power included."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend)
        assert tco.platform_monthly_equivalent == pytest.approx(tco.platform_3yr_total / 36, rel=1e-6)

    def test_fte_cost_added_only_when_rate_supplied(self, platform_small, hyperscaler_aws, baseline_no_spend):
        """Headcount alone changes nothing in dollars; a loaded rate does."""
        headcount_only = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend,
                                       gpu_ops_ftes=2)
        costed = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend,
                               gpu_ops_ftes=2, fte_annual_loaded_cost=180_000)
        assert headcount_only.platform_fte_3yr == 0.0
        assert costed.platform_fte_3yr == pytest.approx(2 * 180_000 * 3)
        assert costed.platform_3yr_total == pytest.approx(
            headcount_only.platform_3yr_total + 2 * 180_000 * 3
        )

    def test_costed_labor_drops_mgmt_buffer(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Explicit labor dollars replace the % add-back — never both."""
        costed = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend,
                               gpu_ops_ftes=2, fte_annual_loaded_cost=180_000)
        assert costed.savings_vs_cloud_adjusted == pytest.approx(costed.savings_vs_cloud_gross)

    def test_headcount_only_keeps_mgmt_buffer(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """With no loaded rate, the legacy 20% buffer for 1-2 FTEs still applies."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend, gpu_ops_ftes=2)
        assert tco.savings_vs_cloud_adjusted == pytest.approx(
            tco.savings_vs_cloud_gross * 0.80
        )

    def test_cloud_provider_label_defaults_to_model(self, platform_small, hyperscaler_aws, baseline_no_spend):
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend)
        assert tco.cloud_provider_label == hyperscaler_aws.provider

    def test_cloud_provider_label_overrides_model(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """TCO comparison names the provider the spend came from, not the model."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend,
                            cloud_provider_label="AWS")
        assert tco.cloud_provider_label == "AWS"
        assert "AWS" in tco.adjusted_savings_note

    def test_cloud_from_actual_spend_flag(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """When customer has actual spend, cloud_based_on_actual_spend should be True."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        assert tco.cloud_based_on_actual_spend is True

    def test_cloud_from_actual_spend_total(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Cloud total from actual spend: 50K/mo × 36 mo = 1.8M."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        assert tco.cloud_3yr_total == pytest.approx(50_000 * 36, rel=1e-6)

    def test_gross_savings_sign_platform_wins(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """With cloud at 1.8M and Platform at 500K, gross savings must be positive."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        assert tco.savings_vs_cloud_gross > 0

    def test_gross_savings_magnitude(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Gross savings = cloud_total - platform_total."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        expected = tco.cloud_3yr_total - tco.platform_3yr_total
        assert tco.savings_vs_cloud_gross == pytest.approx(expected, rel=1e-6)

    def test_adjusted_savings_less_than_gross(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Adjusted savings (after mgmt add-back) must be < gross savings."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        assert tco.savings_vs_cloud_adjusted < tco.savings_vs_cloud_gross

    def test_no_gpu_ops_ftes_uses_25pct_buffer(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """0 FTEs → 25% mgmt buffer → adjusted = gross × 0.75."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend, gpu_ops_ftes=0)
        assert tco.savings_vs_cloud_adjusted == pytest.approx(
            tco.savings_vs_cloud_gross * 0.75, rel=1e-6
        )

    def test_3_ftes_uses_15pct_buffer(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """3+ FTEs → 15% mgmt buffer → adjusted = gross × 0.85."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend, gpu_ops_ftes=3)
        assert tco.savings_vs_cloud_adjusted == pytest.approx(
            tco.savings_vs_cloud_gross * 0.85, rel=1e-6
        )

    def test_diy_total_exceeds_platform(self, platform_small, hyperscaler_aws, baseline_no_spend):
        """DIY is always more expensive than Platform — hardware premium + engineering overhead."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_no_spend)
        assert tco.diy_3yr_total > tco.platform_3yr_total

    def test_egress_added_to_cloud_only(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Egress cost increases cloud total but not Platform total."""
        tco_no_egress = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend,
                                       egress_gb_per_day=0.0)
        tco_with_egress = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend,
                                         egress_gb_per_day=100.0, egress_cost_per_gb=0.09)
        expected_egress = 100.0 * BILLING_CONSTANTS["days_per_year"] * 3 * 0.09
        assert tco_with_egress.cloud_3yr_total == pytest.approx(
            tco_no_egress.cloud_3yr_total + expected_egress, rel=1e-4
        )
        assert tco_with_egress.platform_3yr_total == tco_no_egress.platform_3yr_total

    def test_colo_added_to_platform_and_diy(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Colo cost is added to both Platform and DIY totals, not to cloud."""
        colo = ColoInputs(monthly_rack_fee_usd=1_000, rack_count=2, cross_connect_monthly_usd=500)
        tco_no_colo = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        tco_with_colo = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend, colo=colo)

        colo_expected = (1_000 * 2 + 500) * 36  # 2500/mo × 36 mo
        assert tco_with_colo.colo_3yr == pytest.approx(colo_expected, rel=1e-6)
        assert tco_with_colo.platform_3yr_total == pytest.approx(
            tco_no_colo.platform_3yr_total + colo_expected, rel=1e-6
        )
        assert tco_with_colo.diy_3yr_total == pytest.approx(
            tco_no_colo.diy_3yr_total + colo_expected, rel=1e-6
        )
        assert tco_with_colo.cloud_3yr_total == tco_no_colo.cloud_3yr_total

    def test_payback_period_reasonable(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """With cloud >> Platform, payback must be within the 3-year term."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        assert 0 < tco.payback_months <= 36

    def test_payback_999_when_cloud_cheaper(self, platform_large, hyperscaler_aws, baseline_no_spend):
        """When GPU-rate cloud is cheaper than Platform, payback period is 999 (sentinel)."""
        # Use a very low cloud rate so cloud ends up cheaper
        cheap_cloud = HyperscalerPricing(
            provider="Test",
            gpu_hr_equivalent=0.001,
            raw_token_price_input=0.001,
            raw_token_price_output=0.001,
            fetch_timestamp="test",
        )
        tco = calculate_tco(platform_large, cheap_cloud, baseline_no_spend)
        assert tco.payback_months == pytest.approx(999.0)

    def test_cloud_price_growth_increases_cloud_total(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """Positive cloud price escalation must increase the cloud 3-yr total."""
        tco_flat = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend,
                                  cloud_price_growth_pct=0.0)
        tco_escalating = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend,
                                        cloud_price_growth_pct=0.10)
        assert tco_escalating.cloud_3yr_total > tco_flat.cloud_3yr_total

    def test_5yr_term_higher_than_3yr(self, hyperscaler_aws, baseline_with_spend):
        """A 5-year quote produces higher absolute totals than a 3-year quote at same monthly rate."""
        platform_3yr = PlatformPricingInputs(
            config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
            subscription_years=3,
            quoted_total_price=500_000,
        )
        platform_5yr = PlatformPricingInputs(
            config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
            subscription_years=5,
            quoted_total_price=800_000,
        )
        tco_3 = calculate_tco(platform_3yr, hyperscaler_aws, baseline_with_spend)
        tco_5 = calculate_tco(platform_5yr, hyperscaler_aws, baseline_with_spend)
        assert tco_5.platform_3yr_total > tco_3.platform_3yr_total
        assert tco_5.cloud_3yr_total > tco_3.cloud_3yr_total

    def test_gpu_hour_economics_positive(self, platform_small, hyperscaler_aws, baseline_with_spend):
        """GPU hour counts and $/GPU-hr values must all be positive."""
        tco = calculate_tco(platform_small, hyperscaler_aws, baseline_with_spend)
        assert tco.platform_gpu_hours_3yr > 0
        assert tco.platform_cost_per_gpu_hr > 0
        assert tco.diy_cost_per_gpu_hr > 0


# ── calculate_consumption ────────────────────────────────────────────────────────

class TestCalculateConsumption:

    @pytest.fixture
    def platform_gl(self):
        return PlatformPricingInputs(
            config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
            subscription_years=3,
        )

    @pytest.fixture
    def gl_inputs(self):
        return ConsumptionInputs(gpu_hr_rate=2.50, committed_utilization_pct=0.70)

    @pytest.fixture
    def hyperscaler(self):
        return HyperscalerPricing(
            provider="AWS Bedrock",
            gpu_hr_equivalent=10.0,
            raw_token_price_input=3.00,
            raw_token_price_output=15.00,
            fetch_timestamp="Public API rate · Jun 2026",
        )

    @pytest.fixture
    def baseline(self):
        return TCOBaseline(monthly_ai_spend_usd=0.0)

    def test_monthly_payment_formula(self, platform_gl, hyperscaler, baseline, gl_inputs):
        """monthly = gpu_count × 730 × committed_util × gpu_hr_rate."""
        gl = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs)
        expected = 4 * BILLING_CONSTANTS["hours_per_month"] * 0.70 * 2.50
        assert gl.monthly_payment == pytest.approx(expected, rel=1e-6)

    def test_tcv_equals_monthly_times_term(self, platform_gl, hyperscaler, baseline, gl_inputs):
        """TCV = monthly_payment × term_months."""
        gl = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs)
        assert gl.tcv == pytest.approx(gl.monthly_payment * 36, rel=1e-6)

    def test_tcv_with_colo_adds_colo_cost(self, platform_gl, hyperscaler, baseline, gl_inputs):
        """tcv_with_colo = tcv + colo over term."""
        colo = ColoInputs(monthly_rack_fee_usd=1_000, rack_count=1, cross_connect_monthly_usd=0)
        gl = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs, colo=colo)
        assert gl.tcv_with_colo == pytest.approx(gl.tcv + 1_000 * 36, rel=1e-6)

    def test_breakeven_in_valid_range(self, platform_gl, hyperscaler, baseline, gl_inputs):
        """Breakeven utilization must be between 0 and 1 when it exists."""
        gl = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs)
        if gl.breakeven_utilization_pct is not None:
            assert 0.0 < gl.breakeven_utilization_pct < 1.0

    def test_term_fields_consistent(self, platform_gl, hyperscaler, baseline, gl_inputs):
        """term_months == term_years × 12."""
        gl = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs)
        assert gl.term_months == gl.term_years * 12

    def test_savings_positive_when_gl_cheaper(self, platform_gl, hyperscaler, gl_inputs):
        """Consumption cheaper than cloud when customer actual spend > Consumption TCV."""
        # Monthly $10K cloud spend → $360K over 3yr.
        # Consumption at $2.50/GPU-hr × 4 GPUs × 730 hr/mo × 70% = ~$5,110/mo → ~$184K TCV.
        # Savings = $360K - $184K > 0.
        high_spend_baseline = TCOBaseline(monthly_ai_spend_usd=10_000.0)
        gl = calculate_consumption(platform_gl, hyperscaler, high_spend_baseline, gl_inputs)
        assert gl.savings_vs_cloud_gross > 0

    def test_savings_negative_when_gl_expensive(self, platform_gl, baseline):
        """With a very high GPU/hr rate, Consumption should be more expensive than cloud."""
        expensive_gl = ConsumptionInputs(gpu_hr_rate=50.0, committed_utilization_pct=0.90)
        cheap_hyperscaler = HyperscalerPricing(
            provider="Test",
            gpu_hr_equivalent=1.0,
            raw_token_price_input=0.10,
            raw_token_price_output=0.50,
            fetch_timestamp="test",
        )
        gl = calculate_consumption(platform_gl, cheap_hyperscaler, baseline, expensive_gl)
        assert gl.savings_vs_cloud_gross < 0

    def test_cloud_price_growth_increases_cloud_total(self, platform_gl, hyperscaler, baseline, gl_inputs):
        """Positive cloud price growth must increase cloud_total."""
        gl_flat = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs,
                                       cloud_price_growth_pct=0.0)
        gl_escalating = calculate_consumption(platform_gl, hyperscaler, baseline, gl_inputs,
                                             cloud_price_growth_pct=0.15)
        assert gl_escalating.cloud_total > gl_flat.cloud_total
