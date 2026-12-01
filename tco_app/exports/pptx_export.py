import io
from datetime import date
from typing import Optional, List, Dict

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

# ── Theme colors ──
BRAND_GREEN  = RGBColor(0x00, 0x99, 0xFF)
BRAND_NAVY   = RGBColor(0x26, 0x30, 0x40)
BRAND_TEAL   = RGBColor(0x2B, 0x4A, 0x7A)
BRAND_LGREY  = RGBColor(0xF2, 0xF2, 0xF2)
BRAND_MGREY  = RGBColor(0xE2, 0xE8, 0xF0)
BRAND_DGREY  = RGBColor(0x4A, 0x55, 0x68)
BRAND_BGREY  = RGBColor(0x9A, 0xAF, 0xBA)
BRAND_ORANGE = RGBColor(0xFF, 0x6B, 0x35)
C_WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
C_BLACK    = RGBColor(0x26, 0x30, 0x40)

# ── Slide geometry (16:9 widescreen) ──
SLIDE_W = Inches(13.33)
SLIDE_H = Inches(7.50)

HEADER_H  = Inches(0.75)
FOOTER_H  = Inches(0.35)
SIDE_PAD  = Inches(0.55)
TOP_PAD   = HEADER_H + Inches(0.20)
CONT_W    = SLIDE_W - 2 * SIDE_PAD   # ≈ 12.23"
CONT_H    = SLIDE_H - TOP_PAD - FOOTER_H - Inches(0.15)

# Chart aspect ratios (height/width at render time)
_ASPECT = {
    "tco_bar":              280 / 1050,
    "cumulative_spend":     300 / 1050,
    "value_drivers":        0.26,
    "cost_waterfall":       320 / 1050,
    "tokenomics":           280 / 1050,
    "consumption_cumulative": 300 / 1050,
}


# ──────────────────────────────────────────────────────────────────────────────
# Slide chrome helpers
# ──────────────────────────────────────────────────────────────────────────────

def _new_prs() -> Presentation:
    prs = Presentation()
    prs.slide_width  = SLIDE_W
    prs.slide_height = SLIDE_H
    return prs


def _blank_slide(prs: Presentation):
    return prs.slides.add_slide(prs.slide_layouts[6])  # Blank layout


def _add_rect(slide, left, top, width, height, fill_rgb, line_rgb=None):
    shape = slide.shapes.add_shape(1, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_rgb
    if line_rgb:
        shape.line.color.rgb = line_rgb
        shape.line.width = Pt(0.5)
    else:
        shape.line.fill.background()
    return shape


def _add_textbox(slide, left, top, width, height, text, font_size=Pt(10),
                 bold=False, color=C_WHITE, align=PP_ALIGN.LEFT, wrap=True):
    txb = slide.shapes.add_textbox(left, top, width, height)
    txb.text_frame.word_wrap = wrap
    p = txb.text_frame.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = font_size
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"
    return txb


def _chrome(slide, title: str, slide_num: int = 0, subtitle: str = ""):
    """Add header bar, accent line, footer, and slide title to any slide."""
    # Header band — full width
    _add_rect(slide, 0, 0, SLIDE_W, HEADER_H, BRAND_NAVY)

    # Green accent line at bottom of header
    _add_rect(slide, 0, HEADER_H - Inches(0.04), SLIDE_W, Inches(0.04), BRAND_GREEN)

    # Brand label — top left
    _add_textbox(slide,
                 SIDE_PAD, Inches(0.10), Inches(5), Inches(0.28),
                 "PRIVATE AI PLATFORM",
                 font_size=Pt(7), bold=True, color=BRAND_GREEN)

    # Slide title — left of header
    _add_textbox(slide,
                 SIDE_PAD, Inches(0.36), Inches(9.5), Inches(0.35),
                 title,
                 font_size=Pt(14), bold=True, color=C_WHITE)

    # Subtitle — right side of header (small)
    if subtitle:
        _add_textbox(slide,
                     SLIDE_W - SIDE_PAD - Inches(4.5), Inches(0.38),
                     Inches(4.5), Inches(0.30),
                     subtitle,
                     font_size=Pt(9), bold=False, color=BRAND_BGREY, align=PP_ALIGN.RIGHT)

    # Footer band
    footer_top = SLIDE_H - FOOTER_H
    _add_rect(slide, 0, footer_top, SLIDE_W, FOOTER_H, BRAND_NAVY)

    _add_textbox(slide,
                 SIDE_PAD, footer_top + Inches(0.07), Inches(8), Inches(0.24),
                 "ILLUSTRATIVE DEMO — NOT A QUOTE",
                 font_size=Pt(7), color=BRAND_BGREY)

    if slide_num > 0:
        _add_textbox(slide,
                     SLIDE_W - SIDE_PAD - Inches(1.0), footer_top + Inches(0.07),
                     Inches(1.0), Inches(0.24),
                     str(slide_num),
                     font_size=Pt(7), color=C_WHITE, align=PP_ALIGN.RIGHT)


def _add_chart_image(slide, png_bytes: bytes, left, top, width, aspect: float):
    height = width * aspect
    if height > CONT_H:
        height = CONT_H
        width  = height / aspect
    slide.shapes.add_picture(io.BytesIO(png_bytes), left, top, width, height)
    return height


def _add_metric_card(slide, left, top, width, height,
                     label: str, value: str, delta: str = "", delta_pos: bool = True):
    """Render a KPI card: white box, green top border, label, value, optional delta."""
    # Card background
    card = _add_rect(slide, left, top, width, height, C_WHITE)
    card.line.color.rgb = BRAND_MGREY
    card.line.width = Pt(0.5)

    # Green top accent
    _add_rect(slide, left, top, width, Pt(4), BRAND_GREEN)

    # Label
    _add_textbox(slide,
                 left + Inches(0.12), top + Inches(0.16),
                 width - Inches(0.24), Inches(0.28),
                 label.upper(),
                 font_size=Pt(7.5), bold=True, color=BRAND_DGREY)

    # Value
    _add_textbox(slide,
                 left + Inches(0.12), top + Inches(0.42),
                 width - Inches(0.24), Inches(0.55),
                 value,
                 font_size=Pt(20), bold=True, color=BRAND_NAVY)

    # Delta (optional)
    if delta:
        delta_color = BRAND_GREEN if delta_pos else BRAND_ORANGE
        _add_textbox(slide,
                     left + Inches(0.12), top + height - Inches(0.32),
                     width - Inches(0.24), Inches(0.28),
                     delta,
                     font_size=Pt(9), bold=True, color=delta_color)


def _add_table(slide, left, top, width, rows: List[List[str]], col_widths=None):
    """
    Add a styled table. First row is treated as header.
    col_widths: list of fractions that sum to 1.0
    """
    if not rows:
        return
    n_cols = len(rows[0])
    n_rows = len(rows)

    if col_widths is None:
        col_widths = [1.0 / n_cols] * n_cols

    col_w_emu = [int(width * f) for f in col_widths]
    row_h = Inches(0.32)

    tbl = slide.shapes.add_table(n_rows, n_cols, left, top, width, row_h * n_rows).table
    tbl.first_row = True

    # Set column widths
    for ci, cw in enumerate(col_w_emu):
        tbl.columns[ci].width = cw

    for ri, row in enumerate(rows):
        for ci, cell_text in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.text = str(cell_text) if cell_text is not None else ""
            tf = cell.text_frame
            tf.word_wrap = False
            para = tf.paragraphs[0]

            # Alignment: first col left, rest right
            para.alignment = PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.RIGHT

            run = para.runs[0] if para.runs else para.add_run()
            run.font.name = "Calibri"
            run.font.size = Pt(8.5) if ri > 0 else Pt(9)

            if ri == 0:
                # Header row
                run.font.bold = True
                run.font.color.rgb = C_WHITE
                cell.fill.solid()
                cell.fill.fore_color.rgb = BRAND_NAVY
            elif ri == n_rows - 1 and any(kw in (rows[0][0] or "").lower() for kw in ["total", "metric"]):
                # Last row total styling — only if header says it's a summary
                run.font.bold = True
                run.font.color.rgb = C_WHITE
                cell.fill.solid()
                cell.fill.fore_color.rgb = BRAND_TEAL
            else:
                run.font.bold = (ci == 0)
                run.font.color.rgb = BRAND_NAVY if ci == 0 else C_BLACK
                cell.fill.solid()
                cell.fill.fore_color.rgb = BRAND_LGREY if ri % 2 == 0 else C_WHITE


# ──────────────────────────────────────────────────────────────────────────────
# CapEx PPTX
# ──────────────────────────────────────────────────────────────────────────────

def generate_pptx(
    config_name: str,
    subscription_years: int,
    tco,
    hyperscaler,
    tokenomics=None,
    charts: Optional[Dict] = None,
    cloud_services: Optional[List[Dict]] = None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    prs = _new_prs()
    term = subscription_years
    # TCO comparison names the cloud provider; token-economics slides name the model.
    provider = getattr(tco, "cloud_provider_label", None) or hyperscaler.provider
    today = date.today().strftime("%B %d, %Y")
    charts = charts or {}

    def _usd(v): return f"${v:,.0f}"
    def _usd2(v): return f"${v:,.2f}"
    def _usd4(v): return f"${v:.4f}"
    def _pct(v): return f"{v:.1f}%"
    def _mo(v): return f"{v:.1f} months" if v < 900 else "> term"

    slide_num = 0

    # ── Slide 1: Cover ──────────────────────────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)

    # Full navy background
    _add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, BRAND_NAVY)

    # Green vertical accent bar (left edge)
    _add_rect(slide, 0, 0, Inches(0.18), SLIDE_H, BRAND_GREEN)

    # Green horizontal rule below middle
    _add_rect(slide, Inches(0.5), Inches(3.8), SLIDE_W - Inches(1.0), Pt(2), BRAND_GREEN)

    # "PRIVATE AI PLATFORM"
    _add_textbox(slide, Inches(0.6), Inches(1.8), Inches(10), Inches(0.5),
                 "PRIVATE AI PLATFORM",
                 font_size=Pt(13), bold=True, color=BRAND_GREEN)

    # Main title
    _add_textbox(slide, Inches(0.6), Inches(2.2), Inches(10), Inches(1.1),
                 "TCO Analysis",
                 font_size=Pt(38), bold=True, color=C_WHITE)

    # Config name
    _add_textbox(slide, Inches(0.6), Inches(3.3), Inches(10), Inches(0.5),
                 config_name,
                 font_size=Pt(14), bold=False, color=BRAND_BGREY)

    # Subtitle line
    _add_textbox(slide, Inches(0.6), Inches(4.0), Inches(10), Inches(0.4),
                 f"{term}-Year CapEx Subscription  ·  Compared against {provider}",
                 font_size=Pt(11), color=BRAND_BGREY)

    # Date
    _add_textbox(slide, Inches(0.6), Inches(4.5), Inches(8), Inches(0.35),
                 today, font_size=Pt(9), color=BRAND_DGREY)

    # Footer
    _add_textbox(slide, Inches(0.6), SLIDE_H - Inches(0.5), Inches(8), Inches(0.35),
                 "ILLUSTRATIVE DEMO — NOT A QUOTE",
                 font_size=Pt(7.5), color=BRAND_DGREY)

    # ── Slide 2: TCO Headline + KPI Cards ───────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)
    _chrome(slide, f"{term}-Year TCO Comparison", slide_num,
            subtitle=config_name)

    # 4 metric cards — evenly spaced
    card_w = Inches(2.8)
    card_h = Inches(1.35)
    card_y = TOP_PAD + Inches(0.12)
    card_gap = (CONT_W - 4 * card_w) / 3
    card_x = SIDE_PAD

    metrics = [
        (f"Platform {term}-Year Total",    _usd(tco.platform_3yr_total),           "", True),
        (f"vs {provider} (Gross)",     _usd(tco.savings_vs_cloud_gross),   _pct(tco.savings_vs_cloud_gross_pct), True),
        (f"vs {provider} (Adjusted)",  _usd(tco.savings_vs_cloud_adjusted),_pct(tco.savings_vs_cloud_adjusted_pct), True),
        ("Payback Period",             _mo(tco.payback_months),            "", True),
    ]

    for i, (lbl, val, delta, pos) in enumerate(metrics):
        x = SIDE_PAD + i * (card_w + card_gap)
        _add_metric_card(slide, x, card_y, card_w, card_h, lbl, val, delta, pos)

    # TCO bar chart below cards
    bar_png = charts.get("tco_bar")
    if bar_png:
        chart_top = card_y + card_h + Inches(0.2)
        remaining = SLIDE_H - FOOTER_H - Inches(0.1) - chart_top
        chart_h   = CONT_W * _ASPECT["tco_bar"]
        chart_h   = min(chart_h, remaining)
        chart_w   = chart_h / _ASPECT["tco_bar"]
        chart_x   = SIDE_PAD + (CONT_W - chart_w) / 2
        slide.shapes.add_picture(io.BytesIO(bar_png), chart_x, chart_top, chart_w, chart_h)

    # Note
    rate_note = "Public API rate card"
    _add_textbox(slide,
                 SIDE_PAD, SLIDE_H - FOOTER_H - Inches(0.28),
                 CONT_W, Inches(0.25),
                 f"{provider} rates: {rate_note}  ·  Management overhead applied per the illustrative assumptions",
                 font_size=Pt(7), color=BRAND_DGREY)

    # ── Slide 3: Cumulative Spend ────────────────────────────────────────────
    cumul_png = charts.get("cumulative_spend")
    if cumul_png:
        slide_num += 1
        slide = _blank_slide(prs)
        _chrome(slide, f"Cumulative Spend — {term * 12} Months", slide_num, subtitle=config_name)

        chart_top = TOP_PAD + Inches(0.15)
        chart_h = CONT_W * _ASPECT["cumulative_spend"]
        chart_h = min(chart_h, SLIDE_H - FOOTER_H - chart_top - Inches(0.4))
        chart_w = chart_h / _ASPECT["cumulative_spend"]
        chart_x = SIDE_PAD + (CONT_W - chart_w) / 2
        slide.shapes.add_picture(io.BytesIO(cumul_png), chart_x, chart_top, chart_w, chart_h)

        _add_textbox(slide,
                     SIDE_PAD, chart_top + chart_h + Inches(0.06),
                     CONT_W, Inches(0.30),
                     "Platform hardware as capex at month 0; remaining subscription costs amortized monthly. "
                     "Cloud accrues linearly. Vertical line = Platform payback crossover.",
                     font_size=Pt(8), color=BRAND_DGREY)

    # ── Slide 4: Savings Drivers + Waterfall ────────────────────────────────
    vd_png = charts.get("value_drivers")
    wf_png = charts.get("cost_waterfall")
    if vd_png or wf_png:
        slide_num += 1
        slide = _blank_slide(prs)
        _chrome(slide, "Savings Value Drivers & Cost Breakdown", slide_num, subtitle=config_name)

        chart_top = TOP_PAD + Inches(0.15)
        avail_h   = SLIDE_H - FOOTER_H - chart_top - Inches(0.3)

        if vd_png and wf_png:
            # Side-by-side layout
            half_w = CONT_W / 2 - Inches(0.12)
            # Value drivers — left
            vd_h = half_w * _ASPECT["value_drivers"]
            vd_h = min(vd_h, avail_h)
            slide.shapes.add_picture(io.BytesIO(vd_png), SIDE_PAD, chart_top, half_w, vd_h)
            # Waterfall — right
            wf_h = half_w * _ASPECT["cost_waterfall"]
            wf_h = min(wf_h, avail_h)
            wf_x = SIDE_PAD + half_w + Inches(0.24)
            slide.shapes.add_picture(io.BytesIO(wf_png), wf_x, chart_top, half_w, wf_h)
        elif vd_png:
            vd_h = CONT_W * _ASPECT["value_drivers"]
            vd_h = min(vd_h, avail_h)
            slide.shapes.add_picture(io.BytesIO(vd_png), SIDE_PAD, chart_top, CONT_W, vd_h)
        elif wf_png:
            wf_h = CONT_W * _ASPECT["cost_waterfall"]
            wf_h = min(wf_h, avail_h)
            slide.shapes.add_picture(io.BytesIO(wf_png), SIDE_PAD, chart_top, CONT_W, wf_h)

        _add_textbox(slide,
                     SIDE_PAD, SLIDE_H - FOOTER_H - Inches(0.28), CONT_W, Inches(0.25),
                     "Left: gross savings decomposed into compute avoidance, egress elimination, and net after IT management overhead.  "
                     "Right: Platform total-cost-of-ownership build-up — subscription, expansion, colocation, and power, net of hardware residual value.",
                     font_size=Pt(7), color=BRAND_DGREY)

    # ── Slide 5: GPU / Hour Economics ───────────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)
    _chrome(slide, "GPU / Hour Economics", slide_num, subtitle=config_name)

    gpu_rows = [
        ["Scenario", f"{term}-Year Total", "GPU Hours", "$/GPU Hour"],
        ["Platform (Amortized)",         _usd(tco.platform_3yr_total),   f"{tco.platform_gpu_hours_3yr:,.0f}",  _usd2(tco.platform_cost_per_gpu_hr)],
        [f"{provider} (Public Rate)", _usd(tco.cloud_3yr_total), f"{tco.cloud_gpu_hours_3yr:,.0f}", _usd2(hyperscaler.gpu_hr_equivalent)],
        ["DIY Build",                _usd(tco.diy_3yr_total),    f"{tco.diy_gpu_hours_3yr:,.0f}",   _usd2(tco.diy_cost_per_gpu_hr)],
    ]
    tbl_top = TOP_PAD + Inches(0.25)
    _add_table(slide, SIDE_PAD, tbl_top, CONT_W, gpu_rows,
               col_widths=[0.30, 0.25, 0.25, 0.20])

    # Platform cost breakdown table below
    breakdown_top = tbl_top + Inches(1.6)
    bk_rows = [["Cost Component", "Amount", "% of Total"]]
    items = [("Hardware", tco.platform_hardware_cost)]
    if tco.platform_expansion_cost > 0:
        items.append(("Expansion Racks", tco.platform_expansion_cost))
    items += [
        (f"Software ({term}yr)",     tco.platform_software_3yr),
        (f"Power & Cooling ({term}yr)", tco.platform_power_3yr),
        (f"Support ({term}yr)",      tco.platform_support_3yr),
    ]
    if tco.colo_3yr > 0:
        items.append((f"Colocation ({term}yr)", tco.colo_3yr))
    if getattr(tco, "platform_fte_3yr", 0.0) > 0:
        items.append((f"GPU Ops Labor ({term}yr)", tco.platform_fte_3yr))
    items.append(("Residual Value (credit)", -tco.platform_residual_value))
    for lbl, val in items:
        pct = val / tco.platform_3yr_total * 100 if tco.platform_3yr_total else 0
        bk_rows.append([lbl, _usd(val), f"{pct:.1f}%"])
    bk_rows.append([f"Platform {term}-Year Total", _usd(tco.platform_3yr_total), "100%"])

    _add_table(slide, SIDE_PAD, breakdown_top, Inches(6.5), bk_rows,
               col_widths=[0.55, 0.28, 0.17])

    # Savings note (right side)
    note_x = SIDE_PAD + Inches(6.9)
    note_w = CONT_W - Inches(6.9)
    savings_items = [
        (f"Gross Savings vs {provider}",    _usd(tco.savings_vs_cloud_gross),    _pct(tco.savings_vs_cloud_gross_pct)),
        (f"Adjusted Savings vs {provider}", _usd(tco.savings_vs_cloud_adjusted), _pct(tco.savings_vs_cloud_adjusted_pct)),
        ("Savings vs DIY Build",            _usd(tco.savings_vs_diy),            _pct(tco.savings_vs_diy_pct)),
    ]
    note_y = breakdown_top
    for lbl, amt, pct_str in savings_items:
        _add_textbox(slide, note_x, note_y, note_w, Inches(0.22),
                     lbl, font_size=Pt(8), bold=True, color=BRAND_TEAL)
        note_y += Inches(0.22)
        _add_textbox(slide, note_x, note_y, note_w, Inches(0.28),
                     f"{amt}  ({pct_str})", font_size=Pt(11), bold=True, color=BRAND_NAVY)
        note_y += Inches(0.35)

    # ── Slide 6: Token Economics (optional) ─────────────────────────────────
    tok_png = charts.get("tokenomics")
    if tokenomics and tok_demand:
        slide_num += 1
        slide = _blank_slide(prs)
        _chrome(slide, "Token Economics", slide_num, subtitle=config_name)

        # 3 metric cards
        in_pct  = 1.0 - tokenomics.output_token_pct
        out_pct = tokenomics.output_token_pct
        primary_blended = tokenomics.cloud_cost_per_1m_tokens
        primary_savings  = primary_blended - tokenomics.platform_cost_per_1m_tokens
        primary_sav_pct  = (primary_savings / primary_blended * 100) if primary_blended else 0

        tok_card_w = Inches(3.8)
        tok_card_h = Inches(1.15)
        tok_card_y = TOP_PAD + Inches(0.12)
        tok_gap    = (CONT_W - 3 * tok_card_w) / 2

        tok_cards = [
            ("Platform / 1M Tokens",            f"${tokenomics.platform_cost_at_70pct_util:.2f}", "@ 70% GPU utilization", True),
            (f"{tok_demand.get('cloud_model', 'Cloud')} / 1M", f"${primary_blended:.2f}", "Cloud API benchmark",   False),
            ("Savings / 1M Tokens",          f"${primary_savings:.2f}", _pct(primary_sav_pct),                       True),
        ]
        for i, (lbl, val, delta, pos) in enumerate(tok_cards):
            x = SIDE_PAD + i * (tok_card_w + tok_gap)
            _add_metric_card(slide, x, tok_card_y, tok_card_w, tok_card_h, lbl, val, delta, pos)

        if tok_png:
            chart_top = tok_card_y + tok_card_h + Inches(0.2)
            remaining = SLIDE_H - FOOTER_H - Inches(0.35) - chart_top
            chart_h = CONT_W * _ASPECT["tokenomics"]
            chart_h = min(chart_h, remaining)
            chart_w = chart_h / _ASPECT["tokenomics"]
            chart_x = SIDE_PAD + (CONT_W - chart_w) / 2
            slide.shapes.add_picture(io.BytesIO(tok_png), chart_x, chart_top, chart_w, chart_h)

        # OSS models note
        oss = tok_demand.get("oss_models", [])
        if oss:
            note_y = SLIDE_H - FOOTER_H - Inches(0.28)
            _add_textbox(slide, SIDE_PAD, note_y, CONT_W, Inches(0.25),
                         f"OSS models on Platform at $0/token: {', '.join(oss[:4])}{'...' if len(oss) > 4 else ''}  ·  "
                         f"Output token ratio: {out_pct*100:.0f}%  ·  "
                         f"Precision: {tok_demand.get('precision', 'FP16')} ({tok_demand.get('throughput_multiplier', 1.0)}× throughput)",
                         font_size=Pt(7), color=BRAND_DGREY)

    # ── Slide 7: Methodology ────────────────────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)
    _chrome(slide, "Methodology & Disclosure", slide_num, subtitle=config_name)

    lines = [l for l in tco.methodology_disclosure.split("\n") if l.strip()]
    key_points = lines[:10]  # First 10 meaningful lines on the slide

    y = TOP_PAD + Inches(0.20)
    for line in key_points:
        is_header = line.isupper() or line.startswith("METHODOLOGY")
        font_sz = Pt(9) if is_header else Pt(8)
        clr = BRAND_TEAL if is_header else BRAND_DGREY
        bold = is_header
        _add_textbox(slide, SIDE_PAD, y, CONT_W, Inches(0.28),
                     line, font_size=font_sz, bold=bold, color=clr)
        y += Inches(0.28)
        if y > SLIDE_H - FOOTER_H - Inches(0.5):
            break

    _add_textbox(slide,
                 SIDE_PAD, SLIDE_H - FOOTER_H - Inches(0.35),
                 CONT_W, Inches(0.30),
                 "Full methodology disclosure available in the Excel and PDF exports. "
                 "Reference ranges and ratios are illustrative synthetic values.",
                 font_size=Pt(7.5), color=BRAND_DGREY)

    # ── Save ────────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ──────────────────────────────────────────────────────────────────────────────
# Consumption PPTX
# ──────────────────────────────────────────────────────────────────────────────

def generate_consumption_pptx(
    config_name: str,
    subscription_years: int,
    gl,
    hyperscaler,
    tokenomics=None,
    charts: Optional[Dict] = None,
    cloud_services: Optional[List[Dict]] = None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    prs = _new_prs()
    term = subscription_years
    provider = gl.provider
    today = date.today().strftime("%B %d, %Y")
    charts = charts or {}

    def _usd(v):  return f"${v:,.0f}"
    def _usd4(v): return f"${v:.4f}"
    def _pct(v):  return f"{v:.1f}%"

    slide_num = 0

    # ── Slide 1: Cover ──────────────────────────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)
    _add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, BRAND_NAVY)
    _add_rect(slide, 0, 0, Inches(0.18), SLIDE_H, BRAND_GREEN)
    _add_rect(slide, Inches(0.5), Inches(3.8), SLIDE_W - Inches(1.0), Pt(2), BRAND_GREEN)

    _add_textbox(slide, Inches(0.6), Inches(1.8), Inches(10), Inches(0.5),
                 "PRIVATE AI PLATFORM", font_size=Pt(13), bold=True, color=BRAND_GREEN)
    _add_textbox(slide, Inches(0.6), Inches(2.2), Inches(10), Inches(1.1),
                 "Consumption TCO Analysis", font_size=Pt(38), bold=True, color=C_WHITE)
    _add_textbox(slide, Inches(0.6), Inches(3.3), Inches(10), Inches(0.5),
                 config_name, font_size=Pt(14), color=BRAND_BGREY)
    _add_textbox(slide, Inches(0.6), Inches(4.0), Inches(10), Inches(0.4),
                 f"{term}-Year OpEx Subscription  ·  Compared against {provider}",
                 font_size=Pt(11), color=BRAND_BGREY)
    _add_textbox(slide, Inches(0.6), Inches(4.5), Inches(8), Inches(0.35),
                 today, font_size=Pt(9), color=BRAND_DGREY)
    _add_textbox(slide, Inches(0.6), SLIDE_H - Inches(0.5), Inches(8), Inches(0.35),
                 "ILLUSTRATIVE DEMO — NOT A QUOTE", font_size=Pt(7.5), color=BRAND_DGREY)

    # ── Slide 2: Consumption Headline ─────────────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)
    _chrome(slide, f"Consumption {term}-Year Analysis", slide_num, subtitle=config_name)

    card_w = Inches(2.8)
    card_h = Inches(1.35)
    card_y = TOP_PAD + Inches(0.12)
    card_gap = (CONT_W - 4 * card_w) / 3

    gl_metrics = [
        ("Monthly Payment",             _usd(gl.monthly_payment),                   f"{gl.gpu_count} GPUs × {gl.committed_utilization_pct*100:.0f}% util", True),
        (f"{term}-Year TCV",            _usd(gl.tcv_with_colo),                     "incl. colocation" if gl.colo_total > 0 else "",                     True),
        (f"vs {provider} (Gross)",      _usd(gl.savings_vs_cloud_gross),            _pct(gl.savings_vs_cloud_pct),                                        True),
        ("Effective $/GPU-hr",          _usd4(gl.cost_per_gpu_hr_effective),        f"vs {_usd4(gl.cloud_gpu_hr_rate)} cloud",                            True),
    ]
    for i, (lbl, val, delta, pos) in enumerate(gl_metrics):
        x = SIDE_PAD + i * (card_w + card_gap)
        _add_metric_card(slide, x, card_y, card_w, card_h, lbl, val, delta, pos)

    # Consumption details table
    tbl_top = card_y + card_h + Inches(0.2)
    gl_rows = [
        ["Parameter", "Value", "Formula / Notes"],
        ["GPU Count",              str(gl.gpu_count),                        "From selected Platform config"],
        ["Consumption GPU/hr Rate",  _usd4(gl.gpu_hr_rate),                    "From vendor estimate"],
        ["Committed Utilization",  _pct(gl.committed_utilization_pct * 100), "Contracted billing tier"],
        ["Monthly Payment",        _usd(gl.monthly_payment),                  f"GPUs × 730hr × util × rate"],
        [f"{term}-Year TCV",       _usd(gl.tcv),                             f"Monthly × {term * 12} months"],
        [f"{provider} Equivalent", _usd(gl.cloud_total),                     "Comparable cloud spend"],
        ["Gross Savings",          _usd(gl.savings_vs_cloud_gross),          _pct(gl.savings_vs_cloud_pct)],
    ]
    if gl.breakeven_utilization_pct:
        gl_rows.append(["Break-even Util", _pct(gl.breakeven_utilization_pct * 100), "Consumption = cloud cost here"])

    _add_table(slide, SIDE_PAD, tbl_top, CONT_W, gl_rows,
               col_widths=[0.25, 0.20, 0.55])

    # ── Slide 3: Cumulative Spend ────────────────────────────────────────────
    cumul_png = charts.get("consumption_cumulative")
    if cumul_png:
        slide_num += 1
        slide = _blank_slide(prs)
        _chrome(slide, f"Cumulative Spend — Consumption vs {provider}", slide_num, subtitle=config_name)

        chart_top = TOP_PAD + Inches(0.15)
        chart_h = CONT_W * _ASPECT["consumption_cumulative"]
        chart_h = min(chart_h, SLIDE_H - FOOTER_H - chart_top - Inches(0.4))
        chart_w = chart_h / _ASPECT["consumption_cumulative"]
        chart_x = SIDE_PAD + (CONT_W - chart_w) / 2
        slide.shapes.add_picture(io.BytesIO(cumul_png), chart_x, chart_top, chart_w, chart_h)

        _add_textbox(slide,
                     SIDE_PAD, chart_top + chart_h + Inches(0.06), CONT_W, Inches(0.30),
                     "Consumption: pure OpEx — linear monthly payments from day one. No upfront capital required. "
                     "Crossover line shows when Consumption cumulative cost drops below cloud.",
                     font_size=Pt(8), color=BRAND_DGREY)

    # ── Slide 4: Token Economics (optional) ─────────────────────────────────
    tok_png = charts.get("tokenomics")
    if tokenomics and tok_demand:
        slide_num += 1
        slide = _blank_slide(prs)
        _chrome(slide, "Token Economics", slide_num, subtitle=config_name)

        in_pct  = 1.0 - tokenomics.output_token_pct
        out_pct = tokenomics.output_token_pct
        primary_blended = tokenomics.cloud_cost_per_1m_tokens
        primary_savings  = primary_blended - tokenomics.platform_cost_per_1m_tokens
        primary_sav_pct  = (primary_savings / primary_blended * 100) if primary_blended else 0

        tok_card_w = Inches(3.8)
        tok_card_h = Inches(1.15)
        tok_card_y = TOP_PAD + Inches(0.12)
        tok_gap    = (CONT_W - 3 * tok_card_w) / 2

        tok_cards = [
            ("Platform Consumption / 1M",        f"${tokenomics.platform_cost_at_70pct_util:.2f}", "@ 70% GPU utilization", True),
            (f"{tok_demand.get('cloud_model', 'Cloud')} / 1M", f"${primary_blended:.2f}", "Cloud API benchmark",   False),
            ("Savings / 1M Tokens",         f"${primary_savings:.2f}", _pct(primary_sav_pct),                       True),
        ]
        for i, (lbl, val, delta, pos) in enumerate(tok_cards):
            x = SIDE_PAD + i * (tok_card_w + tok_gap)
            _add_metric_card(slide, x, tok_card_y, tok_card_w, tok_card_h, lbl, val, delta, pos)

        if tok_png:
            chart_top = tok_card_y + tok_card_h + Inches(0.2)
            remaining = SLIDE_H - FOOTER_H - Inches(0.35) - chart_top
            chart_h = CONT_W * _ASPECT["tokenomics"]
            chart_h = min(chart_h, remaining)
            chart_w = chart_h / _ASPECT["tokenomics"]
            chart_x = SIDE_PAD + (CONT_W - chart_w) / 2
            slide.shapes.add_picture(io.BytesIO(tok_png), chart_x, chart_top, chart_w, chart_h)

    # ── Slide 5: Methodology ────────────────────────────────────────────────
    slide_num += 1
    slide = _blank_slide(prs)
    _chrome(slide, "Methodology & Disclosure", slide_num, subtitle=config_name)

    lines = [l for l in gl.methodology_disclosure.split("\n") if l.strip()]
    y = TOP_PAD + Inches(0.20)
    for line in lines[:10]:
        is_header = "CONSUMPTION" in line.upper() and len(line) < 40
        font_sz = Pt(9) if is_header else Pt(8)
        clr = BRAND_TEAL if is_header else BRAND_DGREY
        _add_textbox(slide, SIDE_PAD, y, CONT_W, Inches(0.28),
                     line, font_size=font_sz, bold=is_header, color=clr)
        y += Inches(0.28)
        if y > SLIDE_H - FOOTER_H - Inches(0.5):
            break

    _add_textbox(slide,
                 SIDE_PAD, SLIDE_H - FOOTER_H - Inches(0.35),
                 CONT_W, Inches(0.30),
                 "Full disclosure available in Excel and PDF exports. "
                 "Consumption is a fully managed service — no IT management overhead applied to savings.",
                 font_size=Pt(7.5), color=BRAND_DGREY)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
