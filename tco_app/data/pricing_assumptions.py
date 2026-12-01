"""
pricing_assumptions.py — the single home for every pricing / cost-model assumption.

╔══════════════════════════════════════════════════════════════════════════════╗
║  ALL VALUES IN THIS FILE ARE ILLUSTRATIVE.                                   ║
║  They are not quotes, not vendor commitments, and not advice. Replace them   ║
║  with your own figures before drawing any conclusion from the output.        ║
╚══════════════════════════════════════════════════════════════════════════════╝

Provenance legend used in comments below:
  SYNTHETIC — chosen for demonstration; no external source.
  PUBLIC    — vendor list price / public convention, with the URL to re-check.
              Public prices change often; the cloud rate card below was recorded
              from public pricing pages (author-attested) and is dated by
              CLOUD_PRICING_AS_OF. Re-verify before use.
"""

# ── COST-MODEL ASSUMPTIONS (SYNTHETIC) ─────────────────────────────────────────
ASSUMPTIONS = {
    # Quote decomposition (informational split of a single all-in quote)
    "hardware_share_of_quote": 0.70,
    "software_share_of_quote": 0.20,

    # Lifecycle ratios
    "hardware_residual_value_pct": 15,          # residual value at end of term
    "support_pct_of_hardware_annual": 12,       # annual support as % of hardware
    "reserved_cloud_discount_pct": 40,          # discount applied to on-demand cloud rates

    # Management-overhead haircut on gross savings, by dedicated GPU-ops FTE count
    "mgmt_buffer_pct_no_ftes": 0.25,
    "mgmt_buffer_pct_1_to_2_ftes": 0.20,
    "mgmt_buffer_pct_3plus_ftes": 0.15,

    # Cloud usage model when no actual spend is entered
    "cloud_utilization_pct": 0.70,

    # DIY comparison
    "diy_hardware_premium_over_platform": 0.30,  # DIY hardware costs 30% more to source
    "diy_engineering_by_tier": {                 # integration / engineering, USD
        "developer": 200000,
        "small":     350000,
        "medium":    500000,
        "large":     800000,
    },
    "diy_engineering_default": 350000,
    "diy_software_disaggregated_annual": 120000,  # open-stack licensing, USD / yr
    "diy_platform_mgmt_3yr_constant": 900000,     # IT / network / software mgmt, USD per 3 yrs

    # Reference savings ranges used only for a sanity-check note (percent)
    "reference_cloud_savings_pct": {"developer": 50, "small": 50, "medium": 55, "large": 60},
    "reference_cloud_savings_default": 55,
    "reference_diy_savings_pct": {"developer": 45, "small": 45, "medium": 45, "large": 45},
    "reference_diy_savings_default": 45,
    "reference_tolerance_pp": 15,                # flag deviations larger than this

    "source": "Illustrative assumptions (synthetic) — see header of pricing_assumptions.py",
}

# ── POWER & FACILITY (SYNTHETIC defaults; user can override in the UI) ─────────
POWER_CONSTANTS = {
    "avg_enterprise_kwh_usd": 0.12,
    "pue": 1.4,
}

# ── BILLING & TIME CONVENTIONS ─────────────────────────────────────────────────
# 730 = 365 × 24 / 12 — the common cloud billing convention (PUBLIC; e.g. AWS pricing pages).
BILLING_CONSTANTS = {
    "hours_per_month": 730,
    "hours_per_year": 8760,
    "days_per_year": 365,
    "business_days_per_year": 250,    # SYNTHETIC: cloud GPUs assumed active on business days
    "cloud_active_hours_per_day": 8,  # SYNTHETIC: business hours
}

# ── WORKLOAD OUTPUT TOKEN RATIOS (SYNTHETIC) ───────────────────────────────────
# Fraction of tokens that are OUTPUT (cloud APIs price output several times input).
WORKLOAD_OUTPUT_PCT = {
    "chatbot":       0.75,
    "codegen":       0.65,
    "agentic":       0.50,   # each step's output becomes the next step's input → ~1:1
    "customer_chat": 0.60,
}

# ── PROMPT-CACHE PRICING METADATA ──────────────────────────────────────────────
# cache_read_mult / cache_write_mult: fraction of full input price (PUBLIC schemes, vendor
# pricing pages; verify). ttft_hit_ms is SYNTHETIC.
CLOUD_CACHE_PRICING = {
    "Anthropic": {"cache_read_mult": 0.10, "cache_write_mult": 1.25, "ttft_hit_ms": 80},
    "OpenAI":    {"cache_read_mult": 0.50, "cache_write_mult": 1.00, "ttft_hit_ms": 100},
    "Google":    {"cache_read_mult": 0.25, "cache_write_mult": 1.00, "ttft_hit_ms": 60},
    "xAI":       {"cache_read_mult": 1.00, "cache_write_mult": 1.00, "ttft_hit_ms": 200},
    "DeepSeek":  {"cache_read_mult": 0.05, "cache_write_mult": 1.00, "ttft_hit_ms": 300},
}

CLOUD_PRICING_AS_OF = "Jul 2026"

# ── CLOUD MODEL TOKEN PRICES ───────────────────────────────────────────────────
# input / output: USD per 1M tokens, PUBLIC list prices recorded from vendor pricing pages
# (author-attested; re-verify before use):
#   Anthropic  https://www.anthropic.com/pricing
#   OpenAI     https://openai.com/api/pricing/
#   Google     https://ai.google.dev/gemini-api/docs/pricing
#   xAI        https://docs.x.ai/docs/models
#   DeepSeek   https://api-docs.deepseek.com/quick_start/pricing
# ttft_ms, tok_per_sec_per_user, quality_tier (1–5), context_window_k are SYNTHETIC
# placeholders for the demo — not measured benchmarks.
CLOUD_MODEL_PRICES = {
    # ── Anthropic ──────────────────────────────────────────────────────────────
    "Claude Opus 4.8":   {"input":  5.00, "output":  25.00, "provider": "Anthropic", "ttft_ms":  800, "tok_per_sec_per_user":  60, "quality_tier": 5.0, "context_window_k": 200},
    "Claude Opus 4.7":   {"input":  5.00, "output":  25.00, "provider": "Anthropic", "ttft_ms":  820, "tok_per_sec_per_user":  58, "quality_tier": 4.8, "context_window_k": 200},
    "Claude Opus 4.6":   {"input":  5.00, "output":  25.00, "provider": "Anthropic", "ttft_ms":  850, "tok_per_sec_per_user":  55, "quality_tier": 4.6, "context_window_k": 200},
    "Claude Sonnet 5":   {"input":  3.00, "output":  15.00, "provider": "Anthropic", "ttft_ms":  380, "tok_per_sec_per_user":  95, "quality_tier": 4.5, "context_window_k": 300},
    "Claude Fable 5":    {"input": 10.00, "output":  50.00, "provider": "Anthropic", "ttft_ms":  300, "tok_per_sec_per_user": 110, "quality_tier": 4.0, "context_window_k": 200},
    # ── OpenAI ────────────────────────────────────────────────────────────────
    "GPT-5.5":           {"input":  5.00, "output":  30.00, "provider": "OpenAI",    "ttft_ms":  700, "tok_per_sec_per_user":  70, "quality_tier": 5.0, "context_window_k": 256},
    "GPT 5.5 Pro":       {"input": 30.00, "output": 180.00, "provider": "OpenAI",    "ttft_ms":  900, "tok_per_sec_per_user":  50, "quality_tier": 5.0, "context_window_k": 256},
    "GPT-5.6 Sol":       {"input":  5.00, "output":  30.00, "provider": "OpenAI",    "ttft_ms":  680, "tok_per_sec_per_user":  75, "quality_tier": 5.0, "context_window_k": 300},
    "GPT-5.6 Terra":     {"input":  2.50, "output":  15.00, "provider": "OpenAI",    "ttft_ms":  400, "tok_per_sec_per_user": 100, "quality_tier": 4.5, "context_window_k": 300},
    "GPT-5.6 Luna":      {"input":  1.00, "output":   6.00, "provider": "OpenAI",    "ttft_ms":  120, "tok_per_sec_per_user": 220, "quality_tier": 3.0, "context_window_k": 128},
    # ── Google ────────────────────────────────────────────────────────────────
    "Gemini 3.5 Pro":    {"input":  2.00, "output":  12.00, "provider": "Google",    "ttft_ms":  480, "tok_per_sec_per_user": 100, "quality_tier": 5.0, "context_window_k": 2000},
    "Gemini 3.5 Flash":  {"input":  1.50, "output":   9.00, "provider": "Google",    "ttft_ms":   85, "tok_per_sec_per_user": 300, "quality_tier": 3.0, "context_window_k": 1000},
    # ── xAI ───────────────────────────────────────────────────────────────────
    "Grok 4.5":          {"input":  2.00, "output":   6.00, "provider": "xAI",       "ttft_ms":  420, "tok_per_sec_per_user": 105, "quality_tier": 5.0, "context_window_k": 256},
    # ── DeepSeek ──────────────────────────────────────────────────────────────
    "DeepSeek V4":       {"input":  0.27, "output":   1.10, "provider": "DeepSeek",  "ttft_ms": 1400, "tok_per_sec_per_user":  55, "quality_tier": 4.0, "context_window_k": 128},
    "DeepSeek V4 Flash": {"input":  0.07, "output":   0.28, "provider": "DeepSeek",  "ttft_ms":  500, "tok_per_sec_per_user": 130, "quality_tier": 3.0, "context_window_k":  64},
}

# ── MANAGED CODEGEN TOOL SEAT COSTS (USD/seat/month, vendor list prices — PUBLIC, verify) ──
CODEGEN_TOOLS = {
    "None — not using managed tools": 0,
    "GitHub Copilot":                19,
    "Cursor Pro":                    20,
    "Amazon Q Developer":            19,
    "Claude Code (Max plan)":       100,
}
