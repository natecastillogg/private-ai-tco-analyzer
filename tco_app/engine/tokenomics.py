import math
from .models import PlatformPricingInputs, HyperscalerPricing, TokenomicsResult
from data.constants import PLATFORM_CONFIGS, GPU_SPECS, CLOUD_CACHE_PRICING, BILLING_CONSTANTS

_CONTEXT_BASELINE_K = 4.0  # 4K tokens = baseline (simple Q&A), multiplier = 1.0


def _context_multiplier(context_k: float) -> float:
    """Logarithmic intelligence gain from context size.
    Each doubling of a large context adds ~1.0; the +1 floor keeps small windows above zero.
    4K→2.0, 8K→2.6, 32K→4.2, 128K→6.0, 512K→8.0
    """
    return 1.0 + math.log2(1.0 + max(context_k, 0.001) / _CONTEXT_BASELINE_K)


def calculate_tokenomics(
    platform: PlatformPricingInputs,
    hyperscaler: HyperscalerPricing,
    gpu_utilization_pct: float,
    output_token_pct: float,
    throughput_multiplier: float = 1.0,
    concurrent_users: int = 50,
    cloud_model_meta: dict | None = None,
    platform_quality_tier: float = 4.0,
    avg_context_tokens: int = 8000,
    platform_context_window_k: int = 128,
    kv_cache_hit_rate: float = 0.0,
) -> TokenomicsResult:
    """
    cloud_model_meta      : entry from CLOUD_MODEL_PRICES (ttft_ms, tok_per_sec_per_user, quality_tier, context_window_k).
    platform_quality_tier     : quality tier (1–5) of the primary OSS model on Platform.
    concurrent_users      : assumed simultaneous users — drives per-user throughput.
    avg_context_tokens    : customer's actual average context per request on cloud APIs.
                            Cloud users truncate context to control cost; Platform users don't have to.
    platform_context_window_k : max context window of the primary Platform model (K tokens).
                            Platform uses this fully at $0 marginal cost.
    """
    cfg = PLATFORM_CONFIGS[platform.config_name]
    gpu_spec = GPU_SPECS[cfg["gpu_type"]]

    # System max throughput scaled by precision (FP8/INT4 multiply baseline TPS)
    total_tps = gpu_spec["tokens_per_sec_inference"] * cfg["gpu_count"] * throughput_multiplier

    # Tokens generated at assumed utilization (24/7) over subscription term
    tokens_per_day = total_tps * 86400 * gpu_utilization_pct
    subscription_years = platform.subscription_years
    tokens_over_term = tokens_per_day * BILLING_CONSTANTS["days_per_year"] * subscription_years

    # Platform: amortized cost per 1M tokens from actual quote
    platform_cost_per_1m = (
        (platform.quoted_total_price / tokens_over_term) * 1_000_000
        if tokens_over_term > 0 else 0.0
    )

    # Cloud: blended input/output price per 1M tokens
    input_pct = 1.0 - output_token_pct
    cloud_cost_per_1m = (
        hyperscaler.raw_token_price_input * input_pct
        + hyperscaler.raw_token_price_output * output_token_pct
    )

    savings_per_1m = cloud_cost_per_1m - platform_cost_per_1m
    savings_pct = (savings_per_1m / cloud_cost_per_1m * 100) if cloud_cost_per_1m > 0 else 0.0

    # Utilization sensitivity: Platform cost/1M at 50%, 70%, 90%
    def _cost_at_util(util: float) -> float:
        t = total_tps * 86400 * util * BILLING_CONSTANTS["days_per_year"] * subscription_years
        return (platform.quoted_total_price / t) * 1_000_000 if t > 0 else 0.0

    # Break-even: utilization where Platform cost/1M == cloud cost/1M
    denominator = cloud_cost_per_1m * total_tps * 86400 * BILLING_CONSTANTS["days_per_year"] * subscription_years / 1_000_000
    raw_breakeven = platform.quoted_total_price / denominator if denominator > 0 else None
    breakeven = (
        min(raw_breakeven, 1.0) if raw_breakeven is not None and raw_breakeven > 0 else None
    )

    # ── Token delivery metrics ─────────────────────────────────────────────────
    platform_ttft_ms = float(gpu_spec.get("ttft_ms_local", 80))
    cloud_ttft_ms = float((cloud_model_meta or {}).get("ttft_ms", 400))
    cloud_tok_per_sec_per_user = float((cloud_model_meta or {}).get("tok_per_sec_per_user", 90))
    cloud_quality = float((cloud_model_meta or {}).get("quality_tier", 4.0))

    # Platform tokens/user/sec: system throughput distributed across concurrent users
    safe_users = max(1, concurrent_users)
    platform_tok_per_user = (total_tps * gpu_utilization_pct) / safe_users

    # ── Cost per token ────────────────────────────────────────────────────────
    platform_cost_per_token = platform_cost_per_1m / 1_000_000
    max_tokens_over_term = total_tps * 86400 * BILLING_CONSTANTS["days_per_year"] * subscription_years  # 100% utilization
    platform_cost_per_token_max_gpu = (
        platform.quoted_total_price / max_tokens_over_term if max_tokens_over_term > 0 else 0.0
    )
    cloud_cost_per_token = cloud_cost_per_1m / 1_000_000

    # ── KV cache ──────────────────────────────────────────────────────────────
    # Prefill fraction: fraction of total compute that is prefill (vs decode).
    # Approximated from context vs output token ratio.
    avg_output_tokens = max(avg_context_tokens * output_token_pct / max(1.0 - output_token_pct, 0.01), 1)
    prefill_fraction = avg_context_tokens / (avg_context_tokens + avg_output_tokens)
    prefill_fraction = max(0.0, min(prefill_fraction, 0.95))

    # Platform: cache hit TTFT ≈ 15ms (GPU decode start only, no network)
    _platform_ttft_hit = 15.0
    platform_effective_ttft = (
        kv_cache_hit_rate * _platform_ttft_hit
        + (1.0 - kv_cache_hit_rate) * platform_ttft_ms
    )
    # Throughput multiplier: cache hits skip prefill → GPU freed for decode
    # tps_mult = 1 / (1 − hit_rate × prefill_fraction)
    _denom = 1.0 - kv_cache_hit_rate * prefill_fraction
    cache_tps_mult = 1.0 / _denom if _denom > 0 else 1.0

    # Cloud: cache hit still has network RTT; look up provider-specific hit TTFT
    _provider = (cloud_model_meta or {}).get("provider", "OpenAI")
    _cache_meta = CLOUD_CACHE_PRICING.get(_provider, CLOUD_CACHE_PRICING["OpenAI"])
    _cloud_ttft_hit = float(_cache_meta["ttft_hit_ms"])
    cloud_effective_ttft = (
        kv_cache_hit_rate * _cloud_ttft_hit
        + (1.0 - kv_cache_hit_rate) * cloud_ttft_ms
    )

    # Cloud blended input price with prompt-caching discount
    _cache_read_mult = float(_cache_meta["cache_read_mult"])
    _cache_read_price = hyperscaler.raw_token_price_input * _cache_read_mult
    cloud_blended_input = (
        kv_cache_hit_rate * _cache_read_price
        + (1.0 - kv_cache_hit_rate) * hyperscaler.raw_token_price_input
    )
    cloud_cache_savings = hyperscaler.raw_token_price_input - cloud_blended_input

    # ── Context intelligence ───────────────────────────────────────────────────
    # More context = better grounded, more accurate outputs = higher token intelligence.
    # Cloud: each input token costs money → customers truncate context to save cost.
    # Platform: $0 marginal context cost → always use the full model context window.
    cloud_context_window_k = float((cloud_model_meta or {}).get("context_window_k", 128))
    # Platform uses its full context window; cloud user uses only what they can afford
    platform_ctx_mult = _context_multiplier(float(platform_context_window_k))
    cloud_effective_context_k = avg_context_tokens / 1000.0
    cloud_ctx_mult = _context_multiplier(cloud_effective_context_k)
    # Cost of sending avg_context_tokens on the cloud API (input tokens only)
    cloud_context_cost_per_req = (avg_context_tokens / 1_000_000) * hyperscaler.raw_token_price_input

    # ── Intelligence per dollar ────────────────────────────────────────────────
    # Four dimensions: capability (quality_tier), context (ctx_mult),
    # cost (cost_per_1m), responsiveness (ttft_ms).
    # Formula: quality × context_mult × (1M / cost_per_1m) × (100 / ttft_ms)
    # Platform: uses full context (higher mult); cloud: uses cost-limited context (lower mult).
    def _ipd(quality: float, ctx_mult: float, cost_per_1m: float, effective_ttft: float) -> float:
        if cost_per_1m <= 0 or effective_ttft <= 0:
            return 0.0
        return quality * ctx_mult * (1_000_000 / cost_per_1m) * (100.0 / effective_ttft)

    # Use cache-adjusted effective TTFT — cache hits lower latency → higher intelligence score
    platform_ipd = _ipd(platform_quality_tier, platform_ctx_mult, max(platform_cost_per_1m, 0.001), platform_effective_ttft)
    cloud_ipd = _ipd(cloud_quality, cloud_ctx_mult, cloud_cost_per_1m, cloud_effective_ttft)

    # ── Power & efficiency ─────────────────────────────────────────────────────
    total_tflops_fp8 = gpu_spec.get("tflops_fp8", 0) * cfg["gpu_count"] * throughput_multiplier
    system_tdp_kw = gpu_spec["tdp_w"] * cfg["gpu_count"] / 1000.0
    tflops_per_kw = total_tflops_fp8 / system_tdp_kw if system_tdp_kw > 0 else 0.0

    return TokenomicsResult(
        gpu_utilization_pct=gpu_utilization_pct,
        total_tokens_per_sec=total_tps,
        tokens_per_day=tokens_per_day,
        tokens_3yr=tokens_over_term,
        platform_cost_per_1m_tokens=platform_cost_per_1m,
        cloud_cost_per_1m_tokens=cloud_cost_per_1m,
        cloud_input_price_per_1m=hyperscaler.raw_token_price_input,
        cloud_output_price_per_1m=hyperscaler.raw_token_price_output,
        savings_per_1m_tokens=savings_per_1m,
        savings_pct=savings_pct,
        platform_cost_at_50pct_util=_cost_at_util(0.50),
        platform_cost_at_70pct_util=_cost_at_util(0.70),
        platform_cost_at_90pct_util=_cost_at_util(0.90),
        breakeven_utilization_pct=breakeven,
        provider=hyperscaler.provider,
        output_token_pct=output_token_pct,
        # Token delivery
        platform_ttft_ms=platform_ttft_ms,
        cloud_ttft_ms=cloud_ttft_ms,
        platform_tok_per_user_per_sec=platform_tok_per_user,
        cloud_tok_per_user_per_sec=cloud_tok_per_sec_per_user,
        concurrent_users=concurrent_users,
        # Intelligence (context-adjusted)
        platform_quality_tier=platform_quality_tier,
        cloud_quality_tier=cloud_quality,
        platform_intelligence_per_dollar=platform_ipd,
        cloud_intelligence_per_dollar=cloud_ipd,
        # Context
        avg_context_tokens=avg_context_tokens,
        platform_context_window_k=platform_context_window_k,
        cloud_context_window_k=int(cloud_context_window_k),
        platform_context_multiplier=platform_ctx_mult,
        cloud_context_multiplier=cloud_ctx_mult,
        cloud_context_cost_per_req=cloud_context_cost_per_req,
        # Cost per token
        platform_cost_per_token=platform_cost_per_token,
        platform_cost_per_token_max_gpu=platform_cost_per_token_max_gpu,
        cloud_cost_per_token=cloud_cost_per_token,
        # KV cache
        kv_cache_hit_rate=kv_cache_hit_rate,
        platform_effective_ttft_ms=platform_effective_ttft,
        cloud_effective_ttft_ms=cloud_effective_ttft,
        platform_cache_tps_multiplier=cache_tps_mult,
        cloud_blended_input_price_per_1m=cloud_blended_input,
        cloud_cache_savings_per_1m=cloud_cache_savings,
        # Power & efficiency
        platform_tflops_fp8=total_tflops_fp8,
        platform_system_tdp_kw=system_tdp_kw,
        platform_tflops_per_kw=tflops_per_kw,
    )
