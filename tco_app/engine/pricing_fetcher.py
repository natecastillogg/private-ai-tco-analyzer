from .models import HyperscalerPricing
from data.constants import GPU_SPECS, CLOUD_MODEL_PRICES, CLOUD_PRICING_AS_OF

# ── MODEL-LEVEL CLOUD PRICING ─────────────────────────────────────────────────
# AWS Bedrock / Azure AI Foundry / GCP Vertex AI are marketplaces that host many
# models at very different price points (observed range: ~$0.04-$30+ per 1M
# tokens on Bedrock alone). A single flat rate per platform misrepresents
# whatever model a customer actually runs, so pricing is keyed by the specific
# model (CLOUD_MODEL_PRICES in data/constants.py) instead of by platform.
# ─────────────────────────────────────────────────────────────────────────────

_DEFAULT_MODEL = "GPT-5.5"

# Label used when no provider-tagged spend exists to name a specific cloud.
_UNNAMED_CLOUD = "Public Cloud"
_MIXED_CLOUD = "Cloud (mixed)"

# A single provider carrying at least this share of the bill still reads as that
# provider's cost; below it the estimate is genuinely split and says so.
_DOMINANT_PROVIDER_SHARE = 0.80


def cloud_provider_label(cloud_services) -> str:
    """
    Name the cloud baseline for TCO-comparison output.

    The TCO comparison is Platform vs a public cloud, so it should name the provider
    the spend actually came from (AWS/Azure/GCP) rather than the model. Token-level
    economics keeps naming the model — that comparison really is model-vs-model.

    Args:
        cloud_services: Spend Builder line items, each a dict with 'provider' and
            'monthly_usd'. Empty or None when the customer entered no actual spend.

    Returns:
        The dominant provider's name, 'Cloud (mixed)' for a genuinely split
        estimate, or 'Public Cloud' when nothing is provider-tagged.
    """
    if not cloud_services:
        return _UNNAMED_CLOUD

    by_provider = {}
    for s in cloud_services:
        prov = s.get("provider") or "Other"
        by_provider[prov] = by_provider.get(prov, 0) + s.get("monthly_usd", 0)

    # 'Other' is not a cloud name, so it can't label the comparison.
    named = {p: amt for p, amt in by_provider.items() if p != "Other" and amt > 0}
    if not named:
        return _UNNAMED_CLOUD
    if len(named) == 1:
        return next(iter(named))

    total = sum(named.values())
    top_provider, top_amt = max(named.items(), key=lambda kv: kv[1])
    if total > 0 and top_amt / total >= _DOMINANT_PROVIDER_SHARE:
        return top_provider
    return _MIXED_CLOUD


def hyperscaler_pricing_for_model(
    model_name: str,
    output_token_pct: float = 0.50,
    gpu_type: str = "RTX Pro 6000 Blackwell",
) -> HyperscalerPricing:
    """
    Build a GPU-hour-equivalent cloud comparison rate for a specific public model.

    Args:
        model_name        : Key into CLOUD_MODEL_PRICES (e.g. 'Claude Sonnet 5', 'GPT-5.5')
        output_token_pct  : Fraction of tokens that are output, from the actual
                             workload mix — drives the input/output blend.
        gpu_type           : GPU type for throughput normalization

    Returns:
        HyperscalerPricing with provider set to the model name.
    """
    if model_name not in CLOUD_MODEL_PRICES:
        model_name = _DEFAULT_MODEL

    m = CLOUD_MODEL_PRICES[model_name]
    return _normalize_to_gpu_hr(
        provider=model_name,
        input_price=m["input"],
        output_price=m["output"],
        output_token_pct=output_token_pct,
        gpu_type=gpu_type,
    )


def _normalize_to_gpu_hr(
    provider: str,
    input_price: float,
    output_price: float,
    output_token_pct: float,
    gpu_type: str,
) -> HyperscalerPricing:
    """
    Normalize token pricing to a GPU-hour equivalent for cost comparison.

    Formula:
      blended_per_million  = input_price * (1 - output_token_pct) + output_price * output_token_pct
      tokens_per_hour      = gpu_tokens_per_sec × 3600
      gpu_hr_equivalent    = (tokens_per_hour × blended_per_million) / 1_000_000

    The rate is the straight normalization of the published token price. No
    overhead uplift is applied.
    """
    gpu_spec = GPU_SPECS.get(gpu_type, GPU_SPECS["RTX Pro 6000 Blackwell"])
    tokens_per_sec = gpu_spec["tokens_per_sec_inference"]

    blended_per_million = input_price * (1 - output_token_pct) + output_price * output_token_pct
    tokens_per_hour = tokens_per_sec * 3600
    gpu_hr_equivalent = (tokens_per_hour * blended_per_million) / 1_000_000

    return HyperscalerPricing(
        provider=provider,
        gpu_hr_equivalent=gpu_hr_equivalent,
        raw_token_price_input=input_price,
        raw_token_price_output=output_price,
        fetch_timestamp=f"Public API rate · {CLOUD_PRICING_AS_OF}",
    )
