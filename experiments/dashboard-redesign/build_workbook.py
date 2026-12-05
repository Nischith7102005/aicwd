#!/usr/bin/env python3
"""Build the Dashboard Redesign A/B workbook (opens in Google Sheets / Excel).

The workbook is the calculation engine behind the Looker Studio A/B dashboard:

  Inputs     -> paste counts exported from GA4 for A_control and B_redesign
  Results    -> rates, lifts, z-tests, confidence intervals, sample-size needs,
                guardrails and the ship / don't-ship decision
  Dashboard  -> scorecards + charts (also usable on its own in Google Sheets)
  Segments   -> device / new-vs-returning cuts, same tests
  GA4 setup  -> the custom definitions and key events to register
  Looker plan-> chart-by-chart build checklist for the Looker Studio report
  Raw data   -> paste the raw GA4 CSV exports here (template header included)
  Example    -> ILLUSTRATIVE arithmetic only, clearly labelled, not real data

Run from the repository root:
    python3 -m venv .venv
    .venv/bin/pip install openpyxl
    .venv/bin/python "experiments/dashboard-redesign/build_workbook.py"

No network access, no GA4 calls: the file ships with empty input cells so it can
never be mistaken for measured results. Nothing here invents an outcome.
"""
from math import sqrt
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUT = Path(__file__).resolve().parent
FILE = OUT / "dashboard_ab_workbook.xlsx"

# ── palette (matches the analytics pack) ────────────────────────────────────
NAVY = "142B49"
TEAL = "008C95"
BLUE = "387ED1"
ORANGE = "DF8735"
RED = "BD4E55"
GREEN = "2F7D4F"
GREY = "607387"
PALE = "EDF5FA"
CREAM = "FFF4E8"
WHITE = "FFFFFF"
INPUT_FILL = "FFF9E6"

thin = Side(style="thin", color="D5DEE7")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

TITLE = Font(name="Calibri", size=18, bold=True, color=WHITE)
H2 = Font(name="Calibri", size=12, bold=True, color=WHITE)
LABEL = Font(name="Calibri", size=11, color=NAVY)
LABEL_B = Font(name="Calibri", size=11, bold=True, color=NAVY)
SMALL = Font(name="Calibri", size=9, color=GREY)
NOTE = Font(name="Calibri", size=9, italic=True, color=GREY)
VALUE = Font(name="Calibri", size=11, color=NAVY)
VALUE_BOLD = Font(name="Calibri", size=11, bold=True, color=NAVY)
BANNER = Font(name="Calibri", size=14, bold=True, color=WHITE)

FILL_TITLE = PatternFill("solid", fgColor=NAVY)
FILL_SECTION = PatternFill("solid", fgColor=TEAL)
FILL_HEAD = PatternFill("solid", fgColor=PALE)
FILL_INPUT = PatternFill("solid", fgColor=INPUT_FILL)
FILL_NOTE = PatternFill("solid", fgColor=CREAM)

PCT = "0.00%"
PCT_SIGNED = "+0.00%;-0.00%"
PCT1 = "0.0%"
NUM = "#,##0"
NUM1 = "#,##0.0"
DEC2 = "0.00"
DEC3 = "0.000"
P = "0.0000"
MS = "#,##0 \"ms\""

WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)

# ── input rows on the Inputs sheet (single source of truth) ─────────────────
INPUTS = [
    ("sessions", "Sessions", "Sessions where Page path starts with /dashboard (both designs)", NUM),
    ("users", "Total users", "Users who viewed the dashboard", NUM),
    ("engaged", "Engaged sessions", "Engaged sessions on the dashboard page", NUM),
    ("deep", "Users with >=1 deep workflow", "Users who triggered the key event dashboard_deep_workflow", NUM),
    ("events", "Event count (all events)", "All events recorded on dashboard pages", NUM),
    ("time", "Avg engagement time / session", "Seconds, GA4 'Average engagement time per session'", NUM1),
    ("load", "Avg page load time", "Average of the load_ms parameter on dashboard_ready", MS),
    ("errusers", "Users with >=1 dashboard error", "Users who triggered dashboard_error", NUM),
    ("newusers", "New users", "GA4 'New users' on the dashboard page", NUM),
    ("mobile", "Mobile users", "Users with Device category = mobile", NUM),
]
IN_ROW = {key: 13 + i for i, (key, *_rest) in enumerate(INPUTS)}
IN_COL_A = "B"
IN_COL_B = "C"


def abs_in(key, arm="a"):
    """Reference to an Inputs cell, collapsed to "" when it has not been filled.

    Spreadsheet engines disagree about empty cells: some read them as 0, some as
    "". Treating a blank cell as "" everywhere is the only way the workbook can
    never compute a "0 users / 0 deep workflow" result out of a blank form.
    """
    col = IN_COL_A if arm == "a" else IN_COL_B
    ref = f"Inputs!${col}${IN_ROW[key]}"
    return f'IF(OR({ref}="",NOT(ISNUMBER({ref}))),"",{ref})'



# ── reusable workbook helpers ───────────────────────────────────────────────
def sheet(wb, name, widths, tab_color):
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = tab_color
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    return ws


def banner(ws, text, subtitle, last_col):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    c = ws.cell(row=1, column=1, value=text)
    c.font = TITLE
    c.fill = FILL_TITLE
    c.alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[1].height = 34
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_col)
    c2 = ws.cell(row=2, column=2 - 1, value=subtitle)
    c2.font = SMALL
    c2.alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[2].height = 18


def section(ws, row, text, last_col, fill=FILL_SECTION):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    c = ws.cell(row=row, column=1, value=text)
    c.font = H2
    c.fill = fill
    c.alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[row].height = 22


def label_value(ws, row, label, value, fmt=None, note=None, bold=False, value_col=2, note_col=3):
    lc = ws.cell(row=row, column=1, value=label)
    lc.font = LABEL_B if bold else LABEL
    lc.alignment = Alignment(wrap_text=True, vertical="center")
    vc = ws.cell(row=row, column=value_col, value=value)
    vc.font = VALUE_BOLD if bold else VALUE
    vc.alignment = Alignment(horizontal="right", vertical="center")
    if fmt:
        vc.number_format = fmt
    vc.border = BORDER
    if note is not None:
        nc = ws.cell(row=row, column=note_col, value=note)
        nc.font = NOTE
        nc.alignment = WRAP
    return vc


def note_row(ws, row, text, last_col, fill=FILL_NOTE):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    c = ws.cell(row=row, column=1, value=text)
    c.font = NOTE
    c.fill = fill
    c.alignment = Alignment(wrap_text=True, vertical="top", indent=1)
    ws.row_dimensions[row].height = 30


# ═══════════════════════════════════════════════════════════════════════════
# INPUTS
# ═══════════════════════════════════════════════════════════════════════════
def build_inputs(wb):
    ws = sheet(wb, "Inputs", [40, 18, 20, 62], BLUE)
    banner(ws, "1. Inputs — paste your real GA4 numbers here",
           "Fill only the pale cells (columns B and C). Every other sheet recalculates automatically.", 4)

    meta = [
        ("Experiment name", "dashboard_redesign", "The experiment_name value sent by frontend/ab.js"),
        ("Design mode", "Pre/Post (sequential)", "Pre/Post for a before/after launch; split only for a real concurrent test"),
        ("Control label", "A_control", "Dashboard design unchanged"),
        ("Variant label", "B_redesign", "Dashboard design redesigned"),
        ("Control period", "", "e.g. 2026-11-01 to 2026-11-23 (same number of days as the variant period)"),
        ("Variant period", "", "e.g. 2026-11-24 to 2026-12-15"),
        ("Analyst / owner", "", ""),
        ("Show rates as", "A vs B side by side", "Layout hint only; the report is built in Looker Studio"),
    ]
    r = 4
    for name, default, help_text in meta:
        c = ws.cell(row=r, column=1, value=name)
        c.font = LABEL_B
        v = ws.cell(row=r, column=2, value=default)
        v.font = VALUE
        v.fill = FILL_INPUT
        v.border = BORDER
        h = ws.cell(row=r, column=4, value=help_text)
        h.font = NOTE
        h.alignment = WRAP
        r += 1

    dv = DataValidation(
        type="list",
        formula1='"Pre/Post (sequential),Concurrent split 50/50"',
        allow_blank=False,
        showDropDown=False,
    )
    ws.add_data_validation(dv)
    dv.add("B5")

    head = 12
    headers = ["Metric (GA4 / Looker field)", "A_control (old design)", "B_redesign (new design)",
               "Where to get it"]
    for i, h in enumerate(headers, start=1):
        c = ws.cell(row=head, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=GREY)
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[head].height = 30

    for key, label, where, fmt in INPUTS:
        row = IN_ROW[key]
        lc = ws.cell(row=row, column=1, value=label)
        lc.font = LABEL
        lc.alignment = Alignment(wrap_text=True, vertical="center")
        for col in (2, 3):
            v = ws.cell(row=row, column=col, value=None)  # empty on purpose
            v.fill = FILL_INPUT
            v.border = BORDER
            v.number_format = fmt
            v.font = VALUE
        wc = ws.cell(row=row, column=4, value=where)
        wc.font = NOTE
        wc.alignment = WRAP
        ws.row_dimensions[row].height = 26

    r = IN_ROW["mobile"] + 2
    section(ws, r, "How to export each number from GA4", 4)
    steps = [
        ("Fastest route", "GA4 → Explore → Blank exploration. Dimension: Page path or the custom dimension Dashboard version. Metrics: Sessions, Total users, Engaged sessions, Average engagement time per session, Event count, New users. Filter Page path contains dashboard and set the date range to one period. Run once per period."),
        ("Deep workflow", "Same exploration, add a filter Event name = dashboard_deep_workflow and read 'Total users'. That is 'Users with >=1 deep workflow'."),
        ("Load time & errors", "Explore with Event name = dashboard_ready → metric 'Average' of the custom metric load_ms. Then Event name = dashboard_error → 'Total users'."),
        ("Or from Looker Studio", "Build the chart in Looker Studio, hover the chart, use the three-dot menu → Export → CSV, and paste the values here."),
        ("Rule", "Use the SAME definition, filters and date length for both periods. Do not compare 28 days of A with 10 days of B."),
    ]
    for name, text in steps:
        r += 1
        c = ws.cell(row=r, column=1, value=name)
        c.font = LABEL_B
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        t = ws.cell(row=r, column=2, value=text)
        t.font = LABEL
        t.alignment = WRAP
        ws.row_dimensions[r].height = 46

    note_row(ws, r + 2,
             "The workbook ships empty on purpose. Until you paste numbers, Results keeps every cell blank and shows "
             "'WAITING FOR NUMBERS' — there is no zero-rate design, and nothing here can be mistaken for a measured "
             "result. The 'Example' tab shows the arithmetic with clearly labelled invented values.",
             4)
    ws.freeze_panes = "A13"
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# RESULTS — rates, lifts, hypothesis tests, decision
# ═══════════════════════════════════════════════════════════════════════════
RES_COLS = [42, 14, 14, 14, 16, 44]


def results_layout(ws, title, subtitle, input_prefix=None):
    """Write the fixed frame of a Results sheet and return key row numbers."""
    banner(ws, title, subtitle, len(RES_COLS))

    section(ws, 4, "Primary metric — users who completed a deep workflow (two or more kinds of dashboard interaction)", len(RES_COLS))
    head = 5
    for i, h in enumerate(["Metric", "A_control", "B_redesign", "Value 1 (diff / stat)", "Value 2 (lift / p / bound)", "Reading"], start=1):
        c = ws.cell(row=head, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=GREY)
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[head].height = 24
    return head


def build_results(wb):
    ws = sheet(wb, "Results", RES_COLS, TEAL)
    head = results_layout(ws, "2. Results — is the redesign measurably better?",
                          "All values are formulas over Inputs. Empty inputs leave the table blank, not zero.")

    A, B = abs_in("deep", "a"), abs_in("deep", "b")
    NA, NB = abs_in("users", "a"), abs_in("users", "b")
    rows = [
        (6, "Deep-workflow users (n)", f"={A}", f"={B}",
         '=IF(OR($B6="",$C6=""),"",$C6-$B6)', "—", "Raw counts behind the test",
         (NUM, NUM, "0", "0")),
        (7, "Total users in period (N)", f"={NA}", f"={NB}",
         '=IF(OR($B7="",$C7=""),"",$C7-$B7)', "—", "Denominator for the rate",
         (NUM, NUM, "0", "0")),
        (8, "Deep-workflow rate", '=IF(OR($B6="",$B7="",$B7=0),"",$B6/$B7)',
         '=IF(OR($C6="",$C7="",$C7=0),"",$C6/$C7)',
         '=IF(OR($B8="",$C8=""),"",$C8-$B8)',
         '=IF(OR($D8="",$B8="",$B8=0),"",$D8/ABS($B8))',
         "Difference in percentage points (D), relative lift (E)",
         (PCT, PCT, PCT_SIGNED, PCT_SIGNED)),
        (9, "z-statistic (two-proportion, pooled)", "—", "—",
         '=IF(OR($B6="",$C6="",$B7="",$C7="",$B7=0,$C7=0),"",'
         'IFERROR((($C6/$C7)-($B6/$B7))/SQRT((($B6+$C6)/($B7+$C7))*(1-(($B6+$C6)/($B7+$C7)))*(1/$B7+1/$C7)),""))',
         "—", "How many standard errors the gap is", (DEC2, DEC3, DEC3, DEC3)),
        (10, "Two-sided p-value", "—", "—",
         '=IF($D9="","",2*(1-NORMSDIST(ABS($D9))))',
         '=IF($D10="","",IF($D10<0.05,"significant at 5%","not significant"))',
         "Probability of a gap this large if the designs were equal", (DEC3, DEC3, P, DEC3)),
        (11, "95% confidence interval of the gap", "—", "—",
         '=IF(OR($B8="",$C8="",$B7=0,$C7=0),"",($C8-$B8)-1.96*SQRT($B8*(1-$B8)/$B7+$C8*(1-$C8)/$C7))',
         '=IF(OR($B8="",$C8="",$B7=0,$C7=0),"",($C8-$B8)+1.96*SQRT($B8*(1-$B8)/$B7+$C8*(1-$C8)/$C7))',
         "Lower bound (D) and upper bound (E). If it crosses 0 there is no winner.",
         (PCT_SIGNED, PCT_SIGNED, PCT_SIGNED, PCT_SIGNED)),
    ]
    for row, label, b_val, c_val, d_val, e_val, reading, fmts in rows:
        lc = ws.cell(row=row, column=1, value=label)
        lc.font = LABEL_B
        lc.alignment = Alignment(wrap_text=True, vertical="center")
        for col, val, fmt in ((2, b_val, fmts[0]), (3, c_val, fmts[1]), (4, d_val, fmts[2]), (5, e_val, fmts[3])):
            cell = ws.cell(row=row, column=col, value=val)
            cell.font = VALUE
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = BORDER
            if fmt not in ("0",):
                cell.number_format = fmt
        rc = ws.cell(row=row, column=6, value=reading)
        rc.font = NOTE
        rc.alignment = WRAP
        ws.row_dimensions[row].height = 30

    # ── sample size needed ────────────────────────────────────────────────
    section(ws, 13, "Sample size needed to trust this result", len(RES_COLS))
    label_value(ws, 14, "Minimum detectable relative lift", 0.10, PCT,
                "How big a change you want to be able to detect. 10% relative is a common floor.")
    ws.cell(row=14, column=2).fill = FILL_INPUT
    label_value(ws, 15, "Baseline rate used", '=IF($B8="","",$B8)', PCT,
                "Taken from the control period; overwrite if you want to plan with another baseline.")
    ws.cell(row=15, column=2).fill = FILL_INPUT
    label_value(ws, 16, "Users required per group",
                '=IF(OR($B15="",$B15<=0,$B15>=1,$B14<=0),"",ROUNDUP('
                '(1.96*SQRT(2*$B15*(1-$B15))'
                '+0.8424*SQRT($B15*(1-$B15)+MIN($B15*(1+$B14),0.9999)*(1-MIN($B15*(1+$B14),0.9999))))^2'
                '/(MIN($B15*(1+$B14),0.9999)-$B15)^2,0))', NUM,
                "Two-sided 5%, 80% power approximation. Needs the baseline rate first.")
    label_value(ws, 17, "Users you actually have (smaller period)",
                '=IF(OR($B7="",$C7=""),"",MIN($B7,$C7))', NUM,
                "Compare with the row above.")
    label_value(ws, 18, "Powered?",
                '=IF(OR($B16="",$B17=""),"",IF($B17>=$B16,"Yes - enough users to detect a "&TEXT($B14,"0%")&" lift",'
                '"No - a flat result would be inconclusive"))', None,
                "An underpowered test is how redesigns get shipped on noise.", bold=True)

    # ── guardrails ────────────────────────────────────────────────────────
    section(ws, 20, "Supporting metrics — the redesign must not win by making the product worse elsewhere", len(RES_COLS))
    for i, h in enumerate(["Metric", "A_control", "B_redesign", "Change", "Relative", "What a bad result looks like"], start=1):
        c = ws.cell(row=21, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=NAVY)
        c.fill = FILL_HEAD
        c.alignment = CENTER
        c.border = BORDER

    def ratio(num_key, den_key, arm):
        num, den = abs_in(num_key, arm), abs_in(den_key, arm)
        return f'=IF(OR({num}="",{den}="",NOT(ISNUMBER({num})),NOT(ISNUMBER({den})),{den}=0),"",{num}/{den})'

    guardrails = [
        ("Engagement rate", ratio("engaged", "sessions", "a"), ratio("engaged", "sessions", "b"), PCT,
         "Falling engagement means the new layout hides the value."),
        ("Sessions per user", ratio("sessions", "users", "a"), ratio("sessions", "users", "b"), DEC2,
         "Fewer visits per user than the old design."),
        ("Events per user", ratio("events", "users", "a"), ratio("events", "users", "b"), DEC2,
         "Less interaction overall, however pretty the page is."),
        ("Avg engagement time / session (s)", f'={abs_in("time", "a")}', f'={abs_in("time", "b")}', NUM1,
         "Users leaving faster than before."),
        ("Avg page load (ms)", f'={abs_in("load", "a")}', f'={abs_in("load", "b")}', MS,
         "The redesign is heavier. Fix that before celebrating a lift."),
        ("User error rate", ratio("errusers", "users", "a"), ratio("errusers", "users", "b"), PCT,
         "Broken charts or scripts on the new layout."),
        ("New-user share", ratio("newusers", "users", "a"), ratio("newusers", "users", "b"), PCT,
         "A shift here means the traffic mix changed, not the design."),
        ("Mobile user share", ratio("mobile", "users", "a"), ratio("mobile", "users", "b"), PCT,
         "A shift here means the two audiences are not comparable."),
    ]
    row = 21
    for name, fa, fb, fmt, bad in guardrails:
        row += 1
        lc = ws.cell(row=row, column=1, value=name)
        lc.font = LABEL
        lc.alignment = Alignment(wrap_text=True, vertical="center")
        lc.border = BORDER
        for col, formula in ((2, fa), (3, fb)):
            cell = ws.cell(row=row, column=col, value=formula)
            cell.font = VALUE
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = BORDER
            cell.number_format = fmt
        dcell = ws.cell(row=row, column=4, value=f'=IF(OR($B{row}="",NOT(ISNUMBER($B{row})),$C{row}="",NOT(ISNUMBER($C{row}))),"",$C{row}-$B{row})')
        dcell.font = VALUE
        dcell.alignment = Alignment(horizontal="center")
        dcell.border = BORDER
        dcell.number_format = PCT_SIGNED if fmt == PCT else fmt
        rcell = ws.cell(row=row, column=5, value=f'=IF(OR($D{row}="",NOT(ISNUMBER($D{row})),$B{row}=0),"",$D{row}/ABS($B{row}))')
        rcell.font = VALUE
        rcell.alignment = Alignment(horizontal="center")
        rcell.border = BORDER
        rcell.number_format = PCT_SIGNED
        ncell = ws.cell(row=row, column=6, value=bad)
        ncell.font = NOTE
        ncell.alignment = WRAP
        ws.row_dimensions[row].height = 26

    # ── verdict ───────────────────────────────────────────────────────────
    section(ws, 31, "Decision", len(RES_COLS))
    ws.merge_cells(start_row=32, start_column=1, end_row=32, end_column=len(RES_COLS))
    v = ws.cell(row=32, column=1,
                value='=IF(OR($B6="",$C6="",$B7="",$C7=""),'
                      '"WAITING FOR NUMBERS — paste the GA4 counts for both periods into the Inputs tab.",'
                      'IF($D10="","Not enough data to test. Check that both periods have users.",'
                      'IF(AND($D10<0.05,$D8>0,$D11>0),'
                      '"SHIP IT — B_redesign lifts deep workflow with 95% confidence. Confirm the guardrails above are flat or better.",'
                      'IF(AND($D10<0.05,$D8<0),'
                      '"DO NOT SHIP — the redesign is significantly worse on deep workflow.",'
                      'IF(AND($D11<0,$E11>0),'
                      '"NO VERDICT YET — the confidence interval crosses zero. Keep collecting balanced data.",'
                      '"INCONCLUSIVE — the gap is within noise. Check the power row; extend both periods equally if underpowered.")))))')
    v.font = BANNER
    v.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    v.fill = PatternFill("solid", fgColor=NAVY)
    ws.row_dimensions[32].height = 48

    note_row(ws, 34,
             "Interpretation rules: a lift only counts if (1) the two-sided p-value is below 0.05, (2) the 95% interval of "
             "the gap excludes zero, (3) both periods are the same length with a comparable traffic mix, and (4) no "
             "guardrail moved in the wrong direction. Anything else is a hypothesis, not a result.", len(RES_COLS))

    section(ws, 36, "Draft sentences you can paste into the Looker Studio text box", len(RES_COLS))
    lines = [
        ('="Control (old design): "&TEXT($B8,"0.00%")&" of "&TEXT($B7,"#,##0")&" dashboard users reached a deep workflow."',
         "Text block for variant A"),
        ('="Redesign (new design): "&TEXT($C8,"0.00%")&" of "&TEXT($C7,"#,##0")&" dashboard users reached a deep workflow."',
         "Text block for variant B"),
        ('="Difference: "&TEXT($D8*100,"+0.00;-0.00")&" percentage points ("&TEXT($E8,"+0.0%;-0.0%")&" relative), two-sided p = "&TEXT($D10,"0.000")&"."',
         "The headline sentence"),
        ('="95% confidence interval: "&TEXT($D11*100,"+0.00;-0.00")&" to "&TEXT($E11*100,"+0.00;-0.00")&" percentage points."',
         "Always show next to the p-value"),
    ]
    for i, (formula, hint) in enumerate(lines):
        row = 37 + i
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        c = ws.cell(row=row, column=1, value=formula)
        c.font = VALUE
        c.alignment = Alignment(vertical="center", indent=1)
        h = ws.cell(row=row, column=6, value=hint)
        h.font = NOTE
        h.alignment = WRAP
        ws.row_dimensions[row].height = 22

    ws.freeze_panes = "A6"
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# DASHBOARD — native Google Sheets page (and the reference for Looker Studio)
# ═══════════════════════════════════════════════════════════════════════════
def build_dashboard(wb):
    ws = sheet(wb, "Dashboard", [4, 32, 17, 17, 17, 44], TEAL)
    ws.sheet_view.zoomScale = 90
    banner(ws, "Dashboard redesign — A/B result",
           "A_control (design unchanged) vs B_redesign (redesigned for navigation and daily work)", 6)

    section(ws, 3, "Headline", 6)

    cards = [
        (5, 2, "Deep workflow · old design", '=IF(Results!$B$8="","—",TEXT(Results!$B$8,"0.00%"))', "share of dashboard users"),
        (5, 4, "Deep workflow · new design", '=IF(Results!$C$8="","—",TEXT(Results!$C$8,"0.00%"))', "share of dashboard users"),
        (9, 2, "Relative lift", '=IF(Results!$E$8="","—",TEXT(Results!$E$8,"+0.0%;-0.0%"))', "new vs old design"),
        (9, 4, "Two-sided p-value", '=IF(Results!$D$10="","—",TEXT(Results!$D$10,"0.000"))', "below 0.05 to trust it"),
    ]
    for top, col, title, formula, sub in cards:
        ws.merge_cells(start_row=top, start_column=col, end_row=top, end_column=col + 1)
        h = ws.cell(row=top, column=col, value=title)
        h.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        h.fill = PatternFill("solid", fgColor=TEAL)
        h.alignment = Alignment(horizontal="center", vertical="center")
        ws.merge_cells(start_row=top + 1, start_column=col, end_row=top + 1, end_column=col + 1)
        v = ws.cell(row=top + 1, column=col, value=formula)
        v.font = Font(name="Calibri", size=24, bold=True, color=NAVY)
        v.alignment = Alignment(horizontal="center", vertical="center")
        v.fill = FILL_HEAD
        ws.merge_cells(start_row=top + 2, start_column=col, end_row=top + 2, end_column=col + 1)
        s_ = ws.cell(row=top + 2, column=col, value=sub)
        s_.font = NOTE
        s_.alignment = Alignment(horizontal="center")
        for r_ in (top, top + 1, top + 2):
            for c_ in (col, col + 1):
                ws.cell(row=r_, column=c_).border = BORDER
        ws.row_dimensions[top + 1].height = 42

    section(ws, 13, "Variant comparison (this table feeds the chart)", 6)
    for i, h in enumerate(["Variant", "Deep workflow rate", "Engagement rate", "Sessions / user", "Read"], start=2):
        c = ws.cell(row=14, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=NAVY)
        c.fill = FILL_HEAD
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[14].height = 30

    table = [
        (15, "A_control — design unchanged", '=IF(Results!$B$8="","",Results!$B$8)',
         '=IF(Results!$B$22="","",Results!$B$22)', '=IF(Results!$B$23="","",Results!$B$23)', "Baseline period"),
        (16, "B_redesign — redesigned", '=IF(Results!$C$8="","",Results!$C$8)',
         '=IF(Results!$C$22="","",Results!$C$22)', '=IF(Results!$C$23="","",Results!$C$23)', "Variant period"),
    ]
    for row, label, f1, f2, f3, read in table:
        lc = ws.cell(row=row, column=2, value=label)
        lc.font = LABEL_B
        lc.alignment = Alignment(wrap_text=True, vertical="center")
        lc.border = BORDER
        for col, formula, fmt in ((3, f1, PCT), (4, f2, PCT), (5, f3, DEC2)):
            cell = ws.cell(row=row, column=col, value=formula)
            cell.number_format = fmt
            cell.font = VALUE
            cell.alignment = Alignment(horizontal="center")
            cell.border = BORDER
        rc = ws.cell(row=row, column=6, value=read)
        rc.font = NOTE
        rc.border = BORDER
        ws.row_dimensions[row].height = 26

    chart = BarChart()
    chart.type = "col"
    chart.style = 10
    chart.title = "Deep-workflow rate by dashboard version"
    chart.y_axis.title = "Share of dashboard users"
    chart.y_axis.numFmt = "0%"
    chart.height = 8
    chart.width = 16
    data = Reference(ws, min_col=3, min_row=14, max_row=16)
    cats = Reference(ws, min_col=2, min_row=15, max_row=16)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.legend = None
    ws.add_chart(chart, "B18")

    section(ws, 35, "Verdict", 6)
    ws.merge_cells(start_row=36, start_column=2, end_row=36, end_column=6)
    v = ws.cell(row=36, column=2, value="=Results!$A$32")
    v.font = Font(name="Calibri", size=12, bold=True, color=WHITE)
    v.fill = PatternFill("solid", fgColor=NAVY)
    v.alignment = Alignment(wrap_text=True, vertical="center", indent=1)
    ws.row_dimensions[36].height = 46

    note_row(ws, 38,
             "The chart stays empty until real numbers are pasted, so an unmeasured design can never look like a 0% "
             "result. This page recalculates from Inputs; the same numbers drive the Looker Studio report on the "
             "'Looker plan' tab.", 6)
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# SEGMENTS — device and new/returning cuts, same two-proportion test
# ═══════════════════════════════════════════════════════════════════════════
SEGMENT_BLOCKS = [
    ("Desktop", "Device category = desktop"),
    ("Mobile", "Device category = mobile"),
    ("New users", "GA4 New users (first session)"),
    ("Returning users", "Users minus New users"),
]


def build_segments(wb):
    ws = sheet(wb, "Segments", [30, 15, 15, 15, 15, 14, 14, 15, 38], ORANGE)
    banner(ws, "3. Segments — where does the redesign help, and where does it hurt?",
           "A redesign that lifts desktop and hurts mobile is not a win. Fill the pale cells per segment.", 9)

    heads = ["Segment", f"Users A", "Deep A", "Users B", "Deep B", "Rate A", "Rate B", "p-value", "Read"]
    for i, h in enumerate(heads, start=1):
        c = ws.cell(row=4, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=NAVY)
        c.fill = FILL_HEAD
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[4].height = 26

    row = 5
    for name, definition in SEGMENT_BLOCKS:
        lc = ws.cell(row=row, column=1, value=name)
        lc.font = LABEL_B
        lc.border = BORDER
        lc.alignment = Alignment(vertical="center")
        d = ws.cell(row=row, column=9, value=definition)
        d.font = NOTE
        d.alignment = WRAP
        for col in range(2, 6):
            cell = ws.cell(row=row, column=col)
            cell.fill = FILL_INPUT
            cell.border = BORDER
            cell.number_format = NUM
            cell.font = VALUE
        rate_a = ws.cell(row=row, column=6, value=f'=IF(OR(B{row}="",C{row}="",B{row}=0),"",C{row}/B{row})')
        rate_b = ws.cell(row=row, column=7, value=f'=IF(OR(D{row}="",E{row}="",D{row}=0),"",E{row}/D{row})')
        for cell in (rate_a, rate_b):
            cell.number_format = PCT
            cell.font = VALUE
            cell.alignment = Alignment(horizontal="center")
            cell.border = BORDER
        pval = ws.cell(row=row, column=8, value=(
            f'=IF(OR(B{row}="",C{row}="",D{row}="",E{row}="",B{row}=0,D{row}=0),"",'
            f'IFERROR(2*(1-NORMSDIST(ABS((E{row}/D{row}-C{row}/B{row})/SQRT(((C{row}+E{row})/(B{row}+D{row}))*(1-(C{row}+E{row})/(B{row}+D{row}))*(1/B{row}+1/D{row})))),""))'
        ))
        pval.number_format = P
        pval.font = VALUE
        pval.alignment = Alignment(horizontal="center")
        pval.border = BORDER
        verdict = ws.cell(row=row, column=9, value=(
            f'=IF(OR(F{row}="",G{row}="",H{row}=""),"{definition}",'
            f'IF(H{row}<0.05,IF(G{row}>F{row},"Sig. better in B","Sig. worse in B"),"No significant change"))'
        ))
        verdict.font = NOTE
        verdict.alignment = WRAP
        ws.row_dimensions[row].height = 24
        row += 1

    note_row(ws, row + 1,
             "Read segments before declaring a winner. A significant global lift driven entirely by desktop users usually "
             "means the mobile layout still needs work. p-values here are unadjusted: with four segments, treat p between "
             "0.05 and 0.0125 as suggestive only (Bonferroni).", 9)
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# GA4 SETUP — exact custom definitions and events
# ═══════════════════════════════════════════════════════════════════════════
def build_ga4_setup(wb):
    ws = sheet(wb, "GA4 setup", [22, 20, 18, 22, 58], BLUE)
    banner(ws, "4. GA4 setup — required before launch",
           "GA4 custom dimensions are NOT retroactive: register these first, then start the experiment.", 5)

    r = 4
    section(ws, r, "Custom definitions (Admin → Data display → Custom definitions → Create)", 5)
    r += 1
    heads = ["Name", "Scope", "Parameter", "Type", "Why it is needed"]
    for i, h in enumerate(heads, start=1):
        c = ws.cell(row=r, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=GREY)
        c.border = BORDER
        c.alignment = CENTER
    defs = [
        ("dashboard_version", "User", "dashboard_version", "Dimension",
         "Sticks the version to the user, so later events are attributed even days after the visit."),
        ("experiment_name", "Event", "experiment_name", "Dimension",
         "Lets one GA4 property hold several experiments without mixing them."),
        ("experiment_variant", "Event", "experiment_variant", "Dimension",
         "Variant reported on the impression event itself (auditing / cross-check)."),
        ("element_kind", "Event", "element_kind", "Dimension",
         "Which kind of interaction happened: chart, nav, control, filter."),
        ("error_type", "Event", "error_type", "Dimension", "script vs resource errors."),
        ("load_ms", "Event", "load_ms", "Metric (Integer)",
         "Dashboard load time; a redesign that is slower is not 'better to work with'."),
    ]
    for name, scope, param, kind, why in defs:
        r += 1
        for i, val in enumerate((name, scope, param, kind, why), start=1):
            c = ws.cell(row=r, column=i, value=val)
            c.font = VALUE_BOLD if i == 1 else VALUE
            c.alignment = WRAP
            c.border = BORDER
        ws.row_dimensions[r].height = 32

    r += 2
    section(ws, r, "Key events (Admin → Events → toggle 'Mark as key event')", 5)
    r += 1
    key_events = [
        ("dashboard_deep_workflow", "Primary outcome: a user actually worked in the dashboard (2+ interaction kinds)."),
        ("dashboard_ready", "Funnel step: dashboard rendered for the user."),
        ("dashboard_error", "Guardrail: a broken experience."),
    ]
    for name, why in key_events:
        ws.cell(row=r, column=1, value=name).font = VALUE_BOLD
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        ws.cell(row=r, column=2, value=why).font = VALUE
        ws.cell(row=r, column=2).alignment = WRAP
        r += 1

    r += 1
    section(ws, r, "Launch checklist", 5)
    checks = [
        "frontend/ab.js is loaded on dashboard pages (already wired into dashboard.html).",
        "CURRENT_VERSION is 'A_control' while the old design is live.",
        "The six custom definitions above exist in GA4 and say 'Active'.",
        "DebugView shows dashboard_version on the user and experiment_impression with the variant.",
        "dashboard_deep_workflow is marked as a key event.",
        "Both designs fire the same events. If B adds a button and A does not, note it — otherwise you are testing widgets, not layout.",
        "On launch day: set CURRENT_VERSION = 'B_redesign', deploy, and record the date. Do not change anything else that day.",
        "Keep the observation window equal on both sides (e.g. 4 weeks each) and do not 'peek' daily.",
    ]
    for text in checks:
        r += 1
        ws.cell(row=r, column=1, value="□").font = VALUE_BOLD
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        c = ws.cell(row=r, column=2, value=text)
        c.font = VALUE
        c.alignment = WRAP
        ws.row_dimensions[r].height = 24

    r += 2
    note_row(ws, r,
             "Why not just use Google Optimize? It was shut down in September 2023. GA4 analyses tests but does not run "
             "them, which is why the variant lives in ab.js as a label. For a concurrent test you need something that "
             "actually serves the two designs (server router, Cloudflare/Vercel edge split, or a testing tool) and then "
             "ab.js records the assigned version.", 5)
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# LOOKER STUDIO — field-by-field build plan for the Google dashboard
# ═══════════════════════════════════════════════════════════════════════════
def build_looker_plan(wb):
    ws = sheet(wb, "Looker plan", [6, 26, 30, 34, 40], TEAL)
    banner(ws, "5. Looker Studio build plan — the Google dashboard itself",
           "Your Looker Studio account is already connected to GA4. Build one report with two pages, top to bottom.", 5)

    r = 4
    section(ws, r, "Page 1 · 'Dashboard A/B'", 5)
    r += 1
    heads = ["#", "Component", "Field / setting", "Chart type", "Notes"]
    for i, h in enumerate(heads, start=1):
        c = ws.cell(row=r, column=i, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=GREY)
        c.border = BORDER
        c.alignment = CENTER

    rows = [
        ("Scorecard", "Sessions · filter Dashboard version = A_control", "Scorecard",
         "Comparison date range: set a custom range equal to the B period so the delta is fair."),
        ("Scorecard", "Sessions · filter Dashboard version = B_redesign", "Scorecard", "Second arm."),
        ("Scorecard", "Engagement rate · Dashboard version breakdown", "Scorecard", "Guardrail."),
        ("Scorecard", "Average engagement time per session · Dashboard version", "Scorecard",
         "Longer is better up to a point; check alongside events per user."),
        ("Scorecard", "Key events (dashboard_deep_workflow) · Dashboard version", "Scorecard",
         "Primary outcome."),
        ("Time series", "Date × Dashboard version · metric Sessions", "Time series",
         "Shows the launch date as a step; useful to spot a broken deploy day."),
        ("Column chart", "Dashboard version × Engagement rate", "Column", "Side-by-side guardrail."),
        ("Column chart", "Dashboard version × Sessions per user", "Column",
         "Custom field (see below)."),
        ("Bar chart", "Event name × Event count · filter Dashboard version", "Bar",
         "Compare which events each design produces. If B adds clicks on nav items, they appear here."),
        ("Table", "Dashboard version × Sessions, Users, Engaged sessions, Engagement rate, Avg engagement time, Key events, Key event rate",
         "Table with heatmap", "The evidence table for the appendix."),
        ("Pie / donut", "Device category × Sessions · filter Dashboard version", "Donut",
         "Do not declare a winner without checking that the device mix is comparable."),
        ("Text box", "Verdict sentence", "Text", "Paste from the Results tab (rows 'Draft sentences')."),
    ]
    for i, (comp, field, chart, notes) in enumerate(rows, start=1):
        r += 1
        vals = [i, comp, field, chart, notes]
        for col, val in enumerate(vals, start=1):
            c = ws.cell(row=r, column=col, value=val)
            c.font = VALUE_BOLD if col == 2 else VALUE
            c.alignment = WRAP
            c.border = BORDER
        ws.row_dimensions[r].height = 34

    r += 2
    section(ws, r, "Page 2 · 'Method & guardrails'", 5)
    extra = [
        ("Method notes", "Text box", "Experiment name, launch date, period lengths, metric definitions, who ran it."),
        ("Sample size", "Text box", "Users per arm vs the minimum from the Results tab."),
        ("Data quality", "Table", "Days with zero dashboard_ready, days with errors, missing dashboard_version (should be ~0)."),
        ("Segment heatmap", "Pivot-style table", "Device × version deep-workflow rate."),
    ]
    for comp, chart, notes in extra:
        r += 1
        ws.cell(row=r, column=2, value=comp).font = VALUE_BOLD
        ws.cell(row=r, column=3, value=chart).font = VALUE
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
        nc = ws.cell(row=r, column=3, value=f"{chart} — {notes}")
        nc.font = VALUE
        nc.alignment = WRAP
        for col in range(2, 6):
            ws.cell(row=r, column=col).border = BORDER
        ws.row_dimensions[r].height = 28

    r += 2
    section(ws, r, "Calculated fields to create in Looker Studio (Add field)", 5)
    r += 1
    for name, formula in [
        ("Sessions per user", "Sessions / Total users"),
        ("Key event rate", "Key events / Sessions"),
        ("Engagement rate %", "Engaged sessions / Sessions"),
        ("Deep workflow users", "Total users  ·  filtered by Event name = dashboard_deep_workflow"),
        ("Version label", "CASE WHEN Dashboard version = 'A_control' THEN 'A · design unchanged' WHEN Dashboard version = 'B_redesign' THEN 'B · redesigned' ELSE 'untagged' END"),
        ("Launch marker", "CASE WHEN Date >= DATE '2026-11-24' THEN 'after launch' ELSE 'before launch' END  (edit the date)"),
    ]:
        ws.cell(row=r, column=2, value=name).font = VALUE_BOLD
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
        c = ws.cell(row=r, column=3, value=formula)
        c.font = Font(name="Consolas", size=10, color=NAVY)
        c.alignment = WRAP
        c.fill = FILL_HEAD
        for col in range(2, 6):
            ws.cell(row=r, column=col).border = BORDER
        ws.row_dimensions[r].height = 28
        r += 1

    r += 1
    note_row(ws, r,
             "Free-tier limits that matter: Looker Studio caches a GA4 data source for up to 12 hours (use the refresh "
             "icon before you believe a number), and GA4 itself only exposes custom dimensions registered before the data "
             "was collected. Build the report once, then only paste numbers into it.", 5)
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# RAW DATA — template for pasting the real GA4 CSV export
# ═══════════════════════════════════════════════════════════════════════════
RAW_COLUMNS = [
    "date", "dashboard_version", "event_name", "device_category", "new_vs_returning",
    "sessions", "total_users", "engaged_sessions", "engaged_sessions_per_user",
    "avg_engagement_time_per_session", "event_count", "key_events", "page_views",
]


def build_raw_data(wb):
    ws = sheet(wb, "Raw data", [13, 20, 26, 17, 18, 11, 12, 16, 20, 26, 13, 12, 12], GREY)
    banner(ws, "6. Raw data — paste the GA4 export here",
           "Template header only. Export from GA4 (Explore → download) or Looker Studio (chart ⋮ → Export → CSV).", 13)

    for i, name in enumerate(RAW_COLUMNS, start=1):
        c = ws.cell(row=4, column=i, value=name)
        c.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[4].height = 30

    tips = [
        "One row per date × version × event (or whatever grain GA4 exports — keep it consistent).",
        "dashboard_version must be A_control or B_redesign; anything else is untagged traffic and should be excluded.",
        "Pivot this sheet in Google Sheets or a Looker Studio Sheet data source; the Inputs tab stays the single set of numbers used for the test.",
        "If you build a real Data Studio report from Looker Studio's own GA4 connector, this sheet is optional — it is here so the file still works offline or for a course submission.",
    ]
    for i, text in enumerate(tips):
        c = ws.cell(row=6 + i, column=1, value="•")
        c.font = SMALL
        ws.merge_cells(start_row=6 + i, start_column=2, end_row=6 + i, end_column=13)
        t = ws.cell(row=6 + i, column=2, value=text)
        t.font = NOTE
        t.alignment = WRAP
        ws.row_dimensions[6 + i].height = 20

    ws.freeze_panes = "A5"
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# EXAMPLE — illustrative arithmetic only, never real results
# ═══════════════════════════════════════════════════════════════════════════
def build_example(wb):
    ws = sheet(wb, "Example (illustrative)", [44, 16, 16, 16, 16, 46], RED)
    banner(ws, "Illustrative example — NOT your results",
           "Fake numbers, used only to show how the test behaves. Never copy these into a report.", 6)
    note_row(ws, 4, "Every number on this tab is invented. It exists so you can see what a real lift, a flat result and "
                    "an underpowered result look like before your own data arrives.", 6)

    section(ws, 6, "Worked example: 12,000 users per period, old 34.0% → new 37.5% deep workflow", 6)
    ex = [
        (7, "Users (N) per period", 12000, 12000),
        (8, "Deep-workflow users (n)", 4080, 4500),
        (9, "Rate", "=B8/B7", "=C8/C7"),
        (10, "Gap (B − A)", "", "=C9-B9"),
        (11, "Relative lift", "", "=C10/B9"),
        (12, "z", "", "=(C9-B9)/SQRT((B9*(1-B9)+C9*(1-C9))/B7)"),
        (13, "p (two-sided)", "", "=2*(1-NORMSDIST(ABS(C12)))"),
        (14, "95% CI (low / high)", "", "=C10-1.96*SQRT(B9*(1-B9)/B7+C9*(1-C9)/B7)"),
        (15, "95% CI high", "", "=C10+1.96*SQRT(B9*(1-B9)/B7+C9*(1-C9)/B7)"),
    ]
    for row, label, b_val, c_val in ex:
        lc = ws.cell(row=row, column=1, value=label)
        lc.font = LABEL_B
        lc.alignment = Alignment(wrap_text=True, vertical="center")
        bcell = ws.cell(row=row, column=2, value=b_val if b_val != "" else None)
        ccell = ws.cell(row=row, column=3, value=c_val if c_val != "" else None)
        for cell in (bcell, ccell):
            cell.font = VALUE
            cell.alignment = Alignment(horizontal="center")
            cell.border = BORDER
        if row in (9, 11, 14, 15):
            bcell.number_format = ccell.number_format = PCT_SIGNED if row in (11, 14, 15) else PCT
        elif row in (7, 8):
            bcell.number_format = ccell.number_format = NUM
        elif row in (10,):
            bcell.number_format = ccell.number_format = PCT_SIGNED
        elif row == 12:
            ccell.number_format = DEC2
        elif row == 13:
            ccell.number_format = P
    ws.cell(row=13, column=4, value='=IF(C13<0.05,"significant at 5%","not significant")').font = VALUE_BOLD
    ws.cell(row=14, column=5, value='=IF(C14>0,"CI excludes zero","CI crosses zero")').font = VALUE_BOLD
    ws.cell(row=14, column=4, value='=IF(C14>0,"interval excludes zero → trust the lift","interval crosses zero → no winner")').font = VALUE_BOLD

    note_row(ws, 16,
             "That example is significant only because the sample is large. With 800 users per period the same percentages "
             "would not clear the bar — which is exactly why the Results tab computes the sample size you actually need.", 6)
    return ws


# ═══════════════════════════════════════════════════════════════════════════
# README
# ═══════════════════════════════════════════════════════════════════════════
def build_readme(wb):
    ws = sheet(wb, "README", [3, 30, 90], NAVY)
    ws.sheet_view.showGridLines = False
    banner(ws, "Dashboard redesign · A/B workbook", "Version A = design unchanged · Version B = redesigned for navigation and daily work", 3)

    rows = [
        ("What this is", "The calculation + presentation pack for a before/after test of the monitr-ai dashboard design. "
                         "Open in Google Sheets (File → Import) or Excel. It is intentionally empty: the numbers come from your GA4."),
        ("1 · Inputs", "Paste the GA4 numbers for both periods into the pale cells."),
        ("2 · Results", "Rates, relative lift, z-test, p-value, confidence interval, required sample size, guardrails and an automatic verdict."),
        ("3 · Segments", "Desktop / mobile / new / returning cuts with the same test, to stop a desktop-only win being called a win."),
        ("4 · GA4 setup", "The six custom definitions and three key events to register before launch, plus the launch checklist."),
        ("5 · Looker plan", "Chart-by-chart build plan for the Looker Studio report, with calculated fields to paste."),
        ("6 · Raw data", "Template for the GA4 CSV export, if you want the workbook to be self-contained."),
        ("Example", "Illustrative arithmetic only. Not a result."),
        ("Dashboard", "A native Google Sheets scorecard — usable as-is, and the reference for the Looker Studio page."),
        ("Design decision recorded", "A = frontend/dashboard.html as it exists today (12 KPI cards in a flat grid: token efficiency, "
                                     "waste index, drift timeline, log console, six risk gauges, CRI, latency). B = the redesign: grouped "
                                     "sections, sticky navigation, filters, KPI band on top."),
        ("Honesty rule", "No uplift is claimed anywhere in this file. The verdict cell stays empty until real numbers are pasted, and "
                         "the p-value/CI rules decide the outcome — not the narrative."),
    ]
    r = 4
    for label, text in rows:
        lc = ws.cell(row=r, column=2, value=label)
        lc.font = LABEL_B
        lc.alignment = Alignment(vertical="top", wrap_text=True)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=3)
        tc = ws.cell(row=r, column=3, value=text)
        tc.font = VALUE
        tc.alignment = WRAP
        ws.row_dimensions[r].height = 42 if len(text) < 120 else 58
        r += 1

    r += 1
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
    c = ws.cell(row=r, column=2, value="Regenerate: .venv/bin/python \"experiments/dashboard-redesign/build_workbook.py\"")
    c.font = NOTE
    return ws


def main():
    wb = Workbook()
    wb.remove(wb.active)
    build_readme(wb)
    build_inputs(wb)
    build_results(wb)
    build_dashboard(wb)
    build_segments(wb)
    build_ga4_setup(wb)
    build_looker_plan(wb)
    build_raw_data(wb)
    build_example(wb)
    wb.calculation.fullCalcOnLoad = True
    wb.save(FILE)
    print(f"wrote {FILE} ({FILE.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
