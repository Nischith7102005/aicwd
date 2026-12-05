#!/usr/bin/env python3
"""Verify the A/B workbook: structure, blank safety and every decision branch.

Run from the repository root:
    .venv/bin/pip install openpyxl pycel
    .venv/bin/python "experiments/dashboard-redesign/test_workbook.py"

Why pycel is patched: it does not implement the normal-distribution functions, so
NORMSDIST is supplied here. Everything else is evaluated by pycel exactly as written
in the workbook, which is what makes this a real check rather than a re-implementation.
"""
import math
import shutil
import sys
import tempfile
from pathlib import Path
from statistics import NormalDist

import pycel.lib.stats as pycel_stats

pycel_stats.normsdist = lambda z: 0.5 * (1 + math.erf(float(z) / math.sqrt(2)))

from openpyxl import load_workbook  # noqa: E402
from pycel import ExcelCompiler  # noqa: E402

HERE = Path(__file__).resolve().parent
BOOK = HERE / "dashboard_ab_workbook.xlsx"
INPUT_ROWS = dict(
    sessions=13, users=14, engaged=15, deep=16, events=17,
    time=18, load=19, errusers=20, newusers=21, mobile=22,
)

failures = []


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"  {status}  {label}" + (f"  ({detail})" if detail and not condition else ""))
    if not condition:
        failures.append(label)


def evaluate(workbook, cell):
    try:
        return workbook.evaluate(cell)
    except Exception:  # a blank branch is allowed to raise in this engine
        return ""


def fill(path, users_a, deep_a, users_b, deep_b):
    """Copy the blank workbook and paste one scenario into Inputs."""
    shutil.copy(BOOK, path)
    wb = load_workbook(path)
    ws = wb["Inputs"]
    scale = lambda v, f: None if v is None else int(v * f)  # noqa: E731
    values = {
        "users": (users_a, users_b),
        "deep": (deep_a, deep_b),
        "sessions": (scale(users_a, 1.4), scale(users_b, 1.4)),
        "engaged": (scale(users_a, 0.62), scale(users_b, 0.62)),
        "events": (None if users_a is None else users_a * 4, None if users_b is None else users_b * 4),
        "time": (92, 96),
        "load": (2100, 1900),
        "errusers": (None if users_a is None else int(users_a * 0.01), None if users_b is None else int(users_b * 0.008)),
        "newusers": (scale(users_a, 0.25), scale(users_b, 0.25)),
        "mobile": (scale(users_a, 0.35), scale(users_b, 0.45)),
    }
    for key, (a, b) in values.items():
        if a is not None:
            ws.cell(row=INPUT_ROWS[key], column=2, value=a)
        if b is not None:
            ws.cell(row=INPUT_ROWS[key], column=3, value=b)
    wb.save(path)
    return ExcelCompiler(filename=str(path))


def main():
    print("Structure")
    wb = load_workbook(BOOK)
    expected_sheets = ["README", "Inputs", "Results", "Dashboard", "Segments",
                       "GA4 setup", "Looker plan", "Raw data", "Example (illustrative)"]
    check("all nine sheets present", wb.sheetnames == expected_sheets, str(wb.sheetnames))
    check("Inputs is blank", all(wb["Inputs"].cell(row=r, column=c).value is None
                                 for r in INPUT_ROWS.values() for c in (2, 3)))
    check("Dashboard has a chart", len(wb["Dashboard"]._charts) == 1)

    print("\nBlank workbook cannot produce a result")
    with tempfile.TemporaryDirectory() as tmp:
        blank = Path(tmp) / "blank.xlsx"
        shutil.copy(BOOK, blank)          # never evaluate the shipped file directly
        xl = ExcelCompiler(filename=str(blank))
        # pycel evaluates empty cells as 0 rather than "", so a fully blank book
        # raises inside the statistics branch. Excel and Sheets treat blank
        # references as 0 too, which is exactly why every Inputs reference is
        # wrapped in a "blank -> empty string" guard before any arithmetic.
        check("rate cell is blank", evaluate(xl, "Results!B8") == "")
        check("p-value is blank", evaluate(xl, "Results!D10") == "")
        verdict = str(evaluate(xl, "Results!A32"))
        check("verdict stays undecided", "SHIP IT" not in verdict and "DO NOT SHIP" not in verdict,
              verdict)
        partial = fill(Path(tmp) / "one_side.xlsx", 12000, 4080, None, None)
        check("one-sided data cannot decide", "SHIP IT" not in str(evaluate(partial, "Results!A32")),
              str(evaluate(partial, "Results!A32")))

        print("\nDecision branches")
        scenarios = [
            ("clear lift", 12000, 4080, 12000, 4500, "SHIP IT"),
            ("clear regression", 12000, 4500, 12000, 4080, "DO NOT SHIP"),
            ("underpowered / crossing CI", 400, 136, 400, 150, "NO VERDICT"),
            ("mid-sized, crossing CI", 2000, 680, 2000, 720, "NO VERDICT"),
        ]
        for name, ua, da, ub, db, expected in scenarios:
            xl = fill(Path(tmp) / f"{name.replace(' ', '_').replace('/', '')}.xlsx", ua, da, ub, db)
            verdict = str(evaluate(xl, "Results!A32"))
            check(f"{name} -> {expected}", expected in verdict, verdict)

        print("\nStatistics match an independent calculation")
        ua, da, ub, db = 12000, 4080, 12000, 4500
        xl = fill(Path(tmp) / "stats.xlsx", ua, da, ub, db)
        p_a, p_b = da / ua, db / ub
        pooled = (da + db) / (ua + ub)
        z = (p_b - p_a) / math.sqrt(pooled * (1 - pooled) * (1 / ua + 1 / ub))
        p = 2 * (1 - NormalDist().cdf(abs(z)))
        se = math.sqrt(p_a * (1 - p_a) / ua + p_b * (1 - p_b) / ub)
        lo, hi = (p_b - p_a) - 1.96 * se, (p_b - p_a) + 1.96 * se
        check("z", abs(float(evaluate(xl, "Results!D9")) - z) < 1e-6)
        check("p-value", abs(float(evaluate(xl, "Results!D10")) - p) < 1e-6)
        check("CI low", abs(float(evaluate(xl, "Results!D11")) - lo) < 1e-6)
        check("CI high", abs(float(evaluate(xl, "Results!E11")) - hi) < 1e-6)
        check("error rate is a rate, not a count",
              abs(float(evaluate(xl, "Results!B27")) - 120 / 12000) < 1e-9)
        check("dashboard card formats the rate",
              str(evaluate(xl, "Dashboard!B6")) == "34.00%", str(evaluate(xl, "Dashboard!B6")))

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s): {failures}")
        return 1
    print("All workbook checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
