"""
Unit tests for engine/tokenomics.py — calculate_tokenomics.

Validates cost-per-token math, utilization sensitivity, breakeven logic,
KV cache blending, and context intelligence multipliers.
"""

import math
import pytest
from engine.tokenomics import calculate_tokenomics, _context_multiplier
from engine.models import PlatformPricingInputs, HyperscalerPricing
from data.constants import BILLING_CONSTANTS


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture
def platform_small_3yr():
    return PlatformPricingInputs(
        config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
        subscription_years=3,
        quoted_total_price=500_000,
    )


@pytest.fixture
def platform_small_5yr():
    return PlatformPricingInputs(
        config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
        subscription_years=5,
        quoted_total_price=800_000,
    )


@pytest.fixture
def hyperscaler():
    return HyperscalerPricing(
        provider="AWS Bedrock",
        gpu_hr_equivalent=10.0,
        raw_token_price_input=3.00,
        raw_token_price_output=15.00,
        fetch_timestamp="Public API rate · Jun 2026",
    )


# ── _context_multiplier ────────────────────────────────────────────────────────

class TestContextMultiplier:

    def test_4k_is_baseline(self):
        """4K context = baseline multiplier of 1.0 + log2(1 + 1) = 2.0."""
        assert _context_multiplier(4.0) == pytest.approx(1.0 + math.log2(2.0), rel=1e-6)

    def test_larger_context_higher_multiplier(self):
        assert _context_multiplier(128.0) > _context_multiplier(8.0)

    def test_zero_context_does_not_raise(self):
        """Edge case: zero context is clamped to a small positive value."""
        result = _context_multiplier(0.0)
        assert result > 0

    def test_monotonically_increasing(self):
        values = [_context_multiplier(k) for k in [4, 8, 32, 64, 128, 256]]
        assert all(values[i] < values[i + 1] for i in range(len(values) - 1))


# ── calculate_tokenomics: core cost math ──────────────────────────────────────

class TestCalculateTokenomics:

    def test_platform_cost_per_1m_positive(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        assert tok.platform_cost_per_1m_tokens > 0

    def test_cloud_cost_per_1m_blended_correctly(self, platform_small_3yr, hyperscaler):
        """Cloud cost = input × (1 - out_pct) + output × out_pct."""
        out_pct = 0.60
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=out_pct)
        expected = 3.00 * 0.40 + 15.00 * 0.60
        assert tok.cloud_cost_per_1m_tokens == pytest.approx(expected, rel=1e-6)

    def test_savings_per_1m_equals_cloud_minus_platform(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        assert tok.savings_per_1m_tokens == pytest.approx(
            tok.cloud_cost_per_1m_tokens - tok.platform_cost_per_1m_tokens, rel=1e-6
        )

    def test_higher_utilization_lower_platform_cost(self, platform_small_3yr, hyperscaler):
        """More utilization → more tokens generated → lower amortized cost per token."""
        tok_50 = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                       gpu_utilization_pct=0.50, output_token_pct=0.50)
        tok_90 = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                       gpu_utilization_pct=0.90, output_token_pct=0.50)
        assert tok_90.platform_cost_per_1m_tokens < tok_50.platform_cost_per_1m_tokens

    def test_utilization_sensitivity_ordering(self, platform_small_3yr, hyperscaler):
        """50% util cost > 70% util cost > 90% util cost."""
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        assert tok.platform_cost_at_50pct_util > tok.platform_cost_at_70pct_util > tok.platform_cost_at_90pct_util

    def test_cost_at_70pct_matches_main_result(self, platform_small_3yr, hyperscaler):
        """platform_cost_at_70pct_util should match platform_cost_per_1m_tokens when util=0.70."""
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        assert tok.platform_cost_at_70pct_util == pytest.approx(tok.platform_cost_per_1m_tokens, rel=1e-6)

    def test_tokens_per_day_scales_with_utilization(self, platform_small_3yr, hyperscaler):
        tok_50 = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                       gpu_utilization_pct=0.50, output_token_pct=0.50)
        tok_90 = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                       gpu_utilization_pct=0.90, output_token_pct=0.50)
        assert tok_90.tokens_per_day == pytest.approx(tok_50.tokens_per_day * (0.90 / 0.50), rel=1e-6)

    def test_5yr_term_lower_cost_per_token(self, platform_small_3yr, platform_small_5yr, hyperscaler):
        """A 5-year quote (more tokens generated) should have lower cost/1M than 3-year
        if the per-year amortized price is roughly similar."""
        tok_3 = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                      gpu_utilization_pct=0.70, output_token_pct=0.50)
        tok_5 = calculate_tokenomics(platform_small_5yr, hyperscaler,
                                      gpu_utilization_pct=0.70, output_token_pct=0.50)
        # 5yr tokens = 5/3 × 3yr tokens; 5yr quote = 800K vs 500K
        # 800K/5yr < 500K/3yr on annual basis → 5yr should be cheaper per token
        assert tok_5.platform_cost_per_1m_tokens < tok_3.platform_cost_per_1m_tokens


# ── Breakeven ─────────────────────────────────────────────────────────────────

class TestBreakeven:

    def test_breakeven_in_0_to_1_range(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        if tok.breakeven_utilization_pct is not None:
            assert 0.0 < tok.breakeven_utilization_pct <= 1.0

    def test_no_breakeven_when_platform_always_cheaper(self, hyperscaler):
        """With a very cheap quote and expensive cloud, Platform wins at all utilizations → no breakeven above 0."""
        very_cheap_platform = PlatformPricingInputs(
            config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
            subscription_years=3,
            quoted_total_price=10_000,  # extremely cheap
        )
        tok = calculate_tokenomics(very_cheap_platform, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        # breakeven should be very low (essentially unreachable in practice)
        if tok.breakeven_utilization_pct is not None:
            assert tok.breakeven_utilization_pct < 0.05


# ── KV cache ──────────────────────────────────────────────────────────────────

class TestKVCache:

    def test_zero_cache_hit_rate_no_change(self, platform_small_3yr, hyperscaler):
        """With 0% cache hits, effective TTFT = base TTFT and blended input = full price."""
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50,
                                    kv_cache_hit_rate=0.0)
        assert tok.platform_effective_ttft_ms == pytest.approx(tok.platform_ttft_ms, rel=1e-6)
        assert tok.cloud_blended_input_price_per_1m == pytest.approx(
            hyperscaler.raw_token_price_input, rel=1e-6
        )

    def test_cache_hits_reduce_effective_ttft(self, platform_small_3yr, hyperscaler):
        """Cache hits (15ms Platform hit) should lower effective Platform TTFT."""
        tok_no_cache = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                             gpu_utilization_pct=0.70, output_token_pct=0.50,
                                             kv_cache_hit_rate=0.0)
        tok_cached = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                           gpu_utilization_pct=0.70, output_token_pct=0.50,
                                           kv_cache_hit_rate=0.50)
        assert tok_cached.platform_effective_ttft_ms < tok_no_cache.platform_effective_ttft_ms

    def test_cache_hits_reduce_cloud_blended_input_price(self, platform_small_3yr, hyperscaler):
        """Prompt caching discount: blended input price < full input price when hit_rate > 0."""
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50,
                                    kv_cache_hit_rate=0.50)
        assert tok.cloud_blended_input_price_per_1m < hyperscaler.raw_token_price_input

    def test_cache_tps_multiplier_gte_1(self, platform_small_3yr, hyperscaler):
        """Cache hits free GPU cycles → throughput multiplier must be ≥ 1."""
        for hit_rate in [0.0, 0.3, 0.7, 0.9]:
            tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                        gpu_utilization_pct=0.70, output_token_pct=0.50,
                                        kv_cache_hit_rate=hit_rate)
            assert tok.platform_cache_tps_multiplier >= 1.0


# ── Power & efficiency ─────────────────────────────────────────────────────────

class TestPowerEfficiency:

    def test_tflops_fp8_positive(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        assert tok.platform_tflops_fp8 > 0

    def test_tflops_per_kw_positive(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler,
                                    gpu_utilization_pct=0.70, output_token_pct=0.50)
        assert tok.platform_tflops_per_kw > 0

    def test_larger_config_higher_tflops(self, hyperscaler):
        """Larger GPU config → more TFLOPS."""
        platform_small = PlatformPricingInputs(
            config_name="Small Gen2 – 1 Node (4x RTX Pro 6000)",
            subscription_years=3,
            quoted_total_price=500_000,
        )
        platform_large = PlatformPricingInputs(
            config_name="Large Gen2 RTX (16x RTX Pro 6000)",
            subscription_years=3,
            quoted_total_price=1_500_000,
        )
        tok_small = calculate_tokenomics(platform_small, hyperscaler, 0.70, 0.50)
        tok_large = calculate_tokenomics(platform_large, hyperscaler, 0.70, 0.50)
        assert tok_large.platform_tflops_fp8 > tok_small.platform_tflops_fp8


# ── Intelligence per dollar ────────────────────────────────────────────────────

class TestIntelligencePerDollar:

    def test_platform_ipd_positive(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler, 0.70, 0.50)
        assert tok.platform_intelligence_per_dollar > 0

    def test_cloud_ipd_positive(self, platform_small_3yr, hyperscaler):
        tok = calculate_tokenomics(platform_small_3yr, hyperscaler, 0.70, 0.50)
        assert tok.cloud_intelligence_per_dollar > 0

    def test_higher_quality_tier_higher_ipd(self, platform_small_3yr, hyperscaler):
        """A higher quality tier should produce a proportionally higher IPD."""
        tok_low = calculate_tokenomics(platform_small_3yr, hyperscaler, 0.70, 0.50,
                                        platform_quality_tier=2.0)
        tok_high = calculate_tokenomics(platform_small_3yr, hyperscaler, 0.70, 0.50,
                                         platform_quality_tier=4.0)
        assert tok_high.platform_intelligence_per_dollar > tok_low.platform_intelligence_per_dollar
