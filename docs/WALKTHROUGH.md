# Zippto Insights — Technical & Business Walkthrough Guide

A concise preparation guide for presenting and defending the project, its analytical findings, architecture, and AI-assisted implementation decisions.

---

## 1. 60-Second Introduction

> "Zippto launched midnight-to-4 AM grocery delivery across four cities 8 weeks ago and waived the ₹25 night delivery fee for a random half of its 42,000 customers. Finance says nights burn cash; Growth says they build a habit. I built **Zippto Insights** — a reproducible DuckDB, SQL, statistical-analysis, and Streamlit decision platform — to settle the debate. The data shows **both are partly right, and the fee waiver is the core problem**: night orders earn **₹48.71** before store cost, lose **−₹21.52/order** after the ₹2,300/store-night fixed cost (**−₹6.32 lakh total**), and the free-delivery offer lifted night orders **+14.9%** while cutting variable night margin by **₹12.48/user** — with the weekly lift fading from **36.6% to 0.0%**. Restoring the fee shifts viable stores from **1/16 to 8/16** (4/16 even if the full lift vanishes). My recommendation is to **end free night delivery, keep Bengaluru, run a 4-week paid-fee test in Mumbai, and wind down Gurugram and Hyderabad**."

---

## 2. Three-Minute Live Demo Sequence

1. **Executive Overview (`30s`):** Highlight the 6 KPIs (`173,726` delivered, `₹9.51 cr` Net GMV, `₹558.37` AOV, `₹77.13` CM/order, `84.4%` repeat, `68.9%` on-time), the Weekly Day vs Night line chart, diverging city night margins, the experiment summary (`+14.9%`, `p < 0.001`), and the evidence-based recommendation card. Toggle a city filter (`Mumbai`) and `Reset filters`.
2. **Unit Economics (`35s`):** Show the Night waterfall reconciling Gross GMV → `−₹6.32 lakh`, the `00–03 IST` hourly heatmap, zero-order store-night ledger inclusion (`896` store-nights = `₹20.61 lakh`), and the break-even simulator (drag variable margin negative to show `"Not reachable"`).
3. **Experiment Analysis (`30s`):** SRM `p = 0.34`, `max |SMD| = 0.031`, fee exposure check (`control`: 100% paid `₹25`, `free_delivery`: 100% paid `₹0`), primary ITT lift vs negative margin/user, and novelty decay (`36.6% → 0.0%`, `p = 5.5e-14`).
4. **Bonus Features (`45s`):**
   - *Customer Retention:* Daytime spillover — descriptive (`−0.053`, `p = 0.089`) vs randomised offer (`+0.033`, `p = 0.275`, no clear spillover) + right-censoring-safe 14d/28d cohorts.
   - *Demand Forecast:* `holt_winters` (`7.95%` 14-day WAPE) vs `seasonal_naive` (`8.93%`) & `calendar_ridge` (`8.97%`), 28-day forecast (`~14,176` orders), and fee-restored scenarios.
   - *Ask Zippto:* Ask `"are we at loss in mumbsi?"` (typo auto-fixed, returns **Overall profitable + Night loss**) and `"tell me about orders from delhi"` (transparently explains Delhi isn't in the dataset).
5. **Trust & Decision (`40s`):** Data Quality (`340,249 → 316,981` waterfall + **`15,484`** delivered Night/Day UTC flips), Business Questions (Q1–Q12 searchable + exact copyable SQL), CFO Memo (city decision matrix + 1-page PDF download), and Methodology (`AI_USAGE_LOG.md`).

---

## 3. Likely Technical & Business Questions (Q&A Prep)

### Q1. Why DuckDB instead of PostgreSQL or pure Pandas?
DuckDB is an embedded OLAP engine requiring zero external server setup, supports full analytical SQL (`FILTER`, `ANTI JOIN`, `UNION ALL BY NAME`, window functions), executes fast aggregations over 317K+ rows in milliseconds, and enforces read-only isolation (`read_only=True`, `enable_external_access=False`, bounded RAM/threads) for the dashboard and AI assistant.

### Q2. Why Streamlit instead of React + FastAPI?
The competition requires a reproducible, publicly deployable BI dashboard backed by one metric layer. Streamlit keeps data access, Plotly visualizations, multipage navigation, caching, and free Streamlit Community Cloud deployment inside one Python repository — minimizing integration risk without sacrificing analytical clarity.

### Q3. How do you detect both exact and cross-system duplicates?
First, `orders.csv` is loaded purely as strings so exact byte-identical copies (`1,133` rows) are dropped faithfully. Next, timestamps are shifted UTC→IST and cities are mapped to 4 canonical names. Sorting stably by `source_system` puts `'app'` before `'legacy_pos'`, and deduplicating on all columns except `source_system` removes `2,569` cross-system copies — `3,702` total duplicates removed, `0` conflicting `order_id`s left.

### Q4. Why does UTC-to-IST conversion matter so much here?
All `102,224` `legacy_pos` rows arrived in UTC (`Z`). Without adding `+05:30` before classification, **`15,484` delivered orders flip between Night and Day**, and **`171` delivered orders flip across the `28 Sep 2026` launch cutoff** (`17,710` / `201` across all raw UTC rows) — corrupting night order share, repeat rate, unit economics, and experiment outcomes.

### Q5. How are refunds handled, and why aren't they deducted from official CM?
Refund rows (`status = REFUNDED`, negative `gmv`, ID ending `-R`) are moved to `fact_refunds`, linked to `parent_order_id` with positive `refund_amount`, and pre-aggregated before joining so they never multiply order counts. Per `cost_sheet.json`, official net revenue is `0.22 × (GMV − discount) + delivery_fee`, so official CM excludes refunds; a full-refund-deducted **sensitivity** (`−₹34.44/order` at night) is shown alongside as an upper-bound downside check.

### Q6. How are zero-order store-nights included in fixed costs?
`fact_store_night` cross-joins all `16` night-enabled stores (`12` non-night stores excluded) with all `56` post-launch dates (`896` store-nights × `₹2,300` = `₹20,60,800`). `v_ledger` `UNION ALL BY NAME`s any store-night with zero orders (`ANTI JOIN` on `store_id, order_date`), setting `hour` and `experiment_group` to `NULL`. This guarantees fixed cost is never silently dropped while avoiding double-counting in subgroup views (where the dashboard explicitly reports allocated vs unallocated fixed cost).

### Q7. Why intention-to-treat (ITT), and why keep zero-order users in the denominator?
Randomisation happens at assignment (`42,000` users, `21,098` free delivery / `20,902` control). Dropping non-buyers breaks randomisation and introduces selection bias (because the offer itself may affect who buys). Keeping every assigned user via `LEFT JOIN` from `dim_experiment` measures the true commercial impact per user offered the waiver.

### Q8. How did you verify randomisation and fee exposure?
- SRM chi-square test on `21,098` vs `20,902` gives `p = 0.34` (consistent with 50/50 split).
- All 9 baseline/pre-launch covariates (`tenure_days`, `pre_orders`, `pre_gmv`, `pre_aov`, `pre_active`, 4 city indicators) have `max |SMD| = 0.031` (well below `0.10`).
- Manipulation check confirms **100%** of control night orders (`13,589`) paid `₹25.00`, and **100%** of free-delivery night orders (`15,754`) paid `₹0.00`.

### Q9. Why use customer-level bootstrap for AOV and CM/order instead of a naive t-test?
Order-weighted ratios (`sum(gmv) / sum(orders)`) violate independence because one customer places multiple orders. Resampling **customers** (`2,000` reps, fixed `seed=42`) preserves within-customer correlation. Secondary outcomes also receive **Holm–Bonferroni** adjustment.

### Q10. How did you prove the novelty effect rather than just eyeballing a chart?
Instead of relying on visual week-to-week fluctuation, `src/experiment.py::novelty()` builds a `customer × week` panel (Weeks 1–8), estimates each customer's linear weekly order-count slope, and runs a Welch t-test comparing treatment vs control slopes (`p = 5.5e-14`), accounting for repeated observations of the same user. Weekly lift fell from `36.6%` (Week 1) to `0.0%` (Week 8).

### Q11. Does night delivery grow daytime orders?
Two separate checks:
- *Observational (association only):* Night adopters vs others had `−0.053` change in day orders (`p = 0.089`) — descriptive, subject to selection bias.
- *Randomised (causal for the offer):* Free night delivery shifted daytime orders by `+0.033`/user (`95% CI [−0.026, 0.091]`, `p = 0.275`) — **no clear daytime spillover**. Note also that `day_change`'s near-zero control mean makes its relative `% lift` unstable (`545.9%`), which is why we report absolute difference and CI rather than `% lift`.

### Q12. Why Holt-Winters instead of LSTM or Prophet?
With only `56` post-launch daily observations per city, complex deep-learning models overfit and cannot be properly validated. Across 3 rolling-origin folds (`28`, `35`, `42` training days; `14`-day test horizon), `holt_winters` achieved the lowest WAPE (`7.95%`, vs `8.93%` `seasonal_naive` and `8.97%` `calendar_ridge`). The selection rule picks the **simplest model within 5% of the best WAPE**.

### Q13. Why is the 14-day backtest NOT a validated 28-day accuracy guarantee?
With 56 days of history, reserving 28 days for testing leaves only 28 days for training (barely 4 weekly cycles) and prevents multiple rolling folds. We validate 14-day horizons, explicitly disclose the gap, and label the 80% intervals (`±1.2816 × RMSE_daily`, scaling by `√days`) as approximate under independent daily errors.

### Q14. Why avoid unrestricted LLM text-to-SQL in Ask Zippto?
Unrestricted LLM SQL can leak PII (`customer_id`), execute expensive scans, hallucinate joins (e.g., forgetting zero-order store-nights or multiplying orders across refunds), or break metric consistency. Instead, Gemini produces a **strictly validated Pydantic JSON `Request`** (`extra="forbid"`, allowlisted tools/metrics/dimensions/cities) executed only by parameterised DuckDB queries through `src/metrics.py`.

### Q15. How do you ensure Ask Zippto doesn't hallucinate numbers or hide losses?
1. All numbers come solely from DuckDB; Gemini only plans and optionally rewrites.
2. Number-grounding gate: `numbers(wording) ⊆ numbers(source)` discards any rewrite containing an unverified number.
3. Auto Day/Night split in `get_summary`: asking `"are we at loss in Mumbai?"` surfaces overall profit (`+₹42,24,145.68`), Day profit (`+₹43,08,567.26`), **and** Night loss (`−₹84,421.58`) together.

### Q16. Give one genuine AI mistake from this project and how it was fixed.
An initial AI-generated data-profiling script used an incomplete city normalization map (omitting `BLR` and `Hyd`), leaving **405 distinct conflicting `order_id`s** (`810` conflicting rows) unresolved after deduplication. Checking raw city spellings revealed `20,536` rows using `BLR` or `Hyd`; expanding `config.yaml::city_map` to cover all 13 raw variants resolved every cross-system duplicate cleanly (**`0` quarantined conflicts** in `outputs/data_quality.json`). Full technical verification evidence is maintained in `docs/FINAL_QA.md`.

### Q17. Does the experiment prove Zippto should close Gurugram and Hyderabad?
No — the experiment tested the **fee waiver**, not shutting down night operations. Closing Gurugram and Hyderabad is a **management recommendation** grounded in observed unit economics (0/4 stores in each city cover fixed cost even at paid-fee margin with unchanged demand) — and should be paired with tracking whether affected night users (`1,228` night-only customers across all 4 cities) shift to daytime ordering.

### Q18. What is the single biggest limitation of this analysis?
Only **8 weeks** of post-launch history: we cannot test long-term habit persistence beyond 8 weeks, holiday/annual seasonality, or customer demand elasticity when a previously *free* delivery fee is reinstated.

---

## 4. Key Points to Personally Review Before Submitting
- Verify `links.repo` and `links.dashboard` are populated in `config.yaml` and `scripts/report.py` is re-run.
- Confirm your GitHub repo is **public** and created after the brief unlocked.
- Open `http://localhost:8501` yourself across desktop and mobile widths to visually inspect all 11 pages (automated headless browser QA was blocked locally by Node `v20.18.0`).
- Read `docs/cfo_memo.pdf` (1 page) and `docs/report.pdf` (10 pages) once end-to-end to confirm comfort explaining every number.
- **Rotate** the Gemini API key that was shared in chat during development.
