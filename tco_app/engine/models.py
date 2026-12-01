
from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from datetime import datetime


class PlatformPricingInputs(BaseModel):
    """Private AI Platform pricing from quote"""
    config_name: str = Field(
        ...,
        description="T-shirt configuration name (must match PLATFORM_CONFIGS key)"
    )
    subscription_years: int = Field(
        ...,
        description="Subscription term: 3 or 5 years",
        ge=3,
        le=5
    )
    quoted_total_price: float = Field(
        default=0.0,
        ge=0,
        description=(
            "Total Private AI Platform quote (USD) for the selected term."
            "0.0 in Consumption mode (TCV is derived from GPU/hr rate instead)."
        ),
    )
    annual_software_cost: float = Field(
        default=0.0,
        ge=0,
        description="Annual software/support cost (if broken out separately; most customers include in total quote)"
    )
    expansion_rack_cost: float = Field(
        default=0.0,
        ge=0,
        description="Sum of all expansion rack quotes including nodes, rack, PDUs, licensing, and support"
    )
    expansion_gpu_count: int = Field(
        default=0,
        ge=0,
        description="Total additional GPUs from all enabled expansion racks (final build-out state)"
    )
    expansion_gpu_hours: float = Field(
        default=0.0,
        ge=0,
        description="Timing-adjusted GPU-hours from expansion racks over subscription term; accounts for when each rack is added"
    )
    notes: str = Field(
        default="",
        description="User notes"
    )


class HyperscalerPricing(BaseModel):
    """GPU-hour rate derived from a public model's token pricing (static rate card, no live fetch)"""
    provider: str = Field(
        ...,
        description="Comparison label — the specific public model this rate is derived from (e.g. 'Claude Sonnet 5')"
    )
    gpu_hr_equivalent: float = Field(
        gt=0,
        description="GPU-hour cost normalized from token pricing"
    )
    raw_token_price_input: float = Field(
        gt=0,
        description="Raw input token price per million tokens"
    )
    raw_token_price_output: float = Field(
        gt=0,
        description="Raw output token price per million tokens"
    )
    fetch_timestamp: str = Field(
        ...,
        description="Human-readable label for how fresh the rate card is (e.g. 'Public API rate · Jul 2026')"
    )



class ColoInputs(BaseModel):
    """Optional colocation facility cost inputs"""
    monthly_rack_fee_usd: float = Field(
        default=0.0,
        ge=0,
        description="Monthly fee per rack at colo facility (USD). Includes power, cooling, and space."
    )
    rack_count: int = Field(
        default=0,
        ge=0,
        description="Number of racks in colo facility"
    )
    cross_connect_monthly_usd: float = Field(
        default=0.0,
        ge=0,
        description="Monthly cross-connect / private circuit fee (USD)"
    )



class ConsumptionInputs(BaseModel):
    """Consumption Platform consumption pricing inputs"""
    gpu_hr_rate: float = Field(
        gt=0,
        description="Consumption GPU/hr rate from vendor quote (USD)"
    )
    committed_utilization_pct: float = Field(
        ge=0.1,
        le=1.0,
        description="Contracted utilization rate (e.g., 0.50, 0.60, 0.70). Sets the monthly bill."
    )


class ConsumptionResult(BaseModel):
    """Consumption consumption pricing analysis output"""
    gpu_hr_rate: float = Field(..., description="Consumption GPU/hr rate from quote")
    committed_utilization_pct: float = Field(..., description="Contracted utilization rate (0–1)")
    gpu_count: int = Field(..., description="GPU count from selected Platform config")
    monthly_payment: float = Field(..., description="Monthly payment at committed utilization (USD)")
    tcv: float = Field(..., description="Total contract value over term (USD)")
    colo_total: float = Field(default=0.0, description="Total colocation cost over term (USD)")
    tcv_with_colo: float = Field(..., description="TCV including colocation costs (USD)")
    cloud_total: float = Field(..., description="Equivalent cloud cost over term for comparison")
    cloud_egress_total: float = Field(default=0.0, description="Cloud egress cost over term")
    savings_vs_cloud_gross: float = Field(..., description="Gross savings vs cloud (TCV vs cloud total)")
    savings_vs_cloud_pct: float = Field(..., description="Gross savings % vs cloud")
    breakeven_utilization_pct: Optional[float] = Field(
        default=None,
        description="Utilization % at which Consumption monthly payment = cloud monthly cost. Below this, cloud is cheaper."
    )
    cost_per_gpu_hr_effective: float = Field(..., description="Effective Consumption cost per GPU-hr at committed utilization")
    cloud_gpu_hr_rate: float = Field(..., description="Cloud GPU/hr rate used for comparison")
    provider: str = Field(..., description="Cloud provider for comparison")
    term_years: int = Field(..., description="Subscription term in years")
    term_months: int = Field(..., description="Subscription term in months")
    methodology_disclosure: str = Field(..., description="Full methodology disclosure")


class TCOBaseline(BaseModel):
    """Baseline TCO comparison context"""
    monthly_ai_spend_usd: float = Field(
        default=0.0,
        ge=0,
        description="Current monthly AI spend (e.g., public cloud)"
    )
    considering_public_cloud: bool = Field(
        default=False,
        description="Whether comparing against public cloud"
    )
    notes: str = Field(
        default="",
        description="Context notes for comparison"
    )



class WorkloadProfile(BaseModel):
    """Daily token-generating workload inputs for the token-demand forecast.

    All fields are entered in the Token Economics UI. Values are per-day
    volumes/rates and per-workload output-token fractions (0-1).
    """
    chatbot_users: int = Field(default=0, ge=0, description="Internal chatbot users")
    chatbot_tokens_per_user_day: float = Field(default=0.0, ge=0, description="Tokens per chatbot user per day")
    dev_seats: int = Field(default=0, ge=0, description="Codegen developer seats")
    codegen_tokens_per_dev_day: float = Field(default=0.0, ge=0, description="Tokens per developer per day")
    ext_dau: int = Field(default=0, ge=0, description="External / customer-facing daily active users")
    ext_tokens_per_session: float = Field(default=0.0, ge=0, description="Tokens per external session")
    ext_sessions_per_day: float = Field(default=0.0, ge=0, description="External sessions per user per day")
    agentic_multiplier: float = Field(default=1.0, ge=0, description="Agentic token multiplier vs a single chatbot turn")
    agentic_pct: float = Field(default=0.0, ge=0, le=1, description="Fraction of the chatbot workload that is agentic (0-1)")
    chatbot_out_pct: float = Field(default=0.75, ge=0, le=1, description="Output-token fraction for chatbot workload")
    codegen_out_pct: float = Field(default=0.65, ge=0, le=1, description="Output-token fraction for codegen workload")
    custchat_out_pct: float = Field(default=0.60, ge=0, le=1, description="Output-token fraction for external/customer chat workload")
    agentic_out_pct: float = Field(default=0.50, ge=0, le=1, description="Output-token fraction for agentic workload")


class TokenDemandResult(BaseModel):
    """Projected token demand and multi-year cloud-cost trajectory.

    Pure output of engine.token_demand.calculate_token_demand. Feeds the
    'Projected Token Demand & Cloud Cost Trajectory' table and every export.
    """
    # ── Derived daily volumes ──
    chatbot_daily: float = Field(..., description="Chatbot tokens per day")
    codegen_daily: float = Field(..., description="Codegen tokens per day")
    ext_daily: float = Field(..., description="External-workload tokens per day")
    agentic_daily: float = Field(..., description="Incremental agentic tokens per day")
    base_daily: float = Field(..., description="Total blended tokens per day (year-1 run rate)")
    output_token_pct: float = Field(..., description="Workload-weighted output-token fraction (0-1); 0.50 if no demand")

    # ── Year-over-year token volumes (5 entries, compounded) ──
    yearly_tokens: List[float] = Field(..., description="Annual token volume for years 1-5 (compounded growth)")
    total_tokens: float = Field(..., description="Total tokens summed over the subscription term")

    # ── Per-model cloud cost trajectory ──
    models_cost: Dict[str, Dict[str, float]] = Field(
        ...,
        description="Per-model {yr1..yr5, total} cloud API cost with price escalation applied",
    )
    primary_model: str = Field(..., description="Primary cloud comparison model (first selected)")
    yr1_cloud: float = Field(..., description="Primary-model cloud cost, year 1")
    yr2_cloud: float = Field(..., description="Primary-model cloud cost, year 2")
    yr3_cloud: float = Field(..., description="Primary-model cloud cost, year 3")
    total_cloud: float = Field(..., description="Primary-model cloud cost over the subscription term")
    final_yr_cloud: float = Field(..., description="Primary-model cloud cost in the final term year")

    # ── Codegen seat savings ──
    seat_cost_per_mo: float = Field(..., description="Per-seat monthly cost of the current managed codegen tool")
    codegen_seat_savings: float = Field(..., description="Total codegen seat cost eliminated over the term")


class CumulativeSpendSeries(BaseModel):
    """Month-by-month cumulative spend (CapEx): Platform vs Cloud vs DIY, + payback crossover."""
    months: List[int] = Field(..., description="Month indices 0..term_months")
    platform_cumulative: List[float] = Field(..., description="Platform cumulative spend per month (capex at month 0)")
    cloud_cumulative: List[float] = Field(..., description="Cloud cumulative spend per month")
    diy_cumulative: List[float] = Field(..., description="DIY cumulative spend per month (hardware+eng upfront)")
    crossover_month: Optional[int] = Field(
        default=None,
        description="First month where Platform cumulative <= Cloud cumulative (payback); None if never",
    )


class ConsumptionCumulativeSeries(BaseModel):
    """Month-by-month cumulative spend (OpEx): Consumption vs Cloud, + crossover."""
    months: List[int] = Field(..., description="Month indices 0..term_months")
    consumption_cumulative: List[float] = Field(..., description="Consumption cumulative spend per month (linear)")
    cloud_cumulative: List[float] = Field(..., description="Cloud cumulative spend per month")
    crossover_month: Optional[int] = Field(
        default=None,
        description="First month where Consumption cumulative <= Cloud cumulative; None if never",
    )


class ValueDriverBreakdown(BaseModel):
    """Gross-to-net savings-vs-cloud decomposition for the value-drivers chart."""
    compute_savings: float = Field(..., description="Cloud compute avoidance (gross savings minus egress)")
    egress_savings: float = Field(..., description="Cloud data-transfer (egress) cost avoided")
    mgmt_deduction: float = Field(..., description="IT-management add-back taking gross to net (negative)")
    net_adjusted: float = Field(..., description="Net adjusted savings vs cloud")


class WaterfallSegment(BaseModel):
    """One bar in the Platform TCO waterfall."""
    label: str = Field(..., description="Segment label")
    amount: float = Field(..., description="Signed contribution (credits are negative)")
    kind: str = Field(..., description="'cost' or 'credit'")


class CostWaterfall(BaseModel):
    """Platform TCO build-up. total == sum(segment amounts), so bars reconcile to the labeled total."""
    segments: List[WaterfallSegment] = Field(..., description="Ordered waterfall segments (zero-amount items dropped)")
    total_label: str = Field(..., description="Label for the reconciling total bar")
    total: float = Field(..., description="Net Platform TCO — exactly the sum of the segment amounts")


class TokenomicsResult(BaseModel):
    """Cost per 1M tokens comparison: Platform vs selected cloud provider"""
    gpu_utilization_pct: float = Field(..., description="Assumed GPU utilization (0.0–1.0)")
    total_tokens_per_sec: float = Field(..., description="System max token throughput (tokens/sec)")
    tokens_per_day: float = Field(..., description="Tokens generated per day at assumed utilization")
    tokens_3yr: float = Field(..., description="Total tokens generated over 3 years")
    platform_cost_per_1m_tokens: float = Field(..., description="Platform amortized cost per 1M tokens (USD)")
    cloud_cost_per_1m_tokens: float = Field(..., description="Cloud blended cost per 1M tokens (USD)")
    cloud_input_price_per_1m: float = Field(..., description="Cloud raw input token price per 1M")
    cloud_output_price_per_1m: float = Field(..., description="Cloud raw output token price per 1M")
    savings_per_1m_tokens: float = Field(..., description="Savings per 1M tokens vs cloud (USD)")
    savings_pct: float = Field(..., description="% savings vs cloud per 1M tokens")
    platform_cost_at_50pct_util: float = Field(..., description="Platform cost/1M tokens at 50% utilization")
    platform_cost_at_70pct_util: float = Field(..., description="Platform cost/1M tokens at 70% utilization")
    platform_cost_at_90pct_util: float = Field(..., description="Platform cost/1M tokens at 90% utilization")
    breakeven_utilization_pct: Optional[float] = Field(
        default=None,
        description="GPU utilization % at which Platform matches cloud cost/token (None if always cheaper)"
    )
    provider: str = Field(..., description="Cloud provider name for display")
    output_token_pct: float = Field(..., description="Assumed % of tokens that are output tokens")

    # ── Token delivery metrics ─────────────────────────────────────────────────
    platform_ttft_ms: float = Field(default=80.0, description="Platform time-to-first-token (ms) — GPU prefill, no network RTT")
    cloud_ttft_ms: float = Field(default=400.0, description="Cloud model median TTFT (ms) incl. network round-trip")
    platform_tok_per_user_per_sec: float = Field(default=0.0, description="Platform output tokens/sec per concurrent user at assumed utilization")
    cloud_tok_per_user_per_sec: float = Field(default=90.0, description="Cloud model sustained output tokens/sec per user")
    concurrent_users: int = Field(default=50, description="Assumed concurrent users driving the per-user throughput calculation")

    # ── Intelligence metrics ───────────────────────────────────────────────────
    platform_quality_tier: float = Field(default=4.0, description="Quality tier of primary OSS model on Platform (1–5)")
    cloud_quality_tier: float = Field(default=4.0, description="Quality tier of comparison cloud model (1–5)")
    # Intelligence/dollar = quality_tier × (1M / cost_per_1m) × (100 / ttft_ms)
    # Higher is better. Captures: model capability, cost efficiency, and latency simultaneously.
    platform_intelligence_per_dollar: float = Field(default=0.0, description="Platform intelligence per dollar score")
    cloud_intelligence_per_dollar: float = Field(default=0.0, description="Cloud intelligence per dollar score")

    # ── Cost per token ────────────────────────────────────────────────────────
    platform_cost_per_token: float = Field(default=0.0, description="Platform amortized cost per single generated token (USD) at assumed utilization")
    platform_cost_per_token_max_gpu: float = Field(default=0.0, description="Platform cost per token at 100% GPU utilization — the theoretical floor")
    cloud_cost_per_token: float = Field(default=0.0, description="Cloud blended cost per single generated token (USD)")

    # ── KV cache metrics ──────────────────────────────────────────────────────
    kv_cache_hit_rate: float = Field(default=0.0, description="Fraction of prefill tokens served from KV cache (0–1)")
    # Platform: cache hit TTFT ~15ms (no prefill, no network). Cloud: still has network RTT even on hit.
    platform_effective_ttft_ms: float = Field(default=80.0, description="Cache-weighted effective TTFT for Platform (ms)")
    cloud_effective_ttft_ms: float = Field(default=400.0, description="Cache-weighted effective TTFT for cloud (ms)")
    # Throughput gain: cache hits skip prefill → GPU freed for more decode tokens
    # tps_mult = 1 / (1 − hit_rate × prefill_fraction)
    platform_cache_tps_multiplier: float = Field(default=1.0, description="Effective throughput multiplier from KV cache hits on Platform")
    # Cloud blended input price with cache discount applied
    cloud_blended_input_price_per_1m: float = Field(default=0.0, description="Cloud input price/1M after cache hit discount (hit_rate × cache_read_price + miss_rate × full_price)")
    cloud_cache_savings_per_1m: float = Field(default=0.0, description="Reduction in cloud input cost per 1M tokens from prompt caching")

    # ── Context intelligence metrics ──────────────────────────────────────────
    # Premise: more context = better grounded outputs = higher effective intelligence.
    # Cloud users truncate context to control cost. Platform: $0 marginal context → always full window.
    avg_context_tokens: int = Field(default=8000, description="User's average context tokens per request (reflects actual cloud usage, cost-limited)")
    platform_context_window_k: int = Field(default=128, description="Platform model's max context window (K tokens) — used fully at $0 marginal cost")
    cloud_context_window_k: int = Field(default=128, description="Cloud model's max context window (K tokens)")
    # context_multiplier = 1 + log2(1 + context_k / 4) — logarithmic intelligence gain from context
    platform_context_multiplier: float = Field(default=1.0, description="Intelligence multiplier from using full Platform context window")
    cloud_context_multiplier: float = Field(default=1.0, description="Intelligence multiplier from user's actual (cost-limited) cloud context")
    cloud_context_cost_per_req: float = Field(default=0.0, description="Cloud input token cost per request for just the context (USD)")
    # platform_context_cost_per_req is always 0.0 — zero marginal cost in subscription

    # ── Power & efficiency metrics ────────────────────────────────────────────
    platform_tflops_fp8: float = Field(default=0.0, description="Total system FP8 TFLOPS (all GPUs)")
    platform_system_tdp_kw: float = Field(default=0.0, description="Total GPU TDP in kW (GPUs only, excl. PUE overhead)")
    platform_tflops_per_kw: float = Field(default=0.0, description="System FP8 TFLOPS per kW — standard IT architect efficiency metric")


class TCOResult(BaseModel):
    """Complete 3-year TCO comparison and analysis"""

    # ── Colocation costs (applied equally to Platform and DIY; zero for cloud) ──
    colo_3yr: float = Field(
        default=0.0,
        description="3-year colocation cost (rack fees + cross-connect). Applied to Platform and DIY; zero for cloud."
    )

    # ── Platform cost lines (all from user quote) ──
    platform_hardware_cost: float = Field(
        ...,
        description="Base Platform hardware cost"
    )
    platform_expansion_cost: float = Field(
        default=0.0,
        description="Expansion rack cost"
    )
    platform_software_3yr: float = Field(
        ...,
        description="3-year software subscription cost"
    )
    platform_power_3yr: float = Field(
        ...,
        description="3-year power and cooling cost"
    )
    platform_support_3yr: float = Field(
        ...,
        description="3-year support and maintenance cost"
    )
    platform_fte_3yr: float = Field(
        default=0.0,
        description="3-year GPU ops labor cost (ftes × fully-loaded annual cost × term). "
                    "Zero unless a loaded FTE rate was supplied, in which case the "
                    "management-overhead buffer is dropped to avoid double counting."
    )
    platform_residual_value: float = Field(
        default=0.0,
        description="Hardware residual value at end of 3 years"
    )
    platform_3yr_total: float = Field(
        ...,
        description="Total 3-year Platform cost"
    )
    platform_monthly_equivalent: float = Field(
        ...,
        description="Equivalent monthly cost"
    )

    # ── Cloud cost lines (fetched/actual) ──
    cloud_provider_label: str = Field(
        default="Cloud",
        description="Display name for the cloud baseline in TCO-comparison output "
                    "(e.g. 'AWS'). Token-level economics names the model instead."
    )
    cloud_gpu_hr_rate: float = Field(
        ...,
        description="Cloud GPU-hour rate (USD)"
    )
    cloud_3yr_total: float = Field(
        ...,
        description="3-year cloud equivalent cost (compute + egress)"
    )
    cloud_egress_3yr: float = Field(
        default=0.0,
        description="3-year cloud data transfer (egress) cost — zero for Platform (private network)"
    )
    cloud_based_on_actual_spend: bool = Field(
        default=False,
        description="Whether cloud cost is based on actual user spend"
    )

    # ── DIY cost lines (modeled from illustrative ratios) ──
    diy_hardware_est: float = Field(
        ...,
        description="DIY hardware cost (Platform price + 35% premium)"
    )
    diy_engineering: float = Field(
        ...,
        description="DIY engineering and integration cost"
    )
    diy_software_3yr: float = Field(
        ...,
        description="DIY software licensing 3-year cost"
    )
    diy_platform_mgmt: float = Field(
        ...,
        description="DIY platform management cost (3-year constant)"
    )
    diy_3yr_total: float = Field(
        ...,
        description="Total 3-year DIY cost"
    )

    # ── Comparisons ──
    savings_vs_cloud_gross: float = Field(
        ...,
        description="Gross savings vs cloud (before mgmt add-back)"
    )
    savings_vs_cloud_gross_pct: float = Field(
        ...,
        description="Gross savings percentage"
    )
    savings_vs_cloud_adjusted: float = Field(
        ...,
        description="Adjusted savings (after 20-30% mgmt add-back)"
    )
    savings_vs_cloud_adjusted_pct: float = Field(
        ...,
        description="Adjusted savings percentage"
    )
    savings_vs_diy: float = Field(
        ...,
        description="Savings vs DIY alternative"
    )
    savings_vs_diy_pct: float = Field(
        ...,
        description="DIY savings percentage"
    )
    payback_months: float = Field(
        ...,
        description="Payback period vs cloud in months"
    )

    # ── GPU / Hour economics ──
    platform_gpu_hours_3yr: float = Field(default=0.0, description="Total available Platform GPU hours over 3 years")
    cloud_gpu_hours_3yr: float = Field(default=0.0, description="Equivalent cloud GPU hours over 3 years")
    diy_gpu_hours_3yr: float = Field(default=0.0, description="Equivalent DIY GPU hours over 3 years")
    platform_cost_per_gpu_hr: float = Field(default=0.0, description="Platform effective cost per GPU hour")
    diy_cost_per_gpu_hr: float = Field(default=0.0, description="DIY effective cost per GPU hour")

    # ── Reference-range check ──
    size_tier: str = Field(
        ...,
        description="Reference-range tier (developer/small/medium/large)"
    )
    reference_cloud_savings_sanity_note: str = Field(
        default="",
        description="Sanity check note comparing to illustrative reference savings ranges"
    )
    reference_diy_savings_sanity_note: str = Field(
        default="",
        description="Sanity check note comparing to illustrative reference savings ranges"
    )

    # ── Human-readable explanation ──
    adjusted_savings_note: str = Field(
        ...,
        description="Explanation of 20-30% management cost adjustment"
    )
    methodology_disclosure: str = Field(
        ...,
        description="Full methodology disclosure statement"
    )
