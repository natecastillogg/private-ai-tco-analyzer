import io
from datetime import date
from typing import Optional, List, Dict

from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image as RLImage, HRFlowable, KeepTogether, PageBreak,
)
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

# ── Theme colors ──
BRAND_GREEN  = colors.HexColor("#0099FF")
BRAND_NAVY   = colors.HexColor("#263040")
BRAND_TEAL   = colors.HexColor("#2B4A7A")
BRAND_LGREY  = colors.HexColor("#F2F2F2")
BRAND_MGREY  = colors.HexColor("#E2E8F0")
BRAND_DGREY  = colors.HexColor("#4A5568")
BRAND_BGREY  = colors.HexColor("#9AAFBA")
BRAND_ORANGE = colors.HexColor("#FF6B35")
C_WHITE    = colors.white
C_BLACK    = colors.HexColor("#263040")

# ── Page geometry ──
W, H        = LETTER           # 612 × 792 pts
L_MARGIN    = 0.55 * inch
R_MARGIN    = 0.55 * inch
T_MARGIN    = 0.85 * inch      # space below header band
B_MARGIN    = 0.55 * inch      # space above footer band
HEADER_H    = 0.55 * inch
FOOTER_H    = 0.38 * inch
CONTENT_W   = W - L_MARGIN - R_MARGIN   # ≈ 7.4 in

# ── Styles ──
_SS = getSampleStyleSheet()

def _style(name, parent="Normal", **kw):
    return ParagraphStyle(name, parent=_SS[parent], **kw)

S_DOC_TITLE = _style("DocTitle",   fontName="Helvetica-Bold", fontSize=18, textColor=BRAND_NAVY,  spaceAfter=4)
S_DOC_SUB   = _style("DocSub",     fontName="Helvetica",      fontSize=10, textColor=BRAND_DGREY, spaceAfter=2)
S_SECTION   = _style("Section",    fontName="Helvetica-Bold", fontSize=11, textColor=BRAND_NAVY,  spaceBefore=12, spaceAfter=4)
S_SUBSECT   = _style("SubSection", fontName="Helvetica-Bold", fontSize=9,  textColor=BRAND_TEAL,  spaceBefore=8,  spaceAfter=3)
S_BODY      = _style("Body",       fontName="Helvetica",      fontSize=8,  textColor=C_BLACK,   spaceAfter=2,   leading=12)
S_NOTE      = _style("Note",       fontName="Helvetica-Oblique", fontSize=7, textColor=BRAND_DGREY, spaceAfter=4)
S_CAPTION   = _style("Caption",    fontName="Helvetica-Oblique", fontSize=7.5, textColor=BRAND_DGREY, spaceBefore=2, spaceAfter=6)
S_MONO      = _style("Mono",       fontName="Courier",        fontSize=7,  textColor=C_BLACK,   leading=10)

# Table cell styles (as Paragraph styles for rich cell content)
S_TH = _style("TH", fontName="Helvetica-Bold", fontSize=8, textColor=C_WHITE,   alignment=TA_LEFT)
S_TH_R = _style("THR", fontName="Helvetica-Bold", fontSize=8, textColor=C_WHITE, alignment=TA_RIGHT)
S_TD = _style("TD", fontName="Helvetica",      fontSize=8, textColor=C_BLACK,   alignment=TA_LEFT)
S_TD_R = _style("TDR", fontName="Helvetica",   fontSize=8, textColor=C_BLACK,   alignment=TA_RIGHT)
S_TD_B = _style("TDB", fontName="Helvetica-Bold", fontSize=8, textColor=BRAND_NAVY, alignment=TA_LEFT)
S_TD_BR = _style("TDBR", fontName="Helvetica-Bold", fontSize=8, textColor=BRAND_NAVY, alignment=TA_RIGHT)

# ── Table style builders ──

def _table_style(n_data_rows: int, has_total: bool = False, col_aligns=None) -> TableStyle:
    cmds = [
        # Header
        ("BACKGROUND",   (0, 0), (-1, 0), BRAND_NAVY),
        ("TEXTCOLOR",    (0, 0), (-1, 0), C_WHITE),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING",(0, 0), (-1, 0), 6),
        ("TOPPADDING",   (0, 0), (-1, 0), 6),
        ("LINEBELOW",    (0, 0), (-1, 0), 1.5, BRAND_GREEN),
        # Data rows
        ("FONTNAME",     (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE",     (0, 1), (-1, -1), 8),
        ("TOPPADDING",   (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING",(0, 1), (-1, -1), 5),
        ("GRID",         (0, 1), (-1, -1), 0.25, BRAND_MGREY),
        # Alternating row fill
        *[("BACKGROUND", (0, r), (-1, r), BRAND_LGREY if r % 2 == 0 else C_WHITE)
          for r in range(1, n_data_rows + 1)],
    ]
    if has_total:
        cmds += [
            ("BACKGROUND",   (0, -1), (-1, -1), BRAND_TEAL),
            ("TEXTCOLOR",    (0, -1), (-1, -1), C_WHITE),
            ("FONTNAME",     (0, -1), (-1, -1), "Helvetica-Bold"),
            ("LINEABOVE",    (0, -1), (-1, -1), 1.0, BRAND_GREEN),
        ]
    return TableStyle(cmds)


def _usd(v):  return f"${v:,.0f}"
def _usd2(v): return f"${v:,.2f}"
def _pct(v):  return f"{v:.1f}%"
def _mo(v):   return f"{v:.1f} mo" if v < 900 else "> term"


# ── Page header / footer ──

def _draw_page(canvas, doc):
    canvas.saveState()

    # Header band
    canvas.setFillColor(BRAND_NAVY)
    canvas.rect(0, H - HEADER_H, W, HEADER_H, fill=True, stroke=False)

    # Green accent line
    canvas.setFillColor(BRAND_GREEN)
    canvas.rect(0, H - HEADER_H - 2, W, 2, fill=True, stroke=False)

    # Header left: brand label
    canvas.setFillColor(BRAND_GREEN)
    canvas.setFont("Helvetica-Bold", 6.5)
    canvas.drawString(L_MARGIN, H - 0.27 * inch, "PRIVATE AI PLATFORM")

    # Header right: doc title
    canvas.setFillColor(C_WHITE)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(W - R_MARGIN, H - 0.27 * inch, "TCO ANALYSIS")

    # Footer band
    canvas.setFillColor(BRAND_NAVY)
    canvas.rect(0, 0, W, FOOTER_H, fill=True, stroke=False)

    # Footer left: confidential
    canvas.setFillColor(BRAND_BGREY)
    canvas.setFont("Helvetica", 6.5)
    canvas.drawString(L_MARGIN, 0.14 * inch, "ILLUSTRATIVE DEMO — NOT A QUOTE")

    # Footer right: page number
    canvas.setFillColor(C_WHITE)
    canvas.drawRightString(W - R_MARGIN, 0.14 * inch, f"Page {doc.page}")

    canvas.restoreState()


# ── Chart embedding helper ──

def _chart_image(charts: dict, key: str, width: float, aspect: float):
    """Return an RLImage flowable for a chart, or None if unavailable."""
    png = (charts or {}).get(key)
    if not png:
        return None
    h = width * aspect
    return RLImage(io.BytesIO(png), width=width, height=h)


_ASPECT = {
    "tco_bar":            280 / 1050,
    "cumulative_spend":   300 / 1050,
    "value_drivers":      0.26,
    "cost_waterfall":     320 / 1050,
    "tokenomics":         280 / 1050,
    "consumption_cumulative": 300 / 1050,
}


# ── Section divider ──

def _hr():
    return HRFlowable(width="100%", thickness=0.5, color=BRAND_MGREY, spaceAfter=6, spaceBefore=4)


def _green_rule():
    return HRFlowable(width="100%", thickness=1.5, color=BRAND_GREEN, spaceAfter=8, spaceBefore=2)


# ──────────────────────────────────────────────────────────────────────────────
# CapEx PDF
# ──────────────────────────────────────────────────────────────────────────────

def generate_pdf(
    config_name: str,
    subscription_years: int,
    tco,
    hyperscaler,
    tokenomics=None,
    electricity_kwh_usd=None,
    pue=None,
    gpu_ops_ftes: int = 0,
    charts: Optional[Dict] = None,
    cloud_services: Optional[List[Dict]] = None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=L_MARGIN,
        rightMargin=R_MARGIN,
        topMargin=T_MARGIN,
        bottomMargin=B_MARGIN,
        title=f"Private AI Platform TCO Analysis — {config_name}",
        author="Private AI Platform",
    )

    term = subscription_years
    # TCO comparison names the cloud provider; token-economics sections name the model.
    provider = getattr(tco, "cloud_provider_label", None) or hyperscaler.provider
    today = date.today().strftime("%B %d, %Y")
    story = []

    # ── Cover block ──
    story.append(Paragraph(f"Private AI Platform", S_NOTE))
    story.append(Paragraph(f"TCO Analysis — {term}-Year CapEx", S_DOC_TITLE))
    story.append(Paragraph(config_name, S_DOC_SUB))
    story.append(Paragraph(f"Generated {today}  ·  Compared against {provider}", S_NOTE))
    story.append(_green_rule())

    # ── Headline Metrics table ──
    story.append(Paragraph("TCO Headline Metrics", S_SECTION))

    rate_note = "Public API rate card"
    headline_data = [
        ["Metric", "Platform", provider, "DIY Build"],
        [f"{term}-Year Total",        _usd(tco.platform_3yr_total),        _usd(tco.cloud_3yr_total),   _usd(tco.diy_3yr_total)],
        ["Monthly Equivalent",         _usd(tco.platform_monthly_equivalent), "—",                       "—"],
        ["Effective $/GPU-hr",         _usd2(tco.platform_cost_per_gpu_hr), _usd2(hyperscaler.gpu_hr_equivalent), _usd2(tco.diy_cost_per_gpu_hr)],
        ["Gross Savings vs Cloud",     _usd(tco.savings_vs_cloud_gross) + f"  ({_pct(tco.savings_vs_cloud_gross_pct)})", "—", "—"],
        ["Adjusted Savings vs Cloud",  _usd(tco.savings_vs_cloud_adjusted) + f"  ({_pct(tco.savings_vs_cloud_adjusted_pct)})", "—", "—"],
        ["Savings vs DIY",             _usd(tco.savings_vs_diy) + f"  ({_pct(tco.savings_vs_diy_pct)})", "—", "—"],
        ["Payback Period",             _mo(tco.payback_months),          "—",                        "—"],
    ]
    col_w = [CONTENT_W * 0.38, CONTENT_W * 0.22, CONTENT_W * 0.22, CONTENT_W * 0.18]
    t = Table(headline_data, colWidths=col_w)
    t.setStyle(_table_style(len(headline_data) - 1))
    t.setStyle(TableStyle([
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
    ]))
    story.append(t)
    story.append(Paragraph(f"Cloud rates: {rate_note}  ·  {hyperscaler.fetch_timestamp}  ·  Management overhead: {'15%' if gpu_ops_ftes >= 3 else '20%' if gpu_ops_ftes >= 1 else '25%'} (illustrative assumptions)", S_NOTE))

    # ── TCO Bar chart ──
    img = _chart_image(charts, "tco_bar", CONTENT_W, _ASPECT["tco_bar"])
    if img:
        story.append(Spacer(1, 8))
        story.append(Paragraph(f"Comparison: Platform vs {provider} vs DIY Build", S_SUBSECT))
        story.append(img)
        story.append(Paragraph(f"All figures in USD over {term}-year subscription term. Platform bars may stack base infrastructure and colocation if applicable.", S_CAPTION))

    # ── Cumulative Spend ──
    img = _chart_image(charts, "cumulative_spend", CONTENT_W, _ASPECT["cumulative_spend"])
    if img:
        story.append(Spacer(1, 6))
        story.append(Paragraph("Cumulative Spend Over Term", S_SUBSECT))
        story.append(img)
        story.append(Paragraph(
            "Platform: hardware capex at month 0, remaining subscription costs amortized monthly. "
            "Cloud: pure monthly OPEX. DIY: hardware + engineering upfront, then monthly ongoing.",
            S_CAPTION
        ))

    story.append(_hr())

    # ── Platform Cost Breakdown ──
    story.append(Paragraph("Platform Cost Breakdown", S_SECTION))
    breakdown_data = [["Line Item", "Amount", "% of Total"]]
    items = [
        ("Hardware (estimated)",    tco.platform_hardware_cost),
    ]
    if tco.platform_expansion_cost > 0:
        items.append(("Expansion Rack(s)",     tco.platform_expansion_cost))
    items += [
        (f"Software ({term}yr)",    tco.platform_software_3yr),
        (f"Power & Cooling ({term}yr)", tco.platform_power_3yr),
        (f"Support ({term}yr)",     tco.platform_support_3yr),
    ]
    if tco.colo_3yr > 0:
        items.append((f"Colocation ({term}yr)", tco.colo_3yr))
    if getattr(tco, "platform_fte_3yr", 0.0) > 0:
        items.append((f"GPU Ops Labor ({term}yr)", tco.platform_fte_3yr))
    items.append(("Residual Value (credit)", -tco.platform_residual_value))

    for lbl, val in items:
        pct = (val / tco.platform_3yr_total * 100) if tco.platform_3yr_total else 0
        breakdown_data.append([lbl, _usd(val), f"{pct:.1f}%"])
    breakdown_data.append([f"TOTAL ({term}yr)", _usd(tco.platform_3yr_total), "100%"])

    col_w2 = [CONTENT_W * 0.56, CONTENT_W * 0.26, CONTENT_W * 0.18]
    t2 = Table(breakdown_data, colWidths=col_w2)
    t2.setStyle(_table_style(len(breakdown_data) - 2, has_total=True))
    t2.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
    story.append(t2)

    # ── Cost Waterfall ──
    img = _chart_image(charts, "cost_waterfall", CONTENT_W, _ASPECT["cost_waterfall"])
    if img:
        story.append(Spacer(1, 6))
        story.append(img)
        story.append(Paragraph("Platform total-cost-of-ownership build-up: subscription, expansion, colocation, and power, net of residual value credit.", S_CAPTION))

    story.append(_hr())

    # ── Savings Value Drivers ──
    img = _chart_image(charts, "value_drivers", CONTENT_W, _ASPECT["value_drivers"])
    if img:
        story.append(Paragraph("Savings Value Drivers", S_SECTION))
        story.append(img)
        story.append(Paragraph(
            "Gross savings decomposed into compute avoidance, data transfer elimination, and net after IT management overhead (illustrative assumptions).",
            S_CAPTION
        ))
        story.append(_hr())

    # ── GPU/Hr Economics ──
    story.append(Paragraph("GPU / Hour Economics", S_SECTION))
    gpu_data = [
        ["Scenario", f"{term}-Year Total", "GPU Hours", "$/GPU Hour"],
        ["Platform (Amortized)",         _usd(tco.platform_3yr_total),   f"{tco.platform_gpu_hours_3yr:,.0f}",  _usd2(tco.platform_cost_per_gpu_hr)],
        [f"{provider} (Public Rate)", _usd(tco.cloud_3yr_total), f"{tco.cloud_gpu_hours_3yr:,.0f}", _usd2(hyperscaler.gpu_hr_equivalent)],
        ["DIY Build",                _usd(tco.diy_3yr_total),    f"{tco.diy_gpu_hours_3yr:,.0f}",   _usd2(tco.diy_cost_per_gpu_hr)],
    ]
    col_w3 = [CONTENT_W * 0.30, CONTENT_W * 0.24, CONTENT_W * 0.24, CONTENT_W * 0.22]
    t3 = Table(gpu_data, colWidths=col_w3)
    t3.setStyle(_table_style(3))
    t3.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
    story.append(t3)

    # ── Cloud Services ──
    if cloud_services:
        story.append(Spacer(1, 6))
        story.append(Paragraph("Cloud AI Spend — Line Items", S_SECTION))
        svc_data = [["Category", "Service / Instance", "Provider", "Billing", "Monthly"]]
        for svc in cloud_services:
            svc_data.append([
                svc.get("category", ""),
                svc.get("service", ""),
                svc.get("provider", ""),
                svc.get("pricing_model", ""),
                _usd(svc.get("monthly_usd", 0)),
            ])
        total_mo = sum(s.get("monthly_usd", 0) for s in cloud_services)
        svc_data.append(["", "TOTAL", "", "", _usd(total_mo)])
        col_ws = [CONTENT_W * 0.18, CONTENT_W * 0.30, CONTENT_W * 0.12, CONTENT_W * 0.22, CONTENT_W * 0.18]
        ts = Table(svc_data, colWidths=col_ws)
        ts.setStyle(_table_style(len(svc_data) - 2, has_total=True))
        ts.setStyle(TableStyle([("ALIGN", (4, 0), (4, -1), "RIGHT")]))
        story.append(ts)

    # ── Token Economics ──
    if tokenomics and tok_demand:
        story.append(PageBreak())
        story.append(Paragraph("Token Economics", S_SECTION))
        story.append(Paragraph(
            f"Platform subscription amortized to per-token cost at varying GPU utilization. "
            f"OSS models run at $0 marginal token cost. "
            f"Inference precision: {tok_demand.get('precision', 'FP16')} "
            f"({tok_demand.get('throughput_multiplier', 1.0)}× throughput multiplier).",
            S_BODY
        ))

        # Cost per 1M tokens table
        in_pct  = 1.0 - tokenomics.output_token_pct
        out_pct = tokenomics.output_token_pct
        tok_rows = [
            ["Scenario", "Cost / 1M Tokens", "Savings vs Primary Model"],
            ["Platform @ 50% util", f"${tokenomics.platform_cost_at_50pct_util:.2f}", ""],
            ["Platform @ 70% util", f"${tokenomics.platform_cost_at_70pct_util:.2f}", ""],
            ["Platform @ 90% util", f"${tokenomics.platform_cost_at_90pct_util:.2f}", ""],
        ]
        from data.constants import CLOUD_MODEL_PRICES
        primary_blended = tokenomics.cloud_cost_per_1m_tokens
        for mn in tok_demand.get("cloud_models", []):
            mp = CLOUD_MODEL_PRICES.get(mn)
            if mp:
                blended = mp["input"] * in_pct + mp["output"] * out_pct
                tok_rows.append([mn, f"${blended:.2f}", "Cloud API benchmark"])

        # Fill in savings for Platform rows
        for ri in range(1, 4):
            cost = float(tok_rows[ri][1].replace("$", ""))
            savings = primary_blended - cost
            pct = (savings / primary_blended * 100) if primary_blended else 0
            tok_rows[ri][2] = f"${savings:.2f}  ({pct:.0f}% vs primary model)"

        col_wt = [CONTENT_W * 0.36, CONTENT_W * 0.25, CONTENT_W * 0.39]
        tt = Table(tok_rows, colWidths=col_wt)
        tt.setStyle(_table_style(len(tok_rows) - 1))
        tt.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        story.append(tt)

        # Tokenomics chart
        img = _chart_image(charts, "tokenomics", CONTENT_W, _ASPECT["tokenomics"])
        if img:
            story.append(Spacer(1, 6))
            story.append(img)
            story.append(Paragraph(
                f"Cost per 1M tokens at 50%, 70%, and 90% GPU utilization vs selected cloud API models. "
                f"Output token ratio: {out_pct*100:.0f}% (workload-weighted).",
                S_CAPTION
            ))

        # Demand projection
        if tok_demand.get("yr1_tokens", 0) > 0:
            story.append(Spacer(1, 6))
            story.append(Paragraph("Projected Token Demand & Cloud Cost Trajectory", S_SUBSECT))
            n = tok_demand["subscription_years"]
            sel = tok_demand.get("cloud_models", [])
            models_cost = tok_demand.get("models_cost", {})

            dem_hdr = ["Year", "Token Volume"] + [mn[:20] for mn in sel]
            dem_data = [dem_hdr]
            for i in range(n):
                yr_tok = tok_demand.get(f"yr{i+1}_tokens", 0)
                row = [f"Year {i+1}", f"{yr_tok/1e9:.2f}B"]
                for mn in sel:
                    row.append(_usd(models_cost.get(mn, {}).get(f"yr{i+1}", 0)))
                dem_data.append(row)

            total_tok = sum(tok_demand.get(f"yr{i+1}_tokens", 0) for i in range(n))
            total_row = ["Total", f"{total_tok/1e9:.2f}B"]
            for mn in sel:
                total_row.append(_usd(models_cost.get(mn, {}).get("total", 0)))
            dem_data.append(total_row)

            ncols = len(dem_hdr)
            col_wd = [CONTENT_W / ncols] * ncols
            td = Table(dem_data, colWidths=col_wd)
            td.setStyle(_table_style(len(dem_data) - 2, has_total=True))
            td.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
            story.append(td)

            growth = tok_demand.get("annual_growth_rate", 0)
            agentic_mult = tok_demand.get("agentic_multiplier", 1)
            agentic_pct  = tok_demand.get("agentic_pct", 0)
            story.append(Paragraph(
                f"Token demand grows at {growth*100:.0f}%/yr compounded.  "
                f"Agentic multiplier: {agentic_mult}× at {agentic_pct*100:.0f}% of workload.  "
                f"OSS private models on Platform: $0/token.",
                S_NOTE
            ))

        if tok_demand.get("codegen_seat_savings", 0) > 0:
            story.append(Spacer(1, 4))
            story.append(Paragraph(
                f"<b>Codegen seat savings:</b> {tok_demand['dev_seats']} devs × "
                f"${tok_demand['seat_cost_per_mo']}/seat/mo ({tok_demand['codegen_tool']}) = "
                f"<b>{_usd(tok_demand['codegen_seat_savings'])}</b> eliminated over {term} years.",
                S_BODY
            ))

    story.append(PageBreak())

    # ── Reference Range Check ──
    story.append(Paragraph("Reference Range Check", S_SECTION))
    story.append(Paragraph(tco.reference_cloud_savings_sanity_note, S_BODY))
    story.append(Paragraph(tco.reference_diy_savings_sanity_note, S_BODY))
    story.append(_hr())

    # ── Methodology Disclosure ──
    story.append(Paragraph("Methodology Disclosure", S_SECTION))
    story.append(Paragraph(
        "The following disclosure accompanies this analysis and should be reviewed by the customer before relying on any figures.",
        S_NOTE
    ))
    for line in tco.methodology_disclosure.split("\n"):
        if not line.strip():
            story.append(Spacer(1, 4))
        elif line.startswith("METHODOLOGY"):
            story.append(Paragraph(line, S_SUBSECT))
        elif line.startswith("  •"):
            story.append(Paragraph(f"&nbsp;&nbsp;&nbsp;{line.strip()}", S_BODY))
        else:
            story.append(Paragraph(line, S_BODY))

    doc.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    return buf.getvalue()


# ──────────────────────────────────────────────────────────────────────────────
# Consumption PDF
# ──────────────────────────────────────────────────────────────────────────────

def generate_consumption_pdf(
    config_name: str,
    subscription_years: int,
    gl,
    tokenomics=None,
    charts: Optional[Dict] = None,
    cloud_services: Optional[List[Dict]] = None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=L_MARGIN,
        rightMargin=R_MARGIN,
        topMargin=T_MARGIN,
        bottomMargin=B_MARGIN,
        title=f"Private AI Platform Consumption TCO — {config_name}",
        author="Private AI Platform",
    )

    term = subscription_years
    today = date.today().strftime("%B %d, %Y")
    story = []

    story.append(Paragraph("Private AI Platform", S_NOTE))
    story.append(Paragraph(f"Consumption TCO Analysis — {term}-Year OpEx", S_DOC_TITLE))
    story.append(Paragraph(config_name, S_DOC_SUB))
    story.append(Paragraph(f"Generated {today}  ·  Compared against {gl.provider}", S_NOTE))
    story.append(_green_rule())

    # ── Headline Metrics ──
    story.append(Paragraph("Consumption Headline Metrics", S_SECTION))
    gl_data = [
        ["Metric", "Value", "Details"],
        ["GPU Count",                      str(gl.gpu_count),                          "From selected Platform config"],
        ["Consumption GPU/hr Rate",           f"${gl.gpu_hr_rate:.4f}",                   "From vendor estimate"],
        ["Committed Utilization",           f"{gl.committed_utilization_pct*100:.0f}%", "Contracted billing tier"],
        ["Monthly Payment",                 _usd(gl.monthly_payment),                   f"{gl.gpu_count} × 730 hr/mo × {gl.committed_utilization_pct*100:.0f}% × ${gl.gpu_hr_rate:.4f}"],
        [f"{term}-Year TCV",                _usd(gl.tcv),                               f"Monthly × {term*12} months"],
    ]
    if gl.colo_total > 0:
        gl_data.append([f"Colocation ({term}yr)", _usd(gl.colo_total), "Added to TCV"])
    gl_data.append([f"TCV incl. Colo", _usd(gl.tcv_with_colo), "Total customer commitment"])
    gl_data.append([f"{gl.provider} Equivalent", _usd(gl.cloud_total), "Comparable cloud spend"])
    if gl.cloud_egress_total > 0:
        gl_data.append([f"Cloud Egress ({term}yr)", _usd(gl.cloud_egress_total), "Platform: $0 (private network)"])
    gl_data.append(["Gross Savings vs Cloud", _usd(gl.savings_vs_cloud_gross) + f"  ({_pct(gl.savings_vs_cloud_pct)})", "No mgmt overhead — Consumption is fully managed"])
    gl_data.append(["Effective $/GPU-hr", f"${gl.cost_per_gpu_hr_effective:.4f}", "Contracted Consumption rate"])
    if gl.breakeven_utilization_pct:
        gl_data.append(["Break-even Committed Util", f"{gl.breakeven_utilization_pct*100:.0f}%", "Consumption = cloud cost at this utilization"])

    col_w = [CONTENT_W * 0.30, CONTENT_W * 0.22, CONTENT_W * 0.48]
    tg = Table(gl_data, colWidths=col_w)
    tg.setStyle(_table_style(len(gl_data) - 1))
    tg.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]))
    story.append(tg)

    # ── Cumulative spend chart ──
    img = _chart_image(charts, "consumption_cumulative", CONTENT_W, _ASPECT["consumption_cumulative"])
    if img:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Cumulative Spend: Consumption vs Cloud", S_SUBSECT))
        story.append(img)
        story.append(Paragraph(
            "Consumption is pure OpEx — linear monthly payments from day one. No upfront capital.",
            S_CAPTION
        ))

    # ── Cloud Services ──
    if cloud_services:
        story.append(_hr())
        story.append(Paragraph("Cloud AI Spend — Line Items", S_SECTION))
        svc_data = [["Category", "Service / Instance", "Provider", "Billing", "Monthly"]]
        for svc in cloud_services:
            svc_data.append([
                svc.get("category", ""), svc.get("service", ""),
                svc.get("provider", ""), svc.get("pricing_model", ""),
                _usd(svc.get("monthly_usd", 0)),
            ])
        total_mo = sum(s.get("monthly_usd", 0) for s in cloud_services)
        svc_data.append(["", "TOTAL", "", "", _usd(total_mo)])
        col_ws = [CONTENT_W * 0.18, CONTENT_W * 0.30, CONTENT_W * 0.12, CONTENT_W * 0.22, CONTENT_W * 0.18]
        ts = Table(svc_data, colWidths=col_ws)
        ts.setStyle(_table_style(len(svc_data) - 2, has_total=True))
        ts.setStyle(TableStyle([("ALIGN", (4, 0), (4, -1), "RIGHT")]))
        story.append(ts)

    # ── Token Economics ──
    if tokenomics and tok_demand:
        story.append(_hr())
        story.append(Paragraph("Token Economics", S_SECTION))

        in_pct  = 1.0 - tokenomics.output_token_pct
        out_pct = tokenomics.output_token_pct
        from data.constants import CLOUD_MODEL_PRICES
        tok_rows = [["Scenario", "Cost / 1M Tokens"]]
        tok_rows += [
            ["Platform Consumption @ 50% util", f"${tokenomics.platform_cost_at_50pct_util:.2f}"],
            ["Platform Consumption @ 70% util", f"${tokenomics.platform_cost_at_70pct_util:.2f}"],
            ["Platform Consumption @ 90% util", f"${tokenomics.platform_cost_at_90pct_util:.2f}"],
        ]
        for mn in tok_demand.get("cloud_models", []):
            mp = CLOUD_MODEL_PRICES.get(mn)
            if mp:
                tok_rows.append([mn, f"${mp['input']*in_pct + mp['output']*out_pct:.2f}"])

        col_wt = [CONTENT_W * 0.65, CONTENT_W * 0.35]
        tt = Table(tok_rows, colWidths=col_wt)
        tt.setStyle(_table_style(len(tok_rows) - 1))
        tt.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        story.append(tt)

        img = _chart_image(charts, "tokenomics", CONTENT_W, _ASPECT["tokenomics"])
        if img:
            story.append(Spacer(1, 6))
            story.append(img)
            story.append(Paragraph(
                f"Cost per 1M tokens at varying GPU utilization vs cloud API models. Output ratio: {out_pct*100:.0f}%.",
                S_CAPTION
            ))

    story.append(PageBreak())
    story.append(Paragraph("Methodology Disclosure", S_SECTION))
    for line in gl.methodology_disclosure.split("\n"):
        if not line.strip():
            story.append(Spacer(1, 4))
        elif line.startswith("CONSUMPTION"):
            story.append(Paragraph(line, S_SUBSECT))
        elif line.startswith("  ") or line.startswith("No ") or line.startswith("Monthly"):
            story.append(Paragraph(line, S_BODY))
        else:
            story.append(Paragraph(line, S_BODY))

    doc.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    return buf.getvalue()
