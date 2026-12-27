# Zippto Insights — Night Owl Analytics

[![Tests](https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO/actions/workflows/tests.yml/badge.svg)](https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO/actions/workflows/tests.yml)
[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-zipptodelivery.streamlit.app-0B6B4D)](https://zipptodelivery.streamlit.app/)

**Can a 10-minute grocery app make midnight-to-4 AM delivery profitable, or does waiving the delivery fee just burn cash faster?**

Eight weeks after launching midnight-to-4 AM delivery across 4 cities (and waiving the ₹25 night fee for a random half of its 42,000 customers), Finance said nights burn cash while Growth argued they build a habit. I cleaned the raw order logs, modelled full store-night economics, evaluated the randomised experiment, analysed customer retention and daytime spillover, built a 4-week demand forecast, and shipped an 11-page interactive decision app with a grounded AI assistant to settle the question with evidence.

## Decision & Headline Findings
<!-- findings -->
**Restructure: end free night delivery; keep night operations in Bengaluru; run a time-limited paid-fee test in Mumbai; close night operations in Gurugram and Hyderabad.**

- **Nights lose money after store cost.** INR -21.52 per night order against INR 97.17 by day, a total of INR -631,513 since launch. 1 of 16 night stores cover their cost.
- **Free delivery buys orders at a loss.** Night orders per user rose 14.9%, but night margin per user before store cost fell by INR 12.48. The weekly lift faded from 36.6% to 0.0%.
- **The fee changes which stores can work.** At paid-fee margin, 8 of 16 stores cover cost if demand holds, and 4 if demand falls 13% (the whole experimental lift).
<!-- /findings -->

## The Dataset I Worked With

Sixteen weeks of operational quick-commerce data (**03 Aug – 22 Nov 2026**: 8 pre-launch weeks + 8 post-launch weeks starting **28 Sep 2026, 00:00 IST**), intentionally messy like production logs:

| File | Scope | Key Real-World Issues Found |
|---|---|---|
| `orders.csv` | **340,249** raw rows | `1,133` exact duplicates · `2,569` cross-system duplicates (`app` IST + `legacy_pos` UTC) · `13` city spelling variants (`BLR`, `Bangalore`, `Bombay`, `Gurgaon`, `Hyd`, trailing spaces) · `102,224` UTC timestamps (`Z`) · `917` raw test flags · `8,793` raw cancelled rows · `10,128` negative `-R` refund rows |
| `customers.csv` | **42,000** customers | Signup dates used to validate orders and isolate full-history spillover cohorts |
| `stores.csv` | **28** stores | `16` night-enabled stores (`4` per city) + `12` day-only stores (`0` night orders) |
| `riders.csv` | Rider dimension | Linked to all delivered orders with `0` orphan references |
| `experiment_assignment.csv` | **42,000** assigned users | `21,098` `free_delivery` vs `20,902` `control` (`0` duplicate assignments) |
| `cost_sheet.json` & `cost_rider_by_hour.csv` | Unit-economics rates | `22%` gross margin on `(GMV − discount)` · `₹7`/order packaging · `₹2,300`/night-enabled store-night · rider cost `₹58` (`00–03 IST`), `₹42` (`04–05`, `22–23`), `₹34` (`06–21`) |

## What I Built With the Data

1. **Audited Cleaning & Reconciliation Pipeline (`src/clean.py`)**
   Loaded `orders.csv` strictly as text, converted UTC `legacy_pos` timestamps (`+05:30` IST), canonicalised all 13 city variants, removed exact and cross-system duplicates (preferring `app`), quarantined any conflicting/invalid/orphan rows (`0` left), excluded test & cancelled orders, and moved `10,005` refund rows into `fact_refunds` linked to `parent_order_id`. Final reconciled output: **`340,249 → 316,981` delivered orders** with `10/10` integrity checks passing (`0` failing rows).
2. **Embedded DuckDB Ledger Warehouse & Single Metric Layer (`sql/model.sql`, `src/metrics.py`)**
   Modelled `fact_store_night` (`16 × 56 = 896` store-nights = **`₹20,60,800`** fixed cost) and `v_ledger` so zero-order store-nights are never silently dropped, refunds are pre-aggregated before joining (preventing order multiplication), and every KPI across SQL, dashboard, PDFs, and AI comes from one parameterised, dimension-allowlisted metric layer.
3. **12 Verified Business Questions (`sql/questions/q01–q12.sql`)**
   Answered every challenge question with executable SQL and cross-checked every result independently from raw CSVs using pure pandas (exact match).
4. **Intention-to-Treat Experiment Readout (`src/experiment.py`)**
   Evaluated all `42,000` assigned users (including zero-order customers) using SRM chi-square (`p = 0.34`), baseline SMD balance (`max |SMD| = 0.031`), actual fee-exposure checks, Welch t-tests, two-proportion z-tests, a `2,000`-rep customer-level bootstrap for order-weighted ratios, Holm–Bonferroni multiple-testing correction, and a per-customer weekly slope test for novelty decay.
5. **Customer Retention, Cohorts & Daytime Spillover (`src/customers.py`)**
   Segmented all customers (`both`, `day_only`, `night_only`, `inactive`), built right-censoring-safe 14-day and 28-day cohorts, and separated observational daytime associations from the randomised offer effect.
6. **4-Week Night Demand Forecast & Scenarios (`src/forecast.py`)**
   Ran 3 rolling-origin folds (`28`, `35`, `42` training days; `14`-day test horizon, zero future leakage) comparing `seasonal_naive`, `calendar_ridge`, and `holt_winters`, selected the simplest model within 5% of the lowest WAPE, produced 28-day forecasts with approximate 80% intervals, and modelled 5 contribution scenarios.
7. **Interactive 11-Page Decision App (`app.py`, `views/`) & Grounded AI Assistant (`src/ai.py`)**
   Built **Zippto Insights** (Executive Overview, Unit Economics, Experiment Analysis, Customer Retention, Operational Performance, Demand Forecast, Data Quality, Business Questions, Ask Zippto, CFO Memo, Methodology) plus a read-only, Pydantic-validated AI assistant that auto-splits Day vs Night on profitability questions, fixes minor city typos (`mumbsi → Mumbai`), rejects unlisted cities honestly (`Delhi`), supports 3-turn follow-ups, discards any ungrounded number rewrite, and falls back deterministically without an API key.
8. **Automated Executive Reporting (`scripts/report.py`)**
   Generated a **1-page CFO memo** (`docs/cfo_memo.pdf`) and a **9-page full report** (`docs/report.pdf`) directly from DuckDB, including the City Operating Decision Matrix, exact SQL queries, charts, and AI judgment log.

## Most Impactful Insights Found

- **Timezones silently break midnight analytics:** Without shifting `legacy_pos` UTC rows by `+05:30`, **`15,484` delivered orders flip between Night and Day** and **`171` cross the `28 Sep 2026` launch cutoff** (`17,710` / `201` across all raw UTC rows).
- **The night shift earns positive variable margin — fixed store cost flips it red:** Night orders generate **`₹48.71`** variable margin before store cost, but the `₹2,300`/store-night fixed cost turns full CM to **`−₹21.52/order`** (`−₹6,31,513` total since launch) vs **`+₹97.17/order`** daytime. Deducting full refunds as a sensitivity pushes night CM to **`−₹34.44/order`**.
- **Night delivery is actually faster — just smaller baskets and higher refunds:** Night on-time rate is **`80.3%`** vs **`66.6%`** daytime, while AOV is **`₹100` lower** (`₹475.08` vs `₹575.30`) and refund rate is higher (**`2.72%`** vs **`1.81%`** of GMV; `4.62%` vs `2.99%` of orders).
- **Free delivery lifted orders without creating profitable growth or new buyers:** Night orders/user rose **`+14.85%`** (`0.7467` vs `0.6501`, `p < 0.001`), yet conversion (`p = 0.377`) and AOV (`p = 0.678`) did not move, night variable margin/user fell **`−₹12.48`** (`p < 0.001`, ~`₹2.63 lakh` incremental drag across treated users), and the weekly lift faded from **`36.6%` (Week 1) to `0.0%` (Week 8)** (`p = 5.5e-14`).
- **No clear daytime spillover:** Observers see `−0.053` day orders (`p = 0.089`, selection bias); the randomised offer produced **`+0.033` day orders/user** (`95% CI [−0.026, 0.091]`, `p = 0.275`).
- **Fee policy decides which cities survive:**

| City | Night orders (8 wks) | Night CM / order | Repeat % | On-time % | Stores covering (Now / Paid / −13%) | Action |
|---|---:|---:|---:|---:|---|---|
| Bengaluru | 10,070 | −₹1.77 | 86.0% | 80.3% | 1/4 · 4/4 · 4/4 | **Keep** |
| Mumbai | 8,973 | −₹9.41 | 86.0% | 80.7% | 0/4 · 4/4 · 0/4 | **Test (4 wks paid)** |
| Gurugram | 5,239 | −₹50.65 | 85.8% | 79.9% | 0/4 · 0/4 · 0/4 | **Close** |
| Hyderabad | 5,061 | −₹52.14 | 84.7% | 80.1% | 0/4 · 0/4 · 0/4 | **Close** |

- **Flat 4-week demand outlook:** `holt_winters` (14-day rolling backtest WAPE **`7.95%`**, beating `seasonal_naive` `8.93%` and `calendar_ridge` `8.97%`) projects **`~14,176` night orders** over the next 28 days — losing **`−₹3.32 lakh`** at current fees vs **`−₹1.47 lakh`** at paid fees if demand holds (`Bengaluru` and `Mumbai` turning positive) or **`−₹2.62 lakh`** if demand drops 13%.

## Tools & Why Each Was Used

| Tool / Library | What I Used It For |
|---|---|
| **Python 3.12** (CI: `3.11`), **pandas**, **NumPy**, **PyArrow** | Lossless string ingestion, UTC→IST normalisation, deduplication, refund splitting, independent verification |
| **DuckDB** (`sql/model.sql`, `q01–q12.sql`) | Fast embedded OLAP warehouse, `v_ledger` zero-order store-nights, read-only isolation (`enable_external_access=False`) |
| **SciPy**, **statsmodels** | SRM chi-square, Welch t-tests, two-proportion z-test, Holm–Bonferroni correction, `Holt-Winters` smoothing |
| **scikit-learn** | `Ridge` calendar-trend baseline for rolling-origin forecast comparison |
| **Streamlit**, **Plotly** | 11-page interactive BI workspace with cached queries, global filters, heatmaps, waterfalls, forest plots, and drill-downs |
| **Gemini API (`google-genai`)**, **Pydantic** | Structured JSON intent planning (`temp=0.0`), strict allowlist validation, number-grounding gate, deterministic fallback |
| **ReportLab** | Programmatic generation of the 1-page CFO memo and 9-page analytical report directly from DuckDB |
| **pytest**, **GitHub Actions** | **112 automated tests** (`test_ai`: 66 · `test_data`: 22 · `test_dashboard`: 16 · `test_analysis`: 8) covering data, stats, UI & AI guardrails |

## Deliverables & Documentation

- [Full Analytical Report (PDF, 9 pages)](docs/report.pdf) · [CFO Decision Memo (PDF, 1 page)](docs/cfo_memo.pdf)
- [12 Business Questions & SQL](docs/ANSWERS.md) · [Answer Table CSV](docs/answer_table.csv)
- [Architecture & Feature Guide](docs/ARCHITECTURE.md) · [AI Usage & Validation](docs/AI_USAGE_LOG.md) · [Project Notes](docs/NOTES.md)

## Run Locally

```powershell
git clone https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO.git
cd ZIPPTO
python -m venv .venv
.\.venv\Scripts\Activate.ps1    # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python scripts/build.py         # fetches raw v1.1 zip if data/raw/ is empty and builds DuckDB
python scripts/report.py        # builds docs/cfo_memo.pdf & docs/report.pdf
python -m pytest -q             # runs all 112 tests
streamlit run app.py            # opens Zippto Insights at http://localhost:8501
```

Optional Gemini mode for **Ask Zippto**: copy `.env.example` to `.env` and add `GEMINI_API_KEY` (default model: `gemini-3.5-flash-lite`). Without a key, the assistant works in deterministic fallback mode. Run `python scripts/evaluate_ai.py` to score the planner (`29 / 30` strict tool matches, `0` API errors on the latest live run).

## Limitations

- Only 8 weeks of post-launch data exist — too short for a 28-day backtest, holiday effects, or annual seasonality.
- The randomised experiment tested the free-delivery fee waiver, not closing night operations altogether.
- Official contribution margin excludes refunds per `cost_sheet.json` (a refund-adjusted sensitivity is reported separately).
- Raw competition data is not redistributed in this repository.
