import io
from datetime import date
from typing import Optional, List, Dict

from openpyxl import Workbook
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter

# ── Theme colors ──
_GREEN  = "FF0099FF"
_NAVY   = "FF263040"
_TEAL   = "FF2B4A7A"
_LGREY  = "FFF2F2F2"
_MGREY  = "FFE2E8F0"
_WHITE  = "FFFFFFFF"
_DTEXT  = "FF263040"
_MTEXT  = "FF4A5568"

_FILL_GREEN  = PatternFill("solid", fgColor=_GREEN)
_FILL_NAVY   = PatternFill("solid", fgColor=_NAVY)
_FILL_TEAL   = PatternFill("solid", fgColor=_TEAL)
_FILL_LGREY  = PatternFill("solid", fgColor=_LGREY)
_FILL_MGREY  = PatternFill("solid", fgColor=_MGREY)
_FILL_WHITE  = PatternFill("solid", fgColor=_WHITE)

_FONT_TITLE   = Font(name="Calibri", bold=True, size=14, color=_NAVY)
_FONT_H1      = Font(name="Calibri", bold=True, size=11, color=_WHITE)
_FONT_H2      = Font(name="Calibri", bold=True, size=10, color=_WHITE)
_FONT_SECTION = Font(name="Calibri", bold=True, size=10, color=_NAVY)
_FONT_LABEL   = Font(name="Calibri", bold=True, size=9,  color=_MTEXT)
_FONT_VALUE   = Font(name="Calibri", size=9,  color=_DTEXT)
_FONT_TOTAL   = Font(name="Calibri", bold=True, size=9, color=_NAVY)
_FONT_NOTE    = Font(name="Calibri", italic=True, size=8, color=_MTEXT)
_FONT_WHITE   = Font(name="Calibri", bold=True, size=9, color=_WHITE)

_ALIGN_L  = Alignment(horizontal="left",  vertical="center", wrap_text=False)
_ALIGN_R  = Alignment(horizontal="right", vertical="center")
_ALIGN_C  = Alignment(horizontal="center", vertical="center")
_ALIGN_W  = Alignment(horizontal="left",  vertical="top",    wrap_text=True)

_THIN  = Side(style="thin",   color="FFE2E8F0")
_MED   = Side(style="medium", color="FFCBD5E0")
_THICK = Side(style="medium", color=_NAVY)

_FMT_USD   = '$#,##0'
_FMT_USD2  = '$#,##0.00'
_FMT_USD4  = '$#,##0.0000'
_FMT_PCT   = '0.0%'
_FMT_INT   = '#,##0'
_FMT_TEXT  = '@'


def _hdr_row(ws, row: int, cols: List[str], widths=None, fill=_FILL_NAVY, font=_FONT_H2):
    """Write a styled header row."""
    for c, label in enumerate(cols, 1):
        cell = ws.cell(row=row, column=c, value=label)
        cell.fill = fill
        cell.font = font
        cell.alignment = _ALIGN_C
        cell.border = Border(bottom=Side(style="medium", color=_GREEN[2:]))
    if widths:
        for c, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(c)].width = w


def _data_row(ws, row: int, values, fmts=None, bold_first=False, fill=None):
    """Write a data row with optional formatting."""
    for c, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=c, value=val)
        if fill:
            cell.fill = fill
        cell.font = _FONT_TOTAL if (bold_first and c == 1) else _FONT_VALUE
        cell.alignment = _ALIGN_R if c > 1 else _ALIGN_L
        cell.border = Border(
            bottom=_THIN, top=_THIN,
            left=Side(style="thin", color="FFFFFFFF"),
            right=Side(style="thin", color="FFFFFFFF")
        )
        if fmts and fmts[c - 1]:
            cell.number_format = fmts[c - 1]


def _total_row(ws, row: int, values, fmts=None):
    """Write a bold total row with teal background."""
    for c, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=c, value=val)
        cell.fill = _FILL_TEAL
        cell.font = _FONT_WHITE
        cell.alignment = _ALIGN_R if c > 1 else _ALIGN_L
        cell.border = Border(
            top=Side(style="medium", color=_GREEN[2:]),
            bottom=Side(style="medium", color=_GREEN[2:]),
        )
        if fmts and fmts[c - 1]:
            cell.number_format = fmts[c - 1]


def _section_header(ws, row: int, label: str, ncols: int = 5):
    """Write a section label spanning columns."""
    cell = ws.cell(row=row, column=1, value=label)
    cell.font = _FONT_SECTION
    cell.fill = _FILL_LGREY
    cell.alignment = _ALIGN_L
    cell.border = Border(
        left=Side(style="medium", color=_GREEN[2:]),
        bottom=_THIN,
    )
    # Light fill for remaining cols
    for c in range(2, ncols + 1):
        ws.cell(row=row, column=c).fill = _FILL_LGREY


def _title_block(ws, title: str, subtitle: str, today: str):
    """Write top-of-sheet title block."""
    ws.merge_cells("A1:E1")
    t = ws["A1"]
    t.value = title
    t.font = Font(name="Calibri", bold=True, size=16, color=_NAVY)
    t.alignment = _ALIGN_L
    t.fill = _FILL_WHITE

    ws.merge_cells("A2:E2")
    s = ws["A2"]
    s.value = subtitle
    s.font = Font(name="Calibri", size=10, color=_MTEXT)
    s.alignment = _ALIGN_L

    ws.merge_cells("A3:E3")
    d = ws["A3"]
    d.value = f"Generated: {today}  |  Illustrative demo — not a quote"
    d.font = _FONT_NOTE
    d.alignment = _ALIGN_L

    # Green accent line row 4
    for c in range(1, 6):
        ws.cell(row=4, column=c).fill = _FILL_GREEN
    ws.row_dimensions[4].height = 4


def _alt_fill(row: int):
    return _FILL_LGREY if row % 2 == 0 else _FILL_WHITE


# ──────────────────────────────────────────────────────────────────────────────
# CapEx Excel
# ──────────────────────────────────────────────────────────────────────────────

def generate_excel(
    config_name: str,
    subscription_years: int,
    tco,
    hyperscaler,
    provider: str = "Cloud",
    cloud_services: Optional[List[Dict]] = None,
    tokenomics=None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    today = date.today().isoformat()
    term = subscription_years

    _build_summary_sheet(wb, config_name, term, tco, hyperscaler, provider, today)
    _build_cost_detail_sheet(wb, config_name, term, tco, hyperscaler, provider, today)
    if cloud_services:
        _build_cloud_services_sheet(wb, cloud_services, term, today)
    if tokenomics and tok_demand:
        _build_tokenomics_sheet(wb, tokenomics, tok_demand, tco, term, today)
    _build_methodology_sheet(wb, tco.methodology_disclosure, today)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_summary_sheet(wb, config_name, term, tco, hyperscaler, provider, today):
    ws = wb.create_sheet("Summary")
    ws.sheet_view.showGridLines = False

    _title_block(ws, "Private AI Platform — TCO Summary", f"{config_name}  ·  {term}-Year CapEx Subscription", today)

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18

    r = 6
    # ── Headline Metrics (3-column layout: Metric | Value | Note) ──
    _section_header(ws, r, "HEADLINE METRICS", 5); r += 1
    _hdr_row(ws, r, ["Metric", "Value", "", "Metric", "Value"], fill=_FILL_NAVY)
    r += 1

    left_pairs = [
        (f"Platform {term}-Year Total",       tco.platform_3yr_total,            _FMT_USD),
        ("Platform Monthly Equivalent",       tco.platform_monthly_equivalent,    _FMT_USD),
        (f"{provider} {term}-Year Total", tco.cloud_3yr_total,            _FMT_USD),
        (f"DIY {term}-Year Total",        tco.diy_3yr_total,              _FMT_USD),
    ]
    right_pairs = [
        ("Gross Savings vs Cloud",        tco.savings_vs_cloud_gross,     _FMT_USD),
        ("Gross Savings %",               tco.savings_vs_cloud_gross_pct / 100, _FMT_PCT),
        ("Adjusted Savings vs Cloud",     tco.savings_vs_cloud_adjusted,  _FMT_USD),
        ("Adjusted Savings %",            tco.savings_vs_cloud_adjusted_pct / 100, _FMT_PCT),
    ]

    for i in range(max(len(left_pairs), len(right_pairs))):
        f = _alt_fill(i)
        if i < len(left_pairs):
            lbl, val, fmt = left_pairs[i]
            c1 = ws.cell(row=r, column=1, value=lbl)
            c1.font = _FONT_LABEL; c1.fill = f; c1.alignment = _ALIGN_L
            c2 = ws.cell(row=r, column=2, value=val)
            c2.font = _FONT_TOTAL; c2.fill = f; c2.alignment = _ALIGN_R; c2.number_format = fmt
        if i < len(right_pairs):
            lbl, val, fmt = right_pairs[i]
            c4 = ws.cell(row=r, column=4, value=lbl)
            c4.font = _FONT_LABEL; c4.fill = f; c4.alignment = _ALIGN_L
            c5 = ws.cell(row=r, column=5, value=val)
            c5.font = _FONT_TOTAL; c5.fill = f; c5.alignment = _ALIGN_R; c5.number_format = fmt
        ws.cell(row=r, column=3).fill = f
        r += 1

    # Payback + Savings vs DIY
    r += 1
    _section_header(ws, r, "ADDITIONAL METRICS", 5); r += 1

    extras = [
        ("Savings vs DIY",           tco.savings_vs_diy,           _FMT_USD),
        ("Savings vs DIY %",         tco.savings_vs_diy_pct / 100, _FMT_PCT),
        ("Payback Period (months)",  tco.payback_months if tco.payback_months < 900 else None, _FMT_USD2),
        ("Platform $/GPU-hr",            tco.platform_cost_per_gpu_hr,     _FMT_USD2),
        ("Cloud $/GPU-hr",           hyperscaler.gpu_hr_equivalent, _FMT_USD2),
        ("DIY $/GPU-hr",             tco.diy_cost_per_gpu_hr,      _FMT_USD2),
    ]
    for i, (lbl, val, fmt) in enumerate(extras):
        f = _alt_fill(i)
        c1 = ws.cell(row=r, column=1, value=lbl); c1.font = _FONT_LABEL; c1.fill = f; c1.alignment = _ALIGN_L
        c2 = ws.cell(row=r, column=2, value=val);  c2.font = _FONT_TOTAL; c2.fill = f; c2.alignment = _ALIGN_R
        if val is not None:
            c2.number_format = _FMT_USD2 if "hr" in lbl.lower() else fmt
        for c in range(3, 6):
            ws.cell(row=r, column=c).fill = f
        r += 1

    # Rate status note
    r += 1
    note = ws.cell(row=r, column=1,
                   value=f"Cloud rates: Public API rate card  ·  {hyperscaler.fetch_timestamp}")
    note.font = _FONT_NOTE; note.alignment = _ALIGN_L
    ws.merge_cells(f"A{r}:E{r}")

    ws.freeze_panes = "A7"


def _build_cost_detail_sheet(wb, config_name, term, tco, hyperscaler, provider, today):
    ws = wb.create_sheet("Cost Detail")
    ws.sheet_view.showGridLines = False
    _title_block(ws, "Private AI Platform — Detailed Cost Breakdown", f"{config_name}  ·  {term}-Year Term", today)

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18

    r = 6
    cols = ["Line Item", f"Platform ({term}yr)", f"{provider} ({term}yr)", f"DIY ({term}yr)", "Notes"]
    _hdr_row(ws, r, cols, fill=_FILL_NAVY); r += 1

    rows = [
        ("Hardware", tco.platform_hardware_cost, None, tco.diy_hardware_est, "DIY: 35% premium over Platform source"),
        ("Expansion Rack(s)", tco.platform_expansion_cost if tco.platform_expansion_cost > 0 else None, None, None, "Platform-specific expansion SKU"),
        (f"Software ({term}yr)", tco.platform_software_3yr, None, tco.diy_software_3yr, ""),
        (f"Engineering / Integration", None, None, tco.diy_engineering, "DIY only; included in Platform subscription"),
        (f"Platform Management ({term}yr)", None, None, tco.diy_platform_mgmt, "illustrative constant — IT/network/SW mgmt"),
        (f"Power & Cooling ({term}yr)", tco.platform_power_3yr, None, tco.platform_power_3yr, "Same TDP/PUE/kWh for both"),
        (f"Support ({term}yr)", tco.platform_support_3yr, None, None, "15% of hardware annually"),
        (f"Data Transfer / Egress ({term}yr)", None, tco.cloud_egress_3yr if tco.cloud_egress_3yr > 0 else None, None, "Platform: $0 (private network)"),
        (f"Colocation ({term}yr)", tco.colo_3yr if tco.colo_3yr > 0 else None, None, tco.colo_3yr if tco.colo_3yr > 0 else None, "Same facility cost for Platform & DIY"),
        (f"GPU Ops Labor ({term}yr)", getattr(tco, "platform_fte_3yr", 0.0) or None, None, None, "FTEs x loaded cost; replaces the mgmt overhead buffer"),
        ("Residual Value (credit)", -tco.platform_residual_value if tco.platform_residual_value > 0 else None, None, None, "20% of hardware at term end"),
        ("Compute (GPU-hours)", None, tco.cloud_3yr_total - (tco.cloud_egress_3yr if hasattr(tco, 'cloud_egress_3yr') else 0), None, f"Public rate card ${hyperscaler.gpu_hr_equivalent:.4f}/GPU-hr"),
    ]

    for i, (lbl, platform_v, cloud_v, diy_v, note) in enumerate(rows):
        if all(v is None for v in [platform_v, cloud_v, diy_v]):
            continue
        f = _alt_fill(i)
        for c, val in enumerate([lbl, platform_v, cloud_v, diy_v, note], 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.fill = f
            cell.font = _FONT_LABEL if c == 1 else (_FONT_NOTE if c == 5 else _FONT_VALUE)
            cell.alignment = _ALIGN_L if c in (1, 5) else _ALIGN_R
            if c in (2, 3, 4) and val is not None:
                cell.number_format = _FMT_USD
        r += 1

    _total_row(ws, r, [f"{term}-Year Total", tco.platform_3yr_total, tco.cloud_3yr_total, tco.diy_3yr_total, ""],
               [None, _FMT_USD, _FMT_USD, _FMT_USD, None])
    r += 2

    # Savings summary
    _section_header(ws, r, "SAVINGS SUMMARY", 5); r += 1
    savings_rows = [
        ("Gross Savings vs Cloud",    tco.savings_vs_cloud_gross,          tco.savings_vs_cloud_gross_pct / 100),
        ("Adjusted Savings vs Cloud", tco.savings_vs_cloud_adjusted,       tco.savings_vs_cloud_adjusted_pct / 100),
        ("Savings vs DIY",            tco.savings_vs_diy,                  tco.savings_vs_diy_pct / 100),
    ]
    _hdr_row(ws, r, ["Metric", "Amount", "% Savings", "", ""], fill=_FILL_TEAL); r += 1
    for i, (lbl, amt, pct) in enumerate(savings_rows):
        f = _alt_fill(i)
        for c, val in enumerate([lbl, amt, pct, "", ""], 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.fill = f
            cell.font = _FONT_VALUE
            cell.alignment = _ALIGN_R if c in (2, 3) else _ALIGN_L
            if c == 2 and val: cell.number_format = _FMT_USD
            if c == 3 and val: cell.number_format = _FMT_PCT
        r += 1

    ws.freeze_panes = "A7"


def _build_cloud_services_sheet(wb, cloud_services, term, today):
    ws = wb.create_sheet("Cloud Services")
    ws.sheet_view.showGridLines = False
    _title_block(ws, "Cloud AI Spend — Line Items", f"Actual customer spend entries  ·  {term}-Year Term", today)

    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 20
    ws.column_dimensions["E"].width = 16

    r = 6
    _hdr_row(ws, r, ["Category", "Service / Instance", "Provider", "Billing Model", "Monthly ($)"])
    r += 1

    for i, svc in enumerate(cloud_services):
        f = _alt_fill(i)
        vals = [
            svc.get("category", ""),
            svc.get("service", ""),
            svc.get("provider", ""),
            svc.get("pricing_model", ""),
            svc.get("monthly_usd", 0),
        ]
        for c, val in enumerate(vals, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.fill = f; cell.font = _FONT_VALUE
            cell.alignment = _ALIGN_R if c == 5 else _ALIGN_L
            if c == 5: cell.number_format = _FMT_USD
        r += 1

    total = sum(s.get("monthly_usd", 0) for s in cloud_services)
    _total_row(ws, r, ["", "TOTAL MONTHLY", "", "", total], [None, None, None, None, _FMT_USD])
    r += 1
    _total_row(ws, r, ["", f"{term}-YEAR RUN RATE", "", "", total * term * 12], [None, None, None, None, _FMT_USD])

    ws.freeze_panes = "A7"


def _build_tokenomics_sheet(wb, tokenomics, tok_demand, tco, term, today):
    ws = wb.create_sheet("Token Economics")
    ws.sheet_view.showGridLines = False
    _title_block(ws, "Token Economics", f"Platform vs Cloud API cost per 1M tokens  ·  {term}-Year Term", today)

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18

    r = 6
    _section_header(ws, r, "COST PER 1M TOKENS — UTILIZATION SENSITIVITY", 5); r += 1
    _hdr_row(ws, r, ["Scenario", "Cost / 1M Tokens", "vs Primary Cloud Model", "", ""], fill=_FILL_NAVY); r += 1

    primary_blended = tokenomics.cloud_cost_per_1m_tokens
    platform_scenarios = [
        ("Platform @ 50% GPU utilization", tokenomics.platform_cost_at_50pct_util),
        ("Platform @ 70% GPU utilization", tokenomics.platform_cost_at_70pct_util),
        ("Platform @ 90% GPU utilization", tokenomics.platform_cost_at_90pct_util),
    ]

    for i, (lbl, cost) in enumerate(platform_scenarios):
        f = _alt_fill(i)
        savings = primary_blended - cost
        c1 = ws.cell(row=r, column=1, value=lbl); c1.font = _FONT_LABEL; c1.fill = f; c1.alignment = _ALIGN_L
        c2 = ws.cell(row=r, column=2, value=cost); c2.font = _FONT_VALUE; c2.fill = f; c2.alignment = _ALIGN_R; c2.number_format = _FMT_USD2
        c3 = ws.cell(row=r, column=3, value=savings); c3.font = _FONT_VALUE; c3.fill = f; c3.alignment = _ALIGN_R; c3.number_format = _FMT_USD2
        for c in range(4, 6): ws.cell(row=r, column=c).fill = f
        r += 1

    # Cloud model rows
    in_pct = 1.0 - tokenomics.output_token_pct
    out_pct = tokenomics.output_token_pct
    for mn in tok_demand.get("cloud_models", []):
        from data.constants import CLOUD_MODEL_PRICES
        mp = CLOUD_MODEL_PRICES.get(mn)
        if not mp:
            continue
        blended = mp["input"] * in_pct + mp["output"] * out_pct
        f = _alt_fill(r)
        c1 = ws.cell(row=r, column=1, value=mn); c1.font = _FONT_LABEL; c1.fill = f; c1.alignment = _ALIGN_L
        c2 = ws.cell(row=r, column=2, value=blended); c2.font = _FONT_VALUE; c2.fill = f; c2.alignment = _ALIGN_R; c2.number_format = _FMT_USD2
        c3 = ws.cell(row=r, column=3, value="—"); c3.font = _FONT_NOTE; c3.fill = f; c3.alignment = _ALIGN_C
        for c in range(4, 6): ws.cell(row=r, column=c).fill = f
        r += 1

    # Demand projection table
    if tok_demand.get("yr1_tokens", 0) > 0:
        r += 1
        _section_header(ws, r, "PROJECTED TOKEN DEMAND & CLOUD COST TRAJECTORY", 5); r += 1
        n = tok_demand["subscription_years"]
        sel_models = tok_demand.get("cloud_models", [])
        header = ["Year", "Token Volume (B)", "Platform Cost (OSS, Annualized)"] + sel_models
        _hdr_row(ws, r, header[:5], fill=_FILL_TEAL); r += 1

        platform_fixed = tco.platform_3yr_total if tco else None
        models_cost = tok_demand.get("models_cost", {})

        for i in range(n):
            yr_tok = tok_demand.get(f"yr{i+1}_tokens", 0)
            f = _alt_fill(i)
            row_vals = [
                f"Year {i+1}",
                yr_tok / 1e9,
                (platform_fixed / n) if platform_fixed else None,
            ]
            for mn in sel_models:
                row_vals.append(models_cost.get(mn, {}).get(f"yr{i+1}", 0))
            for c, val in enumerate(row_vals[:5], 1):
                cell = ws.cell(row=r, column=c, value=val)
                cell.fill = f; cell.font = _FONT_VALUE
                cell.alignment = _ALIGN_R if c > 1 else _ALIGN_L
                if c == 2 and val: cell.number_format = '0.00'
                elif c >= 3 and val: cell.number_format = _FMT_USD
            r += 1

        # Total row
        total_tok = sum(tok_demand.get(f"yr{i+1}_tokens", 0) for i in range(n))
        total_vals = ["Total", total_tok / 1e9, platform_fixed if platform_fixed else None]
        for mn in sel_models:
            total_vals.append(models_cost.get(mn, {}).get("total", 0))
        _total_row(ws, r, total_vals[:5], [None, '0.00', _FMT_USD, _FMT_USD, _FMT_USD])

    ws.freeze_panes = "A7"


def _build_methodology_sheet(wb, disclosure: str, today: str):
    ws = wb.create_sheet("Methodology")
    ws.sheet_view.showGridLines = False
    _title_block(ws, "Methodology Disclosure", "Illustrative assumptions (see pricing_assumptions.py)", today)

    ws.column_dimensions["A"].width = 100
    ws.row_dimensions[6].height = 4
    ws.cell(row=6, column=1).fill = _FILL_GREEN

    r = 7
    for line in disclosure.split("\n"):
        cell = ws.cell(row=r, column=1, value=line if line.strip() else None)
        if line.startswith("METHODOLOGY") or line.startswith("CONSUMPTION"):
            cell.font = Font(name="Calibri", bold=True, size=11, color=_NAVY)
        elif line.startswith("  •"):
            cell.font = Font(name="Calibri", size=9, color=_MTEXT)
            cell.alignment = Alignment(indent=2)
        else:
            cell.font = _FONT_VALUE
        r += 1


# ──────────────────────────────────────────────────────────────────────────────
# Consumption Excel
# ──────────────────────────────────────────────────────────────────────────────

def generate_consumption_excel(
    config_name: str,
    subscription_years: int,
    gl,
    hyperscaler,
    cloud_services: Optional[List[Dict]] = None,
    tokenomics=None,
    tok_demand: Optional[Dict] = None,
) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    today = date.today().isoformat()
    term = subscription_years

    _build_gl_summary_sheet(wb, config_name, term, gl, hyperscaler, today)
    if cloud_services:
        _build_cloud_services_sheet(wb, cloud_services, term, today)
    if tokenomics and tok_demand:
        _build_gl_tokenomics_sheet(wb, tokenomics, tok_demand, gl, term, today)
    _build_methodology_sheet(wb, gl.methodology_disclosure, today)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_gl_summary_sheet(wb, config_name, term, gl, hyperscaler, today):
    ws = wb.create_sheet("Consumption Summary")
    ws.sheet_view.showGridLines = False
    _title_block(ws, "Private AI Platform Consumption — TCO Summary", f"{config_name}  ·  {term}-Year OpEx Subscription", today)

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18

    r = 6
    _section_header(ws, r, "CONSUMPTION PRICING", 5); r += 1
    _hdr_row(ws, r, ["Metric", "Value", "", "", ""], fill=_FILL_NAVY); r += 1

    metrics = [
        ("GPU Count",                      gl.gpu_count,                      _FMT_INT),
        ("Consumption GPU/hr Rate",           gl.gpu_hr_rate,                    _FMT_USD4),
        ("Committed Utilization",           gl.committed_utilization_pct,      _FMT_PCT),
        ("Monthly Payment",                 gl.monthly_payment,                _FMT_USD),
        (f"{term}-Year TCV",                gl.tcv,                            _FMT_USD),
        ("Colocation (term)",               gl.colo_total if gl.colo_total > 0 else None, _FMT_USD),
        (f"TCV incl. Colo",                 gl.tcv_with_colo,                  _FMT_USD),
        (f"{gl.provider} {term}-Year Equiv",gl.cloud_total,                    _FMT_USD),
        ("Cloud Egress (term)",             gl.cloud_egress_total if gl.cloud_egress_total > 0 else None, _FMT_USD),
        ("Gross Savings vs Cloud",          gl.savings_vs_cloud_gross,         _FMT_USD),
        ("Gross Savings %",                 gl.savings_vs_cloud_pct / 100,     _FMT_PCT),
        ("Effective $/GPU-hr (Consumption)",  gl.cost_per_gpu_hr_effective,      _FMT_USD4),
        (f"{gl.provider} $/GPU-hr",         gl.cloud_gpu_hr_rate,              _FMT_USD4),
        ("Break-even Committed Util",       gl.breakeven_utilization_pct if gl.breakeven_utilization_pct else None, _FMT_PCT),
    ]

    for i, (lbl, val, fmt) in enumerate(metrics):
        if val is None:
            continue
        f = _alt_fill(i)
        c1 = ws.cell(row=r, column=1, value=lbl); c1.font = _FONT_LABEL; c1.fill = f; c1.alignment = _ALIGN_L
        c2 = ws.cell(row=r, column=2, value=val); c2.font = _FONT_TOTAL; c2.fill = f; c2.alignment = _ALIGN_R; c2.number_format = fmt
        for c in range(3, 6): ws.cell(row=r, column=c).fill = f
        r += 1

    ws.freeze_panes = "A7"


def _build_gl_tokenomics_sheet(wb, tokenomics, tok_demand, gl, term, today):
    ws = wb.create_sheet("Token Economics")
    ws.sheet_view.showGridLines = False
    _title_block(ws, "Token Economics — Consumption", f"Platform vs Cloud API cost per 1M tokens  ·  {term}-Year Term", today)

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18

    r = 6
    _section_header(ws, r, "COST PER 1M TOKENS", 5); r += 1
    _hdr_row(ws, r, ["Scenario", "Cost / 1M Tokens", "", "", ""], fill=_FILL_NAVY); r += 1

    rows = [
        ("Platform Consumption @ 50% util", tokenomics.platform_cost_at_50pct_util),
        ("Platform Consumption @ 70% util", tokenomics.platform_cost_at_70pct_util),
        ("Platform Consumption @ 90% util", tokenomics.platform_cost_at_90pct_util),
    ]
    from data.constants import CLOUD_MODEL_PRICES
    in_pct = 1.0 - tokenomics.output_token_pct
    out_pct = tokenomics.output_token_pct
    for mn in tok_demand.get("cloud_models", []):
        mp = CLOUD_MODEL_PRICES.get(mn)
        if mp:
            rows.append((mn, mp["input"] * in_pct + mp["output"] * out_pct))

    for i, (lbl, cost) in enumerate(rows):
        f = _alt_fill(i)
        c1 = ws.cell(row=r, column=1, value=lbl); c1.font = _FONT_LABEL; c1.fill = f; c1.alignment = _ALIGN_L
        c2 = ws.cell(row=r, column=2, value=cost); c2.font = _FONT_VALUE; c2.fill = f; c2.alignment = _ALIGN_R; c2.number_format = _FMT_USD2
        for c in range(3, 6): ws.cell(row=r, column=c).fill = f
        r += 1
