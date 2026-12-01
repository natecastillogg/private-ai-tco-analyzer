import csv
import io
from datetime import date
from typing import Optional, List, Dict, Any


def _usd(v: float) -> str:
    return f"${v:,.0f}"


def _pct(v: float) -> str:
    return f"{v:.1f}%"


def _mo(v: float) -> str:
    return f"{v:.1f} months" if v < 900 else "> term"


def _section(w, title: str):
    w.writerow([])
    w.writerow([f"── {title} ──"])


def generate_csv(
    tco,
    hyperscaler,
    provider: str = "Cloud",
    cloud_services: Optional[List[Dict]] = None,
    tokenomics=None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    """Generate flat CSV export for CapEx TCO analysis."""
    buf = io.StringIO()
    w = csv.writer(buf)
    term = (tok_demand or {}).get("subscription_years", 3)
    today = date.today().isoformat()

    w.writerow(["Private AI Platform — TCO Analysis"])
    w.writerow(["Generated", today])
    w.writerow(["Subscription Term", f"{term} years"])
    w.writerow(["Cloud Comparison", provider])
    w.writerow(["Rates", "Public API rate card"])
    w.writerow(["Rate Card Date", hyperscaler.fetch_timestamp])

    # ── TCO Headline ──
    _section(w, "TCO Headline Metrics")
    w.writerow(["Metric", "Value"])
    w.writerow([f"Platform {term}-Year Total", _usd(tco.platform_3yr_total)])
    w.writerow(["Platform Monthly Equivalent", _usd(tco.platform_monthly_equivalent)])
    w.writerow([f"{provider} {term}-Year Equivalent", _usd(tco.cloud_3yr_total)])
    w.writerow([f"DIY {term}-Year Equivalent", _usd(tco.diy_3yr_total)])
    w.writerow(["Gross Savings vs Cloud", _usd(tco.savings_vs_cloud_gross)])
    w.writerow(["Gross Savings vs Cloud %", _pct(tco.savings_vs_cloud_gross_pct)])
    w.writerow(["Adjusted Savings vs Cloud", _usd(tco.savings_vs_cloud_adjusted)])
    w.writerow(["Adjusted Savings vs Cloud %", _pct(tco.savings_vs_cloud_adjusted_pct)])
    w.writerow(["Savings vs DIY", _usd(tco.savings_vs_diy)])
    w.writerow(["Savings vs DIY %", _pct(tco.savings_vs_diy_pct)])
    w.writerow(["Payback Period", _mo(tco.payback_months)])

    # ── Platform Cost Breakdown ──
    _section(w, "Platform Cost Breakdown")
    w.writerow(["Line Item", "Amount"])
    w.writerow(["Hardware (estimated)", _usd(tco.platform_hardware_cost)])
    if tco.platform_expansion_cost > 0:
        w.writerow(["Expansion Rack(s)", _usd(tco.platform_expansion_cost)])
    w.writerow([f"Software ({term}yr)", _usd(tco.platform_software_3yr)])
    w.writerow([f"Power & Cooling ({term}yr)", _usd(tco.platform_power_3yr)])
    w.writerow([f"Support ({term}yr)", _usd(tco.platform_support_3yr)])
    if tco.colo_3yr > 0:
        w.writerow([f"Colocation ({term}yr)", _usd(tco.colo_3yr)])
    if getattr(tco, "platform_fte_3yr", 0.0) > 0:
        w.writerow([f"GPU Ops Labor ({term}yr)", _usd(tco.platform_fte_3yr)])
    w.writerow(["Residual Value (credit)", f"(${tco.platform_residual_value:,.0f})"])
    w.writerow([f"Platform {term}-Year Total", _usd(tco.platform_3yr_total)])

    # ── Cloud Baseline ──
    _section(w, "Cloud Baseline")
    w.writerow(["Source", "Customer actual spend" if tco.cloud_based_on_actual_spend else f"Public {provider} API rates"])
    w.writerow(["GPU/hr (equivalent)", f"${hyperscaler.gpu_hr_equivalent:.4f}"])
    w.writerow(["GPU/hr equivalent", f"${hyperscaler.gpu_hr_equivalent:.4f}"])
    if tco.cloud_egress_3yr > 0:
        w.writerow([f"Data Transfer / Egress ({term}yr)", _usd(tco.cloud_egress_3yr)])
    w.writerow([f"Cloud {term}-Year Total", _usd(tco.cloud_3yr_total)])

    # ── DIY Cost Breakdown ──
    _section(w, "DIY Build Cost Breakdown (Modeled)")
    w.writerow(["Line Item", "Amount"])
    w.writerow(["Hardware (35% premium over Platform)", _usd(tco.diy_hardware_est)])
    w.writerow(["Engineering & Integration", _usd(tco.diy_engineering)])
    w.writerow([f"Software ({term}yr)", _usd(tco.diy_software_3yr)])
    w.writerow([f"Platform Management ({term}yr)", _usd(tco.diy_platform_mgmt)])
    w.writerow([f"DIY {term}-Year Total", _usd(tco.diy_3yr_total)])

    # ── GPU/Hr Economics ──
    _section(w, "GPU / Hour Economics")
    w.writerow(["Scenario", f"{term}-Year Total", "GPU Hours", "$/GPU Hour"])
    w.writerow(["Platform (Amortized)", _usd(tco.platform_3yr_total), f"{tco.platform_gpu_hours_3yr:,.0f}", f"${tco.platform_cost_per_gpu_hr:.2f}"])
    w.writerow([f"{provider} (Public Rate)", _usd(tco.cloud_3yr_total), f"{tco.cloud_gpu_hours_3yr:,.0f}", f"${hyperscaler.gpu_hr_equivalent:.2f}"])
    w.writerow(["DIY (Equivalent)", _usd(tco.diy_3yr_total), f"{tco.diy_gpu_hours_3yr:,.0f}", f"${tco.diy_cost_per_gpu_hr:.2f}"])

    # ── Cloud Services ──
    if cloud_services:
        _section(w, "Cloud AI Spend — Line Items")
        w.writerow(["Category", "Service / Instance", "Provider", "Billing Model", "Monthly ($)"])
        for svc in cloud_services:
            w.writerow([
                svc.get("category", ""),
                svc.get("service", ""),
                svc.get("provider", ""),
                svc.get("pricing_model", ""),
                svc.get("monthly_usd", 0),
            ])
        total_monthly = sum(s.get("monthly_usd", 0) for s in cloud_services)
        w.writerow(["", "TOTAL", "", "", total_monthly])

    # ── Token Economics ──
    if tokenomics and tok_demand:
        _section(w, "Token Economics")
        w.writerow(["Metric", "Value"])
        w.writerow(["GPU Utilization (assumed)", _pct(tokenomics.gpu_utilization_pct * 100)])
        w.writerow(["Inference Throughput", f"{tokenomics.total_tokens_per_sec:,.0f} tokens/sec"])
        w.writerow(["Tokens per Day (at util)", f"{tokenomics.tokens_per_day:,.0f}"])
        w.writerow(["Tokens over Term (supply)", f"{tokenomics.tokens_3yr:,.0f}"])
        w.writerow(["Platform Cost / 1M Tokens", f"${tokenomics.platform_cost_per_1m_tokens:.2f}"])
        w.writerow(["Platform Cost @ 50% util / 1M", f"${tokenomics.platform_cost_at_50pct_util:.2f}"])
        w.writerow(["Platform Cost @ 70% util / 1M", f"${tokenomics.platform_cost_at_70pct_util:.2f}"])
        w.writerow(["Platform Cost @ 90% util / 1M", f"${tokenomics.platform_cost_at_90pct_util:.2f}"])
        w.writerow(["Output Token % (workload-weighted)", _pct(tokenomics.output_token_pct * 100)])

        if tok_demand.get("yr1_tokens", 0) > 0:
            n = tok_demand["subscription_years"]
            _section(w, "Projected Token Demand")
            header = ["Year", "Token Volume"]
            for mn in tok_demand.get("cloud_models", []):
                header.append(f"{mn} Cloud Cost")
            w.writerow(header)
            for i in range(n):
                yr_tok = tok_demand.get(f"yr{i+1}_tokens", 0)
                row = [f"Year {i+1}", f"{yr_tok/1e9:.2f}B"]
                for mn in tok_demand.get("cloud_models", []):
                    mc = tok_demand.get("models_cost", {}).get(mn, {})
                    row.append(_usd(mc.get(f"yr{i+1}", 0)))
                w.writerow(row)

            total_row = ["Total", f"{sum(tok_demand.get(f'yr{i+1}_tokens', 0) for i in range(n))/1e9:.2f}B"]
            for mn in tok_demand.get("cloud_models", []):
                mc = tok_demand.get("models_cost", {}).get(mn, {})
                total_row.append(_usd(mc.get("total", 0)))
            w.writerow(total_row)

        if tok_demand.get("codegen_seat_savings", 0) > 0:
            _section(w, "Codegen Seat Savings")
            w.writerow(["Tool", tok_demand.get("codegen_tool", "")])
            w.writerow(["Developer Seats", tok_demand.get("dev_seats", 0)])
            w.writerow(["Monthly Seat Cost", f"${tok_demand.get('seat_cost_per_mo', 0)}/seat"])
            w.writerow([f"Total Savings over {term} Years", _usd(tok_demand["codegen_seat_savings"])])

    # ── Methodology ──
    _section(w, "Methodology Disclosure")
    w.writerow([tco.methodology_disclosure.replace("\n", " | ")])

    return buf.getvalue().encode("utf-8")


def generate_consumption_csv(
    gl,
    cloud_services: Optional[List[Dict]] = None,
    tokenomics=None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    """Generate flat CSV export for Consumption OpEx TCO analysis."""
    buf = io.StringIO()
    w = csv.writer(buf)
    today = date.today().isoformat()

    w.writerow(["Private AI Platform — Consumption TCO Analysis"])
    w.writerow(["Generated", today])
    w.writerow(["Subscription Term", f"{gl.term_years} years"])
    w.writerow(["Cloud Comparison", gl.provider])
    w.writerow(["Pricing Model", "Consumption OpEx (consumption-based)"])

    _section(w, "Consumption Headline Metrics")
    w.writerow(["Metric", "Value"])
    w.writerow(["Consumption GPU/hr Rate", f"${gl.gpu_hr_rate:.4f}"])
    w.writerow(["Committed Utilization", _pct(gl.committed_utilization_pct * 100)])
    w.writerow(["GPU Count", gl.gpu_count])
    w.writerow(["Monthly Payment", _usd(gl.monthly_payment)])
    w.writerow([f"{gl.term_years}-Year TCV", _usd(gl.tcv)])
    if gl.colo_total > 0:
        w.writerow([f"Colocation ({gl.term_years}yr)", _usd(gl.colo_total)])
    w.writerow([f"TCV (incl. Colo)", _usd(gl.tcv_with_colo)])
    w.writerow([f"{gl.provider} {gl.term_years}-Year Equivalent", _usd(gl.cloud_total)])
    if gl.cloud_egress_total > 0:
        w.writerow([f"Cloud Egress ({gl.term_years}yr)", _usd(gl.cloud_egress_total)])
    w.writerow(["Gross Savings vs Cloud", _usd(gl.savings_vs_cloud_gross)])
    w.writerow(["Gross Savings %", _pct(gl.savings_vs_cloud_pct)])
    w.writerow(["Effective $/GPU-hr (Consumption)", f"${gl.cost_per_gpu_hr_effective:.4f}"])
    w.writerow(["Cloud $/GPU-hr (for reference)", f"${gl.cloud_gpu_hr_rate:.4f}"])
    if gl.breakeven_utilization_pct is not None:
        w.writerow(["Break-even Committed Utilization", _pct(gl.breakeven_utilization_pct * 100)])

    if cloud_services:
        _section(w, "Cloud AI Spend — Line Items")
        w.writerow(["Category", "Service / Instance", "Provider", "Billing Model", "Monthly ($)"])
        for svc in cloud_services:
            w.writerow([
                svc.get("category", ""), svc.get("service", ""),
                svc.get("provider", ""), svc.get("pricing_model", ""),
                svc.get("monthly_usd", 0),
            ])
        w.writerow(["", "TOTAL", "", "", sum(s.get("monthly_usd", 0) for s in cloud_services)])

    if tokenomics and tok_demand:
        _section(w, "Token Economics")
        w.writerow(["Platform Consumption / 1M Tokens", f"${tokenomics.platform_cost_per_1m_tokens:.2f}"])
        w.writerow(["Platform @ 50% util / 1M", f"${tokenomics.platform_cost_at_50pct_util:.2f}"])
        w.writerow(["Platform @ 70% util / 1M", f"${tokenomics.platform_cost_at_70pct_util:.2f}"])
        w.writerow(["Platform @ 90% util / 1M", f"${tokenomics.platform_cost_at_90pct_util:.2f}"])

    _section(w, "Methodology Disclosure")
    w.writerow([gl.methodology_disclosure.replace("\n", " | ")])

    return buf.getvalue().encode("utf-8")
