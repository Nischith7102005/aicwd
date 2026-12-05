# Live Google Sheet — verified cell map

Spreadsheet: **Dashboard A/B — Old Design vs Redesign (GA4)**
ID: `1OK-NrIgIB76q8u3Jy9RssbgxxSfHzYCDOrtx1vG9Xaw`
URL: https://docs.google.com/spreadsheets/d/1OK-NrIgIB76q8u3Jy9RssbgxxSfHzYCDOrtx1vG9Xaw/edit

This file documents the **real Google row numbers**, which differ from the
`openpyxl` offsets in `build_workbook.py`. Formulas were authored against xlsx
offsets and had to be re-pointed; use this map, not the xlsx, when editing the
live sheet.

## Inputs
| Row | A | B | C |
|----|----|----|----|
| 3 | Total users | control | variant |
| 4 | Deep-workflow users | control | variant |
| 5 | Sessions | control | variant |
| 6 | Engaged sessions | control | variant |
| 7 | Avg engagement time (s) | control | variant |
| 8 | Avg page load (ms) | control | variant |
| 9 | Users with an error | control | variant |
| 10 | New users | control | variant |
| 11 | Mobile users | control | variant |
| 13 | Experiment name | | |
| 14 | Control period | | |
| 15 | Variant period | | |
| 16 | Design mode | | |
| 17 | Minimum detectable lift | `0.10` | |

## Results
| Cell | Meaning |
|----|----|
| B4 / C4 | Deep-workflow users |
| B5 / C5 | Total users |
| B6 / C6 | Deep-workflow rate (=B4/B5) |
| D6 | Gap (C6-B6) |
| E6 | Relative lift (D6/ABS(B6)) |
| **D9** | z-statistic |
| **D10** | two-sided p-value — `2*(1-NORMSDIST(ABS(D9)))` |
| D11 | Significant at 5%? |
| **D12 / D13** | 95% CI lower / upper |
| B16 | Baseline rate (mirrors B6) |
| B17 | MDE (mirrors `Inputs!B17`, default 0.1) |
| D18 | Users required per period |
| D19 | Users you have (smaller period) |
| D20 | Enough data? |
| B23:E27 | Guardrails: engagement rate, sessions/user, eng time, load, error rate |
| B28:E29 | New-user share, mobile share |
| **A32** | Verdict sentence |
| A35:A38 | Paste-ready sentences |

Guardrail change columns are **D23:D29** and **E23:E29** (change, change %).
The old build script pointed these at rows 20–26, which read blank cells.

## Dashboard
| Row | Contents |
|----|----|
| 2 | Title bar (dark, 18 pt white) |
| 5 | Card headers: Deep workflow old / new / relative lift / p-value |
| 6 | Card values → `Results!B6`, `C6`, `E6`, `D10` (p shown as `< 0.001` when tiny) |
| 9 | Section header "VARIANT COMPARISON" |
| 10 | Table header |
| 11 | Old design row → `Results!B6 / B23 / B24 / B26` |
| 12 | New design row → `Results!C6 / C23 / C24 / C26` |
| 14 | Verdict label |
| 15 | `=Results!A32` |
| 17 | Explainer header |
| 18 | Explainer text |
| 20 | Guardrails header |
| 21 | Guardrail table header (Metric / A_control / B_redesign / Change / Change %) |
| 22–26 | Engagement rate, sessions/user, eng time, load, error rate |
| 28 | Data-quality header |
| 29–31 | Enough? / users have / users required |

All value cells use `IF(x="","n/a",x)` so an empty Inputs tab reads as `n/a`
rather than `0` or a spreadsheet error.

## Known limits of this surface
- `add_chart` / `update_chart` in the connector do not persist the Y-series, so
  charts were removed rather than left blank. Add charts by hand from
  Dashboard!A11:E12 if you want them.
- There is no delete-spreadsheet tool; unused scratch copies must be trashed
  from Drive by hand.

## Verification run (temporary, then cleared)
12000/4080 vs 12000/4500 →
34.00% / 37.50%, gap 3.50 pp, lift 10.29%, z 5.656777, p 1.54e-8,
CI +2.29 to +4.71 pp, 3118 users required per period, verdict **SHIP IT**.

Reverse case (4500 vs 4080) → **DO NOT SHIP**. Blank inputs → **WAITING FOR NUMBERS**.
