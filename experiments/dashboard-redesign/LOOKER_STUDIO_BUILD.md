# Dashboard A/B — Looker Studio build guide

**What this is.** A build recipe for the Google-side report you asked for: one Looker Studio
report with two pages, comparing **Version A (dashboard design unchanged)** with
**Version B (redesigned dashboard)**. Your Looker Studio is already connected to GA4, so
nothing here needs new infrastructure — you add fields, drop charts, and style them.

**What this is not.** No file in this folder can create a Looker Studio report for you.
Looker Studio reports are objects inside your own Google account. This guide is the exact
sequence of clicks and the exact field formulas, so building it takes about 30–40 minutes.

| Companion file | Use |
| --- | --- |
| `dashboard_ab_workbook.xlsx` | Import into Google Sheets. Paste real GA4 numbers, get the p-value, CI, sample size, verdict and the report text. |
| `frontend/ab.js` | Already wired into `dashboard.html`. Tags the version in GA4 and records the usability events. |

---

## 0. Decide how the two versions exist

You need the old and new design to be *measurable*. Two valid ways:

| Approach | How it works | When to use |
| --- | --- | --- |
| **Pre/Post (recommended, simplest)** | Old design runs for N weeks, then new design replaces it. `CURRENT_VERSION` in `frontend/ab.js` flips from `A_control` to `B_redesign` on launch day. | You only have one deployed dashboard. GA4 data before launch = A, after = B. |
| **Concurrent A/B** | Something serves 50/50 traffic (server/edge split or a testing tool), and `ab.js` records which one was served. | You can actually serve two versions at once and want to remove seasonality. |

> GA4 does not split traffic. Google Optimize was shut down in September 2023 — GA4 can only
> *analyse* a test whose variant somebody else assigns. That is why the variant lives in
> `ab.js` as a label, and why the pre/post route is the honest default here.

**Period rule:** compare equal-length periods (4 weeks vs 4 weeks), and check that the
traffic mix (device, new vs returning) did not shift between them.

---

## 1. Register the GA4 fields (do this *before* launch)

**Why first:** GA4 custom dimensions are not retroactive. Registering them after the test
means the early weeks have no version label and cannot be analysed.

Go to **GA4 → Admin → Data display → Custom definitions → Create custom dimension**:

| Name | Scope | Event parameter / user property |
| --- | --- | --- |
| `Dashboard version` | **User** | `dashboard_version` |
| `Experiment name` | Event | `experiment_name` |
| `Experiment variant` | Event | `experiment_variant` |
| `Element kind` | Event | `element_kind` |
| `Error type` | Event | `error_type` |

Then create a **custom metric**: **Admin → Custom definitions → Create custom metric**,
name `Load ms`, scope Event, event parameter `load_ms`, unit **Milliseconds**.

Finally **Admin → Events**: mark `dashboard_deep_workflow` as a **key event**.

**Verify:** open the dashboard with `?v=b` in the URL, then GA4 → Admin → DebugView. You
should see `dashboard_version = B_redesign` on the user, `experiment_impression` with the
variant, `dashboard_interaction` with `element_kind`, and `dashboard_ready` with `load_ms`.
Remove the query parameter afterwards — data tagged through `?v=` is QA, not a sample.

---

## 2. What to compare (the metric set)

| Role | Metric in Looker Studio | Why |
| --- | --- | --- |
| **Primary outcome** | Key events → `dashboard_deep_workflow` (users) | The redesign is supposed to make the dashboard *easier to work with*. A user reaching a deep workflow means they used two or more kinds of interaction (chart + control/nav/filter), not just looked. |
| Guardrail | Engagement rate | A prettier page that people leave faster is not better. |
| Guardrail | Average engagement time per session | Same. |
| Guardrail | Sessions per user (calculated) | Depth of use per person. |
| Guardrail | User error rate = users on `dashboard_error` ÷ total users | Broken charts/scripts. |
| Guardrail | Average `Load ms` | A heavier dashboard is a real cost. |
| Context | New-user share, mobile share | To prove the two periods are comparable. |
| Diagnostics | Event count by event name | Shows which new interactions B actually creates. |

---

## 3. Connect the data

In Looker Studio: **Create → Report → Add data → Google Analytics** → pick the account →
the GA4 property → the **GA4** data source (not the UA one) → **Add** → **Add to report**.

Rules that save you an hour:

- Looker Studio caches GA4 for up to **12 hours**. Click the data-source **refresh** icon
  before believing a number that contradicts GA4 itself.
- Add both the **date range** and the **Dashboard version** dimension once, and reuse the
  same data source for every chart so filters behave.
- The GA4 connector can be slow. Keep the date range to the two test periods, not "last 12 months".

---

## 4. Calculated fields (Add field, top right of the setup panel)

```
Sessions per user          →   Sessions / Total users
Engagement rate %          →   Engaged sessions / Sessions
Deep workflow rate         →   Key events / Sessions
Version label              →   CASE
                                  WHEN Dashboard version = "A_control" THEN "A · design unchanged"
                                  WHEN Dashboard version = "B_redesign" THEN "B · redesigned"
                                  ELSE "untagged"
                                END
Pre or post launch         →   CASE
                                  WHEN Date >= PARSE_DATE("%Y-%m-%d", "2026-11-24") THEN "after launch"
                                  ELSE "before launch"
                                END
```
(Change the date in the last field to your real launch date. Keep the quotes as plain double
quotes — Looker Studio accepts them.)

---

## 5. Page 1 — "Dashboard A/B"

Layout: a title strip, a row of scorecards, then charts. Add each component from
**Insert** and set the field well as listed.

| # | Component | Dimension / Metric | Note |
| --- | --- | --- | --- |
| 1 | Scorecard | Metric `Sessions`, filter `Dashboard version = A_control` | Set **comparison date range** to a custom range equal in length to the B period. |
| 2 | Scorecard | Metric `Sessions`, filter `Dashboard version = B_redesign` | The other arm. |
| 3 | Scorecard | Metric `key events` (dashboard_deep_workflow), breakdown by `Dashboard version` | The primary outcome. |
| 4 | Scorecard | `Engagement rate %`, breakdown by `Dashboard version` | Guardrail. |
| 5 | Time series | Dimension `Date`, breakdown `Dashboard version`, metric `Sessions` | The launch day shows as a step; a dip means a broken deploy. |
| 6 | Column chart | Dimension `Dashboard version`, metric `Engagement rate %` | Side-by-side guardrail. |
| 7 | Column chart | Dimension `Dashboard version`, metric `Sessions per user` | Depth of use. |
| 8 | Bar chart | Dimension `Event name`, metric `Event count`, filter on the dashboard page path | Shows the new interactions B creates. |
| 9 | Table + heatmap | Dimensions `Dashboard version`; metrics `Sessions`, `Total users`, `Engaged sessions`, `Engagement rate %`, `Average engagement time per session`, `Key events`, `Deep workflow rate` | The evidence table. |
| 10 | Donut | Dimension `Device category`, metric `Sessions`, breakdown `Dashboard version` | Comparability check. |
| 11 | Text box | The verdict sentence | Paste the auto-generated line from the workbook's Results tab. |

**Filters to add at report level (Report → Add a filter):**
- `Page path` **contains** `dashboard`
- `Dashboard version` **is not** `(not set)` — untagged traffic is not part of the test.

**Style pass (this is what makes it look designed):** set the report theme to a single
accent colour, make every scorecard the same height, remove gridlines from column charts,
label axes with units (`%`, `s`, `ms`), and put the period in the subtitle of every chart so
no screenshot can be misread later.

---

## 6. Page 2 — "Method & honestly"

A one-page audit trail that reviewers (or an evaluator) will look for:

| Component | Content |
| --- | --- |
| Text | Experiment name, hypothesis, launch date, period lengths, owner. |
| Text | The primary metric definition (deep workflow = 2+ interaction kinds) and why. |
| Table | Users per arm vs the **minimum required sample** computed in the workbook's Results tab. |
| Table | Data quality: days with zero `dashboard_ready`, count of `dashboard_error`, share of `Dashboard version = (not set)`. |
| Table | Segment check: deep-workflow rate by device and by new/returning. |
| Text | Limitations: pre/post designs carry seasonality; GA4 sampling; Looker Studio cache; no causal claim beyond what the CI supports. |

---

## 7. Where the statistics live

Looker Studio can show rates but will not compute a two-proportion z-test, a confidence
interval or a required sample size. That is what the workbook is for:

1. Read the counts from Page 1 (or export the table to CSV: chart ⋮ → **Export → CSV**).
2. Paste them into **Inputs** in `dashboard_ab_workbook.xlsx` (import it to Google Sheets:
   **File → Import → Upload**).
3. Copy the verdict and the four auto-written sentences from **Results** into the Page 1
   text box and the Page 2 method table.

Decision rule used by the workbook, so you can defend it in a review:

> Ship the redesign only if the two-sided p-value is below 0.05, the 95% confidence interval
> of the gap excludes zero, both periods are equal in length with a comparable traffic mix,
> and no guardrail metric moved in the wrong direction. Otherwise the result is "no verdict
> yet" — extend both periods equally rather than calling it a win.

---

## 8. Publish

**Share → Manage access → Anyone with the link → Viewer** (or keep it restricted and invite
reviewers by email). Use **File → Embed report** if you need it inside a slide deck or a
Notion page. Looker Studio gives you a short link; the report stays live and refreshes with
your GA4 data.

---

## 9. Known limits (state them, don't hide them)

- GA4 does not run experiments; variant assignment comes from `ab.js` (pre/post) or your
  server (concurrent).
- The free GA4 property samples large date ranges; the deep-workflow key event is low-volume,
  so use the full periods rather than a single day.
- Looker Studio's GA4 connector does not expose cohort or predictive metrics.
- A "better looking" dashboard is not automatically a better product: the guardrails
  (errors, load time, engagement) are part of the definition of success, not decoration.
