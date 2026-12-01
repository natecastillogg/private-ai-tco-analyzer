from .models import (
    PlatformPricingInputs,
    HyperscalerPricing,
    TCOResult,
    ColoInputs,
    ConsumptionInputs,
    ConsumptionResult,
)
from data.constants import PLATFORM_CONFIGS, GPU_SPECS, ASSUMPTIONS, POWER_CONSTANTS, BILLING_CONSTANTS


def calculate_tco(
    platform: PlatformPricingInputs,
    hyperscaler: HyperscalerPricing,
    baseline,
    egress_gb_per_day: float = 0.0,
    egress_cost_per_gb: float = 0.09,
    electricity_kwh_usd: float = None,
    pue: float = None,
    gpu_ops_ftes: int = 0,
    colo: ColoInputs = None,
    cloud_price_growth_pct: float = 0.0,
    fte_annual_loaded_cost: float = 0.0,
    cloud_provider_label: str = None,
) -> TCOResult:
    """
    Calculate complete 3-year TCO and comparison.

    Pure function. No Streamlit imports. All math shown as inline comments.
    illustrative data used for structural ratios and validation only.

    Args:
        platform: User's actual vendor quote (hardware, software prices)
        hyperscaler: Cloud GPU-hour rate derived from the selected public model's rate card
        baseline: Cloud spend context (monthly spend or None)
        fte_annual_loaded_cost: Fully-loaded annual cost per GPU ops FTE. When > 0
            (with gpu_ops_ftes > 0), ops labor is costed explicitly into the Platform
            total and the management-overhead buffer is dropped to avoid counting
            the same labor twice.
        cloud_provider_label: Display name for the cloud baseline in TCO-comparison
            output (e.g. 'AWS'). Falls back to the model name when not supplied.

    Returns:
        TCOResult with 3-year breakdown, comparisons, sanity checks
    """

    # ═════════════════════════════════════════════════════════════════
    # ── Platform 3-YEAR TCO (FROM USER QUOTE ONLY) ──
    # ═════════════════════════════════════════════════════════════════

    cfg = PLATFORM_CONFIGS[platform.config_name]
    gpu_spec = GPU_SPECS[cfg["gpu_type"]]

    # Subscription term — all recurring costs scale from this
    term_years = platform.subscription_years
    term_months = term_years * 12

    # Platform total cost: base config quote + expansion rack quote (both customer-provided)
    # Each is a separate SKU; combined they form the full subscription cost.
    platform_quote_total = platform.quoted_total_price + platform.expansion_rack_cost

    # For granularity in reporting, estimate component breakdown (informational only)
    # These are approximations based on illustrative ratios
    hardware_est = platform_quote_total * ASSUMPTIONS["hardware_share_of_quote"]
    software_est = platform_quote_total * ASSUMPTIONS["software_share_of_quote"]
    residual_pct = ASSUMPTIONS["hardware_residual_value_pct"]
    residual_value = hardware_est * (residual_pct / 100)

    # Power: timing-adjusted total GPU-hours (base full term + expansion from their add dates)
    # base_gpu_hours = base_count × term_hours; expansion_gpu_hours already timing-weighted
    term_hours = BILLING_CONSTANTS["hours_per_year"] * term_years
    base_gpu_hours = cfg["gpu_count"] * term_hours
    total_gpu_hours_power = base_gpu_hours + platform.expansion_gpu_hours
    # Convert to average equivalent GPU count for TDP-based power estimate
    avg_gpu_count = total_gpu_hours_power / term_hours if term_hours > 0 else cfg["gpu_count"]
    total_tdp_kw = (gpu_spec["tdp_w"] * avg_gpu_count) / 1000

    # power = avg_tdp_kw × total_term_hours × PUE × cost_per_kwh
    eff_kwh_rate = electricity_kwh_usd if electricity_kwh_usd is not None else POWER_CONSTANTS["avg_enterprise_kwh_usd"]
    eff_pue = pue if pue is not None else POWER_CONSTANTS["pue"]
    power_3yr = total_tdp_kw * term_hours * eff_pue * eff_kwh_rate

    # Support (estimated as part of quote breakdown)
    support_pct = ASSUMPTIONS["support_pct_of_hardware_annual"]
    support_est = hardware_est * (support_pct / 100) * term_years

    # GPU ops labor: only costed when a fully-loaded rate is supplied. Headcount
    # alone keeps the legacy behaviour (headcount just shrinks the mgmt buffer).
    # platform_fte_3yr = ftes × loaded_annual_cost × term_years
    platform_fte_3yr = gpu_ops_ftes * fte_annual_loaded_cost * term_years

    # Platform total = quote + power/cooling + ops labor.
    # Power is a real facility cost the operator pays and DIY already includes it
    # (diy_power_3yr below), so leaving it out understated Platform and skewed the
    # DIY comparison. Colocation is added further down, alongside DIY's.
    platform_3yr = platform_quote_total + power_3yr + platform_fte_3yr


    # ═════════════════════════════════════════════════════════════════
    # ── CLOUD 3-YEAR TCO (RATE CARD OR CUSTOMER-PROVIDED) ──
    # ═════════════════════════════════════════════════════════════════

    cloud_based_on_actual = False
    gpu_hours_needed = 0.0

    if baseline and baseline.monthly_ai_spend_usd > 0:
        # Option A: Real customer cloud spend = most defensible anchor
        if cloud_price_growth_pct != 0.0:
            _g = 1.0 + cloud_price_growth_pct
            cloud_3yr = baseline.monthly_ai_spend_usd * sum(12 * _g**yr for yr in range(term_years))
        else:
            cloud_3yr = baseline.monthly_ai_spend_usd * term_months
        cloud_based_on_actual = True
    else:
        # Option B: Estimate from fetched GPU-hour rates
        # Assume: 70% average GPU utilization, 8 hrs/day active, 250 business days/year
        utilization_pct = ASSUMPTIONS["cloud_utilization_pct"]
        hours_per_day = BILLING_CONSTANTS["cloud_active_hours_per_day"]
        days_per_year = BILLING_CONSTANTS["business_days_per_year"]
        hours_per_year_active = hours_per_day * days_per_year

        gpu_hours_per_year = cfg["gpu_count"] * hours_per_year_active * utilization_pct
        gpu_hours_needed = gpu_hours_per_year * term_years
        reserved_discount = ASSUMPTIONS["reserved_cloud_discount_pct"] / 100

        if cloud_price_growth_pct != 0.0:
            _g = 1.0 + cloud_price_growth_pct
            cloud_3yr = sum(
                gpu_hours_per_year * hyperscaler.gpu_hr_equivalent * _g**yr * (1 - reserved_discount)
                for yr in range(term_years)
            )
        else:
            cloud_3yr = (
                gpu_hours_needed
                * hyperscaler.gpu_hr_equivalent
                * (1 - reserved_discount)
            )

    # ── CLOUD EGRESS / DATA TRANSFER COST ──
    # Platform workloads run on private network — zero egress fees.
    cloud_egress_3yr = egress_gb_per_day * BILLING_CONSTANTS["days_per_year"] * term_years * egress_cost_per_gb
    cloud_3yr += cloud_egress_3yr

    # ═════════════════════════════════════════════════════════════════
    # ── DIY 3-YEAR TCO (illustrative STRUCTURAL RATIOS APPLIED TO ACTUAL QUOTE) ──
    # ═════════════════════════════════════════════════════════════════
    # CRITICAL: Dollar outputs derived from customer's quoted price,
    # Illustrative ratios applied to the quoted price.

    tier = cfg.get("size_tier", "small")

    # DIY Hardware: assumes 35% cost premium to source equivalent GPUs separately
    # diy_hardware = hardware_est × (1 + diy_hardware_premium_over_platform)
    diy_hardware_premium = ASSUMPTIONS["diy_hardware_premium_over_platform"]
    diy_hardware = hardware_est * (1 + diy_hardware_premium)

    # DIY Engineering: integration, certification, solution engineering by tier
    # Illustrative benchmark; hardware-agnostic (applies to any Gen2 config)
    diy_engineering = ASSUMPTIONS["diy_engineering_by_tier"].get(tier, ASSUMPTIONS["diy_engineering_default"])

    # DIY Software: equivalent open-stack licensing
    diy_software_annual = ASSUMPTIONS["diy_software_disaggregated_annual"]
    diy_software_3yr = diy_software_annual * term_years

    # DIY Platform Management: illustrative constant is a 3-year figure; scale to term
    diy_platform_mgmt = ASSUMPTIONS["diy_platform_mgmt_3yr_constant"] * term_years / 3

    # DIY Support: 15% of hardware cost/year (same as Platform, hardware-agnostic)
    diy_support_3yr = diy_hardware * (support_pct / 100) * term_years

    # DIY Power: same TDP, PUE, kwh cost (hardware-agnostic)
    diy_power_3yr = power_3yr

    # DIY Residual Value: 20% at 3-year mark (same as Platform)
    diy_residual_value = diy_hardware * (residual_pct / 100)

    # DIY 3-year total (before colo — colo added below after calculation)
    # diy_3yr = hardware + engineering + software + platform_mgmt + support + power - residual
    diy_3yr = (
        diy_hardware
        + diy_engineering
        + diy_software_3yr
        + diy_platform_mgmt
        + diy_support_3yr
        + diy_power_3yr
        - diy_residual_value
    )

    # ═════════════════════════════════════════════════════════════════
    # ── COLOCATION COSTS ──
    # ═════════════════════════════════════════════════════════════════
    # Colo applies equally to Platform and DIY (same facility, same racks).
    # Cloud has zero colo cost. Colo reduces savings vs cloud; cancels vs DIY.
    # colo = (rack_fee × rack_count + cross_connect) × term_months
    if colo and colo.rack_count > 0 and colo.monthly_rack_fee_usd > 0:
        colo_3yr = (colo.monthly_rack_fee_usd * colo.rack_count + colo.cross_connect_monthly_usd) * term_months
    else:
        colo_3yr = 0.0

    platform_3yr += colo_3yr
    diy_3yr += colo_3yr

    # Monthly equivalent — computed after every Platform cost line is folded in
    platform_monthly = platform_3yr / term_months

    # ═════════════════════════════════════════════════════════════════
    # ── GPU / HOUR ECONOMICS ──
    # ═════════════════════════════════════════════════════════════════

    # GPU hours: base full term + expansion timing-adjusted (already in hours)
    platform_gpu_hours_3yr = total_gpu_hours_power
    diy_gpu_hours_3yr = platform_gpu_hours_3yr

    # Cloud GPU hours: what you'd need to match same workload
    # Recompute from cloud_3yr to avoid scope issues from conditional above
    if cloud_based_on_actual:
        # Back-calculate GPU hours from spend / GPU-hour-equivalent rate
        cloud_gpu_hours_3yr = (
            cloud_3yr / hyperscaler.gpu_hr_equivalent
            if hyperscaler.gpu_hr_equivalent > 0 else 0
        )
    else:
        cloud_gpu_hours_3yr = gpu_hours_needed

    platform_cost_per_gpu_hr = platform_3yr / platform_gpu_hours_3yr if platform_gpu_hours_3yr > 0 else 0
    diy_cost_per_gpu_hr = diy_3yr / diy_gpu_hours_3yr if diy_gpu_hours_3yr > 0 else 0

    # ═════════════════════════════════════════════════════════════════
    # ── SAVINGS COMPARISONS ──
    # ═════════════════════════════════════════════════════════════════

    # Gross savings vs cloud (before any adjustments)
    # savings_vs_cloud_gross = cloud_3yr - platform_3yr
    savings_vs_cloud_gross = cloud_3yr - platform_3yr
    savings_vs_cloud_gross_pct = (
        (savings_vs_cloud_gross / cloud_3yr * 100) if cloud_3yr > 0 else 0
    )

    # Adjusted savings: apply management cost buffer (illustrative defensible positioning)
    # Base range: 20–30% (illustrative). Reduced when customer already has dedicated GPU ops staff
    # (existing FTEs absorb overhead, so marginal mgmt cost is lower).
    # 0 FTEs → 25% (midpoint); 1–2 FTEs → 20%; 3+ FTEs → 15%
    #
    # When ops labor is costed explicitly (platform_fte_3yr > 0) the buffer drops to
    # zero: those dollars are already in platform_3yr, so applying the percentage
    # add-back on top would charge the customer for the same headcount twice.
    if platform_fte_3yr > 0:
        mgmt_buffer_pct = 0.0
    elif gpu_ops_ftes >= 3:
        mgmt_buffer_pct = ASSUMPTIONS["mgmt_buffer_pct_3plus_ftes"]
    elif gpu_ops_ftes >= 1:
        mgmt_buffer_pct = ASSUMPTIONS["mgmt_buffer_pct_1_to_2_ftes"]
    else:
        mgmt_buffer_pct = ASSUMPTIONS["mgmt_buffer_pct_no_ftes"]
    savings_vs_cloud_adjusted = savings_vs_cloud_gross * (1 - mgmt_buffer_pct)
    savings_vs_cloud_adjusted_pct = (
        (savings_vs_cloud_adjusted / cloud_3yr * 100) if cloud_3yr > 0 else 0
    )

    # Savings vs DIY alternative
    # savings_vs_diy = diy_3yr - platform_3yr
    savings_vs_diy = diy_3yr - platform_3yr
    savings_vs_diy_pct = (
        (savings_vs_diy / diy_3yr * 100) if diy_3yr > 0 else 0
    )

    # Payback period: months until cumulative Platform spend crosses below cumulative cloud spend.
    # With flat cloud: closed-form crossover = hardware_est / (cloud_monthly - platform_ongoing_monthly).
    # With escalating cloud: exact month-by-month search (matches chart crossover exactly).
    platform_ongoing_monthly = (platform_3yr - hardware_est) / term_months
    cloud_monthly = cloud_3yr / term_months
    if cloud_price_growth_pct != 0.0:
        _g = 1.0 + cloud_price_growth_pct
        _yr0_cloud_monthly = cloud_3yr / sum(_g**yr * 12 for yr in range(term_years))
        _platform_cum = hardware_est
        _cloud_cum = 0.0
        payback_months = 999.0
        for _m in range(1, term_months + 1):
            _yr_idx = (_m - 1) // 12
            _platform_cum += platform_ongoing_monthly
            _cloud_cum += _yr0_cloud_monthly * _g**_yr_idx
            if _platform_cum <= _cloud_cum:
                payback_months = float(_m)
                break
    else:
        monthly_advantage = cloud_monthly - platform_ongoing_monthly
        payback_months = (
            hardware_est / monthly_advantage
            if monthly_advantage > 0 else 999.0
        )

    # ═════════════════════════════════════════════════════════════════
    # ── REFERENCE-RANGE SANITY CHECK (VALIDATION ONLY) ──
    # ═════════════════════════════════════════════════════════════════
    # Compare actual savings % to the reference range for this size tier.
    # Flag if the deviation exceeds the tolerance (indicates assumption drift).

    ref_cloud_pct = ASSUMPTIONS["reference_cloud_savings_pct"].get(tier, ASSUMPTIONS["reference_cloud_savings_default"])
    ref_diy_pct = ASSUMPTIONS["reference_diy_savings_pct"].get(tier, ASSUMPTIONS["reference_diy_savings_default"])
    tol_pp = ASSUMPTIONS["reference_tolerance_pp"]

    # Delta from proxy (indicates assumption divergence)
    cloud_delta = savings_vs_cloud_gross_pct - ref_cloud_pct
    diy_delta = savings_vs_diy_pct - ref_diy_pct

    # Flag if deviation exceeds tolerance
    reference_cloud_note = (
        f"Savings vs cloud ({savings_vs_cloud_gross_pct:.1f}%) is within expected "
        f"range of reference range ({ref_cloud_pct}%). Methodology aligned."
        if abs(cloud_delta) <= tol_pp
        else (
            f"⚠ Savings vs cloud ({savings_vs_cloud_gross_pct:.1f}%) deviates "
            f"{cloud_delta:+.1f}pp from reference range ({ref_cloud_pct}%). "
            f"Review estimated cost inputs or cloud pricing assumptions."
        )
    )

    reference_diy_note = (
        f"Savings vs DIY ({savings_vs_diy_pct:.1f}%) is within expected "
        f"range of reference range ({ref_diy_pct}%). Methodology aligned."
        if abs(diy_delta) <= tol_pp
        else (
            f"⚠ Savings vs DIY ({savings_vs_diy_pct:.1f}%) deviates "
            f"{diy_delta:+.1f}pp from reference range ({ref_diy_pct}%). "
            f"Review DIY overhead assumptions."
        )
    )

    # ═════════════════════════════════════════════════════════════════
    # ── HUMAN-READABLE DISCLOSURES ──
    # ═════════════════════════════════════════════════════════════════

    # TCO-comparison output names the cloud *provider* (e.g. AWS); token-level
    # economics keeps naming the model, since that is what the rate card is.
    cloud_label = cloud_provider_label or hyperscaler.provider

    adjusted_savings_note = (
        f"Gross {term_years}-year savings vs {cloud_label}: "
        f"${savings_vs_cloud_gross:,.0f} ({savings_vs_cloud_gross_pct:.1f}%). "
        + (
            f"Adjusted for infrastructure management costs (20–30% add-back per "
            f"illustrative assumptions): ${savings_vs_cloud_adjusted:,.0f} "
            f"({savings_vs_cloud_adjusted_pct:.1f}%). "
            f"Use adjusted figure for conservative, defensible positioning."
            if mgmt_buffer_pct > 0 else
            f"No management add-back applied — {gpu_ops_ftes} GPU ops FTE(s) are "
            f"costed directly into the Platform total at ${fte_annual_loaded_cost:,.0f}/yr "
            f"each (${platform_fte_3yr:,.0f} over {term_years} years)."
        )
    )

    _cloud_source = (
        f"From customer actual monthly spend data ({cloud_label})" if cloud_based_on_actual
        else (
            f"From public {hyperscaler.provider} API rates "
            f"({hyperscaler.gpu_hr_equivalent:.2f}/GPU-hr equivalent, "
            f"with 50% RI discount assumption)"
        )
    )

    methodology_disclosure = (
        f"METHODOLOGY DISCLOSURE\n\n"
        f"Platform costs: From Private AI Platform estimated costs entered this session "
        f"(dated {platform.notes if platform.notes else 'not documented'}). "
        f"Estimated costs as entered, no markup applied; the Platform total then adds "
        f"the operator-borne facility and labor lines below "
        f"(power ${power_3yr:,.0f}"
        + (f", colocation ${colo_3yr:,.0f}" if colo_3yr > 0 else "")
        + (f", GPU ops labor ${platform_fte_3yr:,.0f}" if platform_fte_3yr > 0 else "")
        + f") so it is directly comparable to the DIY stack.\n\n"
        f"Cloud costs: {_cloud_source}."
        + (
            f" Cloud price escalation applied: {cloud_price_growth_pct * 100:+.0f}%/yr "
            f"(compounded annually — Platform subscription price is fixed)."
            if cloud_price_growth_pct != 0.0 else ""
        )
        + "\n\n"
        f"DIY costs: Modeled using illustrative ratios (hardware-agnostic) applied "
        f"to the customer's Platform estimated costs. "
        f"Includes:\n"
        f"  • Hardware: {diy_hardware_premium*100:.0f}% premium over Platform sourcing\n"
        f"  • Engineering: ${diy_engineering:,.0f} (tier: {tier})\n"
        f"  • Platform management: ${diy_platform_mgmt:,.0f} (illustrative constant)\n\n"
        f"Assumptions: "
        f"Ratios from {ASSUMPTIONS['source']}. "
        f"Reference ranges are used for validation only, never as primary pricing output.\n\n"
        f"Power calculation: {total_tdp_kw:.1f}kW TDP × "
        f"(24h × 365d × {term_years}yr) × PUE {eff_pue} × "
        f"${eff_kwh_rate}/kWh = ${power_3yr:,.0f}"
        f"{' (customer-provided rates)' if electricity_kwh_usd is not None or pue is not None else ' (illustrative defaults)'}"
        f" — included in both the Platform and DIY totals\n\n"
        + (
            f"GPU ops labor: {gpu_ops_ftes} FTE(s) × ${fte_annual_loaded_cost:,.0f}/yr "
            f"fully loaded × {term_years} yr = ${platform_fte_3yr:,.0f}, charged to the Platform total. "
            f"Management overhead: not applied — labor is costed explicitly.\n\n"
            if platform_fte_3yr > 0 else
            f"Management overhead: {mgmt_buffer_pct*100:.0f}% applied to gross savings"
            f"{f' ({gpu_ops_ftes} existing GPU ops FTE(s) on staff)' if gpu_ops_ftes > 0 else ' (no dedicated GPU ops staff — illustrative midpoint 25%)'}\n\n"
        )
        +
        f"Support: {support_pct}% of hardware cost annually = ${support_est:,.0f} ({term_years}-yr)\n\n"
        f"Residual value: {residual_pct}% of hardware at year 3 = ${residual_value:,.0f} (credit)"
        + (
            f"\n\nColocation: {colo.rack_count} rack(s) × ${colo.monthly_rack_fee_usd:,.0f}/mo"
            f" + ${colo.cross_connect_monthly_usd:,.0f}/mo cross-connect = ${colo_3yr:,.0f} ({term_years}-yr). "
            f"Applied to both Platform and DIY totals."
            if colo_3yr > 0 else ""
        )
    )

    return TCOResult(
        # Colocation costs
        colo_3yr=colo_3yr,
        # Platform costs (from single quote price)
        platform_hardware_cost=hardware_est,
        platform_expansion_cost=platform.expansion_rack_cost,
        platform_software_3yr=software_est,
        platform_power_3yr=power_3yr,
        platform_support_3yr=support_est,
        platform_fte_3yr=platform_fte_3yr,
        platform_residual_value=residual_value,
        platform_3yr_total=platform_3yr,
        platform_monthly_equivalent=platform_monthly,
        # Cloud costs (rate card or actual)
        cloud_provider_label=cloud_label,
        cloud_gpu_hr_rate=hyperscaler.gpu_hr_equivalent,
        cloud_3yr_total=cloud_3yr,
        cloud_egress_3yr=cloud_egress_3yr,
        cloud_based_on_actual_spend=cloud_based_on_actual,
        # DIY costs (illustrative-modeled)
        diy_hardware_est=diy_hardware,
        diy_engineering=diy_engineering,
        diy_software_3yr=diy_software_3yr,
        diy_platform_mgmt=diy_platform_mgmt,
        diy_3yr_total=diy_3yr,
        # Comparisons
        savings_vs_cloud_gross=savings_vs_cloud_gross,
        savings_vs_cloud_gross_pct=savings_vs_cloud_gross_pct,
        savings_vs_cloud_adjusted=savings_vs_cloud_adjusted,
        savings_vs_cloud_adjusted_pct=savings_vs_cloud_adjusted_pct,
        savings_vs_diy=savings_vs_diy,
        savings_vs_diy_pct=savings_vs_diy_pct,
        payback_months=payback_months,
        # GPU / Hour economics
        platform_gpu_hours_3yr=platform_gpu_hours_3yr,
        cloud_gpu_hours_3yr=cloud_gpu_hours_3yr,
        diy_gpu_hours_3yr=diy_gpu_hours_3yr,
        platform_cost_per_gpu_hr=platform_cost_per_gpu_hr,
        diy_cost_per_gpu_hr=diy_cost_per_gpu_hr,
        # Reference-range check
        size_tier=tier,
        reference_cloud_savings_sanity_note=reference_cloud_note,
        reference_diy_savings_sanity_note=reference_diy_note,
        # Human-readable explanation
        adjusted_savings_note=adjusted_savings_note,
        methodology_disclosure=methodology_disclosure,
    )


def calculate_consumption(
    platform: PlatformPricingInputs,
    hyperscaler: HyperscalerPricing,
    baseline,
    gl: ConsumptionInputs,
    egress_gb_per_day: float = 0.0,
    egress_cost_per_gb: float = 0.09,
    colo: ColoInputs = None,
    cloud_price_growth_pct: float = 0.0,
    cloud_provider_label: str = None,
) -> ConsumptionResult:
    """
    Calculate Consumption consumption pricing TCO.

    Consumption bills monthly based on contracted utilization rate and GPU/hr rate.
    No overage or burst rates — committed utilization sets the monthly bill.

    Formula:
        monthly_payment = gpu_count × 730 hrs/mo × committed_util_pct × gpu_hr_rate
        TCV             = monthly_payment × term_months
    """

    cfg = PLATFORM_CONFIGS[platform.config_name]
    gpu_count = cfg["gpu_count"]
    term_years = platform.subscription_years
    term_months = term_years * 12

    # ── CONSUMPTION MONTHLY PAYMENT ──
    # Standard industry billing: 730 hours per month (365 × 24 / 12)
    # Monthly bill = contracted GPU hours × GPU/hr rate
    hours_per_month = BILLING_CONSTANTS["hours_per_month"]
    monthly_payment = gpu_count * hours_per_month * gl.committed_utilization_pct * gl.gpu_hr_rate

    # TCV = monthly × term
    tcv = monthly_payment * term_months

    # ── COLOCATION COSTS (same logic as CapEx path) ──
    if colo and colo.rack_count > 0 and colo.monthly_rack_fee_usd > 0:
        colo_total = (colo.monthly_rack_fee_usd * colo.rack_count + colo.cross_connect_monthly_usd) * term_months
    else:
        colo_total = 0.0

    tcv_with_colo = tcv + colo_total

    # ── CLOUD COMPARISON ──
    if baseline and baseline.monthly_ai_spend_usd > 0:
        if cloud_price_growth_pct != 0.0:
            _g = 1.0 + cloud_price_growth_pct
            cloud_total = baseline.monthly_ai_spend_usd * sum(12 * _g**yr for yr in range(term_years))
        else:
            cloud_total = baseline.monthly_ai_spend_usd * term_months
    else:
        utilization_pct = ASSUMPTIONS["cloud_utilization_pct"]
        hours_per_day = BILLING_CONSTANTS["cloud_active_hours_per_day"]
        days_per_year = BILLING_CONSTANTS["business_days_per_year"]
        gpu_hours_per_year = gpu_count * hours_per_day * days_per_year * utilization_pct
        gpu_hours = gpu_hours_per_year * term_years
        reserved_discount = ASSUMPTIONS["reserved_cloud_discount_pct"] / 100
        if cloud_price_growth_pct != 0.0:
            _g = 1.0 + cloud_price_growth_pct
            cloud_total = sum(
                gpu_hours_per_year * hyperscaler.gpu_hr_equivalent * _g**yr * (1 - reserved_discount)
                for yr in range(term_years)
            )
        else:
            cloud_total = gpu_hours * hyperscaler.gpu_hr_equivalent * (1 - reserved_discount)

    cloud_egress_total = egress_gb_per_day * BILLING_CONSTANTS["days_per_year"] * term_years * egress_cost_per_gb
    cloud_total += cloud_egress_total

    # ── SAVINGS ──
    # No management overhead deduction for Consumption — it's a managed service;
    # The provider operates the infrastructure, so there is no customer IT add-back.
    savings_gross = cloud_total - tcv_with_colo
    savings_pct = (savings_gross / cloud_total * 100) if cloud_total > 0 else 0.0

    # ── BREAKEVEN UTILIZATION ──
    # At what committed utilization does Consumption monthly payment = cloud monthly cost?
    # cloud_monthly = cloud_total / term_months
    # breakeven: cloud_monthly = gpu_count × 730 × x × gpu_hr_rate  →  solve for x
    cloud_monthly = cloud_total / term_months
    breakeven_raw = cloud_monthly / (gpu_count * hours_per_month * gl.gpu_hr_rate)
    breakeven = breakeven_raw if 0.0 < breakeven_raw < 1.0 else None

    # ── EFFECTIVE COST PER GPU-HR ──
    # What you pay per GPU-hr actually consumed at committed utilization
    # = gpu_hr_rate (committed rate is the effective rate by definition)
    cost_per_gpu_hr_effective = gl.gpu_hr_rate

    # ── METHODOLOGY DISCLOSURE ──
    methodology_disclosure = (
        f"CONSUMPTION METHODOLOGY DISCLOSURE\n\n"
        f"Monthly payment: {gpu_count} GPUs × {hours_per_month} hr/mo × "
        f"{gl.committed_utilization_pct*100:.0f}% committed utilization × "
        f"${gl.gpu_hr_rate:.4f}/GPU-hr = ${monthly_payment:,.0f}/mo\n\n"
        f"TCV: ${monthly_payment:,.0f}/mo × {term_months} mo = ${tcv:,.0f}\n\n"
        f"No overage or burst rates — committed utilization is the billing ceiling.\n\n"
        f"Cloud comparison: "
        + (
            f"From customer actual monthly spend (${baseline.monthly_ai_spend_usd:,.0f}/mo × {term_months} mo)"
            if baseline and baseline.monthly_ai_spend_usd > 0
            else f"From public {hyperscaler.provider} API rates "
                 f"(${hyperscaler.gpu_hr_equivalent:.4f}/GPU-hr equivalent, 50% RI discount assumed)"
        )
        + (f"\nCloud egress: ${cloud_egress_total:,.0f} over {term_years} years" if cloud_egress_total > 0 else "")
        + (f"\nColocation: ${colo_total:,.0f} over {term_years} years (added to Consumption TCV)" if colo_total > 0 else "")
        + f"\n\nManagement overhead: not applied — Consumption is a fully managed service."
        + (
            f"\n\nBreakeven utilization: Consumption equals cloud cost at "
            f"{breakeven*100:.0f}% committed utilization."
            if breakeven else
            f"\n\nConsumption is {'cheaper' if savings_gross > 0 else 'more expensive'} than cloud across all utilization levels at this GPU/hr rate."
        )
    )

    return ConsumptionResult(
        gpu_hr_rate=gl.gpu_hr_rate,
        committed_utilization_pct=gl.committed_utilization_pct,
        gpu_count=gpu_count,
        monthly_payment=monthly_payment,
        tcv=tcv,
        colo_total=colo_total,
        tcv_with_colo=tcv_with_colo,
        cloud_total=cloud_total,
        cloud_egress_total=cloud_egress_total,
        savings_vs_cloud_gross=savings_gross,
        savings_vs_cloud_pct=savings_pct,
        breakeven_utilization_pct=breakeven,
        cost_per_gpu_hr_effective=cost_per_gpu_hr_effective,
        cloud_gpu_hr_rate=hyperscaler.gpu_hr_equivalent,
        provider=cloud_provider_label or hyperscaler.provider,
        term_years=term_years,
        term_months=term_months,
        methodology_disclosure=methodology_disclosure,
    )
