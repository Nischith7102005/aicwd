# Dashboard redesign · A/B test package (GA4 + Looker Studio)

One objective: determine whether a **redesigned dashboard** is measurably easier to navigate
and work with than the **current dashboard**, using **Google Analytics 4** to measure and
**Looker Studio** to present — no HTML dashboard, no static report.

| Version | What it is |
| --- | --- |
| **A · control** | `frontend/dashboard.html` exactly as it exists today. Twelve KPI cards in a flat grid — token efficiency, cognitive waste gauge, semantic drift timeline, adversarial log console, hallucination / censorship / bias bars, latency, CRI card, four risk gauges, security timeline, risk breakdown. No grouping, no in-page navigation, no filters. |
| **B · redesign** | Same data, reorganised for work: KPI band on top, grouped sections, sticky section navigation, filters, risk detail behind a summary. |

## Files

| File | Purpose |
| --- | --- |
| `dashboard_ab_workbook.xlsx` | Import into Google Sheets. Paste real GA4 counts → rates, relative lift, two-proportion z-test, p-value, 95% CI, required sample size, guardrails, an automatic ship / don't-ship verdict and ready-to-paste report sentences. **Ships blank on purpose.** |
| `LOOKER_STUDIO_BUILD.md` | Click-by-click recipe for the Google dashboard: GA4 fields to register, calculated fields to paste, the chart page and the method page, publishing. |
| `build_workbook.py` | Regenerates the workbook. |
| `test_workbook.py` | 16 checks: structure, blank-safety, all five verdict branches, statistics vs an independent calculation. |
| `test_ab.js` | 16 checks on the GA4 tagging script (assignment, exposure, interaction, error, load events). |
| `verify.sh` | Rebuild + both test suites in one command. |
| `../frontend/ab.js` | Tags the version in GA4 and records the usability events. Already loaded by `dashboard.html`; no visual change. |

## The measurement, in one paragraph

GA4 cannot split traffic (Optimize was retired in 2023), so `frontend/ab.js` labels which
design a visit belongs to. While the old dashboard is live every visit is tagged
`A_control`; on launch day one constant (`CURRENT_VERSION`) becomes `B_redesign` and every
later visit is tagged accordingly — a pre/post design with equal-length periods. A concurrent
50/50 split is also supported (`MODE = 'split'`) once something actually serves two designs.
The primary outcome is the key event **`dashboard_deep_workflow`**, which fires when a visitor
uses two or more kinds of interaction in one visit (a chart plus a control, say): that is what
"easier to navigate and work with" means in behavioural terms. Engagement rate, sessions per
user, load time, error rate and traffic-mix shares are guardrails, so a prettier but slower or
more confusing dashboard cannot win.

## Build the Google dashboard (short version)

1. **GA4 → Admin → Custom definitions** — register `dashboard_version` (User scope) plus
   `experiment_name`, `experiment_variant`, `element_kind`, `error_type` (Event scope) and the
   custom metric `load_ms`. Mark `dashboard_deep_workflow` as a key event. *Do this before
   collecting data — GA4 custom dimensions are not retroactive.*
2. **Looker Studio → Create → Report → Add data → Google Analytics → GA4**, then follow
   `LOOKER_STUDIO_BUILD.md` (11 charts + a method page).
3. Paste the chart numbers into **Inputs** in the workbook, import the verdict and the
   sentences back into the report's text boxes.

## Rules the workbook enforces

1. Nothing is claimed before real numbers are pasted — every result cell stays blank and the
   verdict reads "waiting for numbers".
2. A lift counts only if **p < 0.05**, the **95% CI excludes zero**, both periods are the same
   length with a comparable traffic mix, and no guardrail regressed.
3. Underpowered tests are labelled inconclusive, so a redesign cannot ship on noise.
4. The illustrative tab is marked as invented arithmetic and is never a result.

## Verify

```bash
bash "experiments/dashboard-redesign/verify.sh"
```

## Related existing material

- `analytics/` — product-analytics pack (synthetic data, Tableau workbook).
- `product analytics/` — Chapter 4 implementation report; it states that no A/B test has been
  executed yet. This folder is the missing piece: the design of that test and the report it
  feeds.
