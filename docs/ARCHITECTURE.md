# Zippto Insights (Night Owl Analytics) — Complete Feature & Technical Architecture Guide

A complete reference explaining **every feature**, **how it is built**, **how it works under the hood**, and the **full technical implementation** of the Zippto Night Owl Analytics project.

---

## 1. Project Overview & Business Question

**Central question:** *"Is midnight-to-4 AM grocery delivery financially sustainable, and does waiving the delivery fee build a valuable long-term customer habit?"*

- **Dataset:** Zippto Night Owl v1.1 (static, 16 weeks: **03 Aug 2026 – 22 Nov 2026**).
- **Pre-launch window:** Weeks 1–8 (`2026-08-03` to `2026-09-27 23:59:59 IST`).
- **Post-launch window ("since launch"):** Weeks 9–16 (`2026-09-28 00:00:00 IST` onward).
- **Night window:** `00:00` inclusive to `04:00` exclusive **IST** (`hour ∈ {0, 1, 2, 3}`). Everything else is **day**.
- **Cities:** `Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad` (16 night-enabled stores, 4 per city).
- **Headline finding (generated from data):** *Restructure: end free night delivery; keep night operations in Bengaluru; run a time-limited paid-fee test in Mumbai; close night operations in Gurugram and Hyderabad.*

---

## 2. End-to-End Architecture

```mermaid
flowchart LR
    RAW["Raw CSV & JSON (data/raw/)"] --> CLEAN["src/clean.py (Normalise, Dedup, Quarantine, Audit)"]
    CLEAN --> WH["src/warehouse.py + sql/model.sql (DuckDB: data/zippto.duckdb)"]
    WH --> METRICS["src/metrics.py (Single Metric Layer)"]
    WH --> SQLQ["sql/questions/q01–q12.sql + src/answers.py"]
    WH --> EXP["src/experiment.py (ITT, SRM, Bootstrap, Novelty)"]
    WH --> CUST["src/customers.py (Segments, Spillover, Cohorts)"]
    WH --> FC["src/forecast.py (Rolling Backtest + Holt-Winters)"]

    METRICS --> APP["app.py + views/ (11-page Streamlit Dashboard)"]
    SQLQ --> APP
    EXP --> APP
    CUST --> APP
    FC --> APP
    METRICS --> AI["src/ai.py (Ask Zippto: Guardrails + Gemini + Fallback)"]
    EXP --> AI
    FC --> AI
    SQLQ --> AI
    AI --> APP

    METRICS --> REPORT["scripts/report.py (ReportLab PDFs + README)"]
    SQLQ --> REPORT
    EXP --> REPORT
    CUST --> REPORT
    FC --> REPORT
    REPORT --> PDFS["docs/cfo_memo.pdf (1 p.) & docs/report.pdf (9 p.)"]
```

### Core Architectural Principles
1. **Single Metric Layer (`src/metrics.py`):** Every KPI in the SQL checks, dashboard pages, PDF reports, CFO memo, and AI assistant comes from `build_sql()` / `kpis()` reading `v_ledger` — eliminating metric drift.
2. **Read-Only Isolation (`warehouse.connect_readonly`):** Interactive UI and AI queries open DuckDB with `read_only=True`, `enable_external_access=False`, `memory_limit="1GB"`, `threads=2`.
3. **Config-Driven Rules (`config.yaml`):** Launch timestamp, IST timezone, night hours, hour bands, city spelling map, random seed, dataset download URL, and report links live in one YAML file.
4. **Immutable Raw Layer:** Raw CSV/JSON files are never modified; `orders.csv` is loaded strictly as text (`dtype=str, keep_default_na=False`) so exact duplicate detection is lossless.

---

## 3. Repository Structure

```text
zippto-night-owl-analytics/
├── app.py                        # Streamlit shell, page config, 4-section st.navigation
├── config.yaml                   # Paths, timezone, launch date, city map, hour bands, links
├── requirements.txt              # Pinned Python dependencies (73 resolved packages)
├── .env.example                  # GEMINI_API_KEY and GEMINI_MODEL template
├── .gitignore                    # Excludes .venv, .env, data/raw, data/*.duckdb, outputs/
├── .streamlit/config.toml        # Light-mode emerald ledger theme
├── .github/workflows/tests.yml   # GitHub Actions CI running pytest on Python 3.11
├── assets/
│   ├── theme.css                 # Scoped Zippto Insights CSS design system
│   ├── zippto_icon.svg           # Minimal emerald ledger-grid icon
│   └── zippto_logo.svg           # Zippto Insights wordmark SVG
├── data/
│   ├── raw/                      # Original competition files (gitignored)
│   └── zippto.duckdb             # Generated DuckDB warehouse (gitignored)
├── sql/
│   ├── model.sql                 # fact_store_night, v_order_economics, v_ledger
│   └── questions/q01.sql–q12.sql # Exact SQL for all 12 challenge questions
├── src/
│   ├── clean.py                  # Raw loading, IST/city fix, dedup, refund split, audit
│   ├── warehouse.py              # DuckDB loader, hour bands, read-only connection helper
│   ├── metrics.py                # Single metric layer (allowlisted dimensions + break-even)
│   ├── answers.py                # Executes q01–q12, exports ANSWERS.md & answer_table.csv
│   ├── experiment.py             # ITT analysis, SRM, SMD balance, bootstrap, Holm, novelty
│   ├── customers.py              # Segments, observational vs causal spillover, cohorts
│   ├── forecast.py               # 3-model rolling backtest, Holt-Winters 28d forecast, scenarios
│   ├── ai.py                     # Tool schemas, guardrails, typos, Gemini, fallback, grounding
│   ├── design.py                 # Semantic palette, Plotly theme, headers, cards, pills
│   └── ui.py                     # Cached DB access, global filters, reset, brand/meta sidebar
├── views/
│   ├── overview.py               # Executive Overview (6 KPIs, trends, city CM, drill-down)
│   ├── economics.py              # Unit Economics (waterfall, heatmaps, fixed cost, simulator)
│   ├── experiment.py             # Experiment Analysis (SRM, balance, forest plot, novelty)
│   ├── behaviour.py              # Customer Retention (repeat, segments, cohorts, spillover)
│   ├── operations.py             # Operational Performance (SLA, refunds, riders, stores)
│   ├── forecast.py               # Demand Forecast (28d chart, backtest folds, scenarios)
│   ├── data_quality.py           # Data Quality (waterfall, issue register, UTC/refund docs)
│   ├── business_questions.py     # Business Questions (searchable Q1–Q12 + copyable SQL)
│   ├── ask.py                    # Ask Zippto AI chat workspace
│   ├── cfo_memo.py               # CFO Decision Brief + real PDF downloads
│   └── methodology.py            # Methodology, definitions, limitations, live AI log
├── scripts/
│   ├── build.py                  # Fetch raw (if absent) → clean → DuckDB → CSV/JSON → Q1–Q12
│   ├── report.py                 # Generates docs/cfo_memo.pdf, docs/report.pdf & README block
│   └── evaluate_ai.py            # Live 30-question Gemini planner benchmark with retry
├── tests/
│   ├── test_data.py              # 22 tests: cleaning, UTC/launch boundaries, warehouse, parity
│   ├── test_analysis.py          # 8 tests: experiment, segments, cohorts, forecast
│   ├── test_dashboard.py         # 16 tests: all 11 views, filters, reset, simulator, chat
│   └── test_ai.py                # 66 tests: routing, SQL parity, safety, adversarial, typos
├── outputs/                      # Generated JSON/CSV audit, experiment, forecast, eval files
└── docs/
    ├── ARCHITECTURE.md           # This document
    ├── FINAL_QA.md               # Baseline audit, fixes, reconciliation, QA summary
    ├── SUBMISSION_CHECKLIST.md   # M1–M7 & bonus traceability matrix + manual actions
    ├── WALKTHROUGH.md            # Technical/business presentation & Q&A prep
    ├── NOTES.md                  # Working spec, verified counts, stage handoff
    ├── AI_USAGE_LOG.md           # Complete log of AI assistance, mistakes, fixes & evidence
    ├── ANSWERS.md                # Generated Q1–Q12 answers + SQL
    ├── answer_table.csv          # Generated Q1–Q12 CSV export
    ├── cfo_memo.pdf              # Generated 1-page executive CFO memo
    └── report.pdf                # Generated 9-page full analytical report
```

---

## 4. Tech Stack

| Layer | Technology & Version | Role |
|---|---|---|
| Language & env | Python `3.12.13` locally (CI: `3.11`), `uv` | Runtime & virtual environment |
| Data & SQL | `pandas==2.2.3`, `numpy==2.1.3`, `pyarrow==18.1.0`, `duckdb==1.1.3` | Cleaning, embedded OLAP warehouse, analytical SQL |
| Statistics & ML | `scipy==1.14.1`, `statsmodels==0.14.4`, `scikit-learn==1.5.2` | Welch t-tests, SRM chi-square, z-test, Holm correction, Holt-Winters, Ridge |
| Dashboard | `streamlit==1.41.1`, `plotly==5.24.1` | 11-page interactive BI app + interactive charts |
| Gen AI | `google-genai==1.20.0`, `pydantic>=2.10,<3`, `python-dotenv==1.0.1` | Structured JSON planning, wording rewrite, strict schema validation |
| Reporting | `reportlab==4.2.5` | Programmatic PDF generation (`cfo_memo.pdf`, `report.pdf`) |
| Config & Testing | `PyYAML==6.0.2`, `pytest==8.3.4` | Config management & 112-test automated suite |

---

## 5. Data Pipeline & Cleaning (`src/clean.py`, `scripts/build.py`)

### 5.1 Auto-Fetch (`scripts/build.py::fetch_raw`)
- Checks whether all 7 required raw files exist in `data/raw/`.
- If absent (e.g., on Streamlit Community Cloud), downloads the organiser's zip from `config.yaml::data_url` in memory, locates files even inside nested zip directories, and writes them to `data/raw/`. Nothing is redistributed in Git.

### 5.2 Exact Cleaning Sequence (`src/clean.py::clean_orders`)
1. **Load raw as strings (`load_raw`):** Preserves exact formatting of `orders.csv` (`340,249` rows).
2. **Exact deduplication:** Drops byte-identical rows keeping first copy (`1,133` removed).
3. **Normalisation (`normalise`):**
   - Timestamps ending in `Z` (`102,224` raw `legacy_pos` rows) are converted from UTC to naive IST by adding `+05:30`. `app` timestamps are already IST.
   - Cities are stripped, lowercased, and mapped via `config.yaml::city_map` (13 raw variants such as `Bangalore`, `BLR`, `Bombay`, `Gurgaon`, `Hyd` → 4 canonical names). Unmapped cities raise `ValueError`.
   - Amounts and minutes cast to numeric; `is_test` cast to bool; `status` uppercased.
4. **Cross-system deduplication:** Sorts stably by `source_system` so `'app'` sorts before `'legacy_pos'`, then deduplicates across every column *except* `source_system` (`2,569` removed — total duplicates removed = `3,702`).
5. **Conflicting `order_id` quarantine:** Any remaining duplicate `order_id` with differing fields is quarantined (`0` rows after full city map).
6. **Filter test & cancelled rows:** Drops `is_test == True` (`900` rows at step; `917` raw) and `status == 'CANCELLED'` (`8,661` rows at step; `8,793` raw).
7. **Split `DELIVERED` vs `REFUNDED`:**
   - Validates delivered orders (`gmv > 0`, `0 <= discount <= gmv`, `delivery_fee >= 0`); invalid rows quarantined (`0`).
   - Strips trailing `-R` on refund `order_id` to derive `parent_order_id`, validates refund links to a delivered order and has negative `gmv` (`orphan` / non-negative quarantined = `0`), and flips sign into positive `refund_amount`.
   - Moves `10,005` refund rows into `fact_refunds` so refunds never inflate order counts.
8. **Derive IST business dimensions (`add_time_fields`):** `order_date`, `hour`, `is_night` (`0 <= hour < 4`), `week_start` (Monday), `post_launch` (`created_at >= 2026-09-28 00:00:00 IST`).

### 5.3 Verified Reconciliation (`outputs/data_quality.json`)
```text
raw_rows                    340,249
- exact_duplicate             1,133
- cross_system_duplicate      2,569
- test_order                    900
- cancelled                   8,661
- quarantined                     0
- refund_rows_moved          10,005
= delivered_orders          316,981   (balanced: True)
```
- **Timestamps:** Converting UTC `legacy_pos` rows (`+05:30`) flips **`15,484` delivered orders between Night and Day** and shifts **`171` delivered orders across the `28 Sep 2026` launch cutoff** (`17,710` / `201` across all `102,224` raw UTC rows).
- **All 10 post-cleaning integrity checks** (`unknown_customer`, `unknown_store`, `unknown_rider`, `order_city_differs_from_store`, `missing_delivered_minutes`, `night_order_before_launch`, `night_order_at_non_night_store`, `order_before_signup`, `refund_exceeds_order_gmv`, `refund_before_order`) report **0 failing rows**.

---

## 6. DuckDB Warehouse & Data Model (`src/warehouse.py`, `sql/model.sql`)

### Base Tables Loaded
| Table | Grain | Purpose |
|---|---|---|
| `raw_orders` | Raw CSV row | Audit & Q10/Q11 reproducibility |
| `fact_orders` | 1 delivered order | Core orders table + `hour_band` (`night`, `morning`, `afternoon`, `evening`) |
| `fact_refunds` | 1 refund event | Linked via `parent_order_id` with positive `refund_amount` |
| `quarantine` | 1 rejected row | Conflict / invalid / orphan audit trail (0 rows) |
| `dim_customers` | 1 customer | `city`, `signup_date` |
| `dim_stores` | 1 store | `city`, `night_enabled` |
| `dim_riders` | 1 rider | `city` |
| `dim_experiment` | 1 assigned customer | `experiment_group` (`free_delivery` / `control`), `assigned_at` |
| `dim_hourly_cost` | 1 hour (0–23 IST) | `rider_cost_per_order` (`₹58` 00–03, `₹42` 04–05 & 22–23, `₹34` 06–21) |
| `cost_params` | 1 row | `margin=0.22`, `packaging=7.0`, `night_cost=2300.0`, `launch` |
| `fact_store_night` | 1 night-enabled store × post-launch date | 16 stores × 56 nights = `896` rows, `₹2,300` each (`₹20,60,800` total) |

### Analytical Views (`sql/model.sql`)
- **`v_order_economics`:** One row per delivered order, pre-aggregating refunds by `parent_order_id` *before* joining (prevents order multiplication if multiple refunds hit one order), computing:
  - `net_revenue = 0.22 * (gmv - discount) + delivery_fee`
  - `rider_cost` from `dim_hourly_cost` on IST `hour`
  - `packaging_cost = 7.0`
  - `fixed_cost = store_night_cost / night_orders_at_store_that_night` (for night orders only)
  - `on_time = (delivered_minutes <= promised_minutes)::INT`
- **`v_ledger`:** `v_order_economics UNION ALL BY NAME` any zero-order rows from `fact_store_night` (`ANTI JOIN` on `store_id, order_date`) with `orders = 0`, all variable amounts `0`, `fixed_cost = 2300.0`, and `NULL` `hour` / `experiment_group`.
  - **Why this matters:** Fixed night-store cost is *never* lost when a store-night has zero orders, and subgroup filters (`hour`, `experiment_group`) naturally drop zero-order rows instead of double-counting or falsely attributing unallocated cost.

---

## 7. Single Metric Layer (`src/metrics.py`)

- **Allowlist security:** `DIMENSIONS = {"city", "store_id", "order_date", "week_start", "hour", "hour_band", "is_night", "post_launch", "experiment_group"}`. Any unknown dimension raises `ValueError` (blocks injection like `customer_id`).
- **Parameterised SQL:** Filter values use `?` placeholders; empty lists compile to `FALSE` (never return accidental unfiltered totals).
- **Exact KPI formulas:**
  - `net_gmv = sum(gmv) - sum(refunds)`
  - `aov = gross_gmv / nullif(orders, 0)`
  - `refund_rate_pct = 100.0 * refunds / nullif(gross_gmv, 0)` *(GMV share, not order share)*
  - `variable_cm = sum(net_revenue - rider_cost - packaging_cost)`
  - `full_cm = variable_cm - sum(fixed_cost)`
  - `cm_per_order = full_cm / nullif(orders, 0)`
  - `refund_adjusted_cm_per_order = (full_cm - refunds) / nullif(orders, 0)` *(upper-bound sensitivity)*
  - `on_time_pct = 100.0 * avg(on_time)`
  - `repeat_rate_pct = 100.0 * avg((customer_order_count >= 2)::INT)` among customers with `orders = 1` rows in scope.
- **`break_even_orders(fixed_cost, variable_cm_per_order)`:** Returns `math.ceil(fixed_cost / variable_cm_per_order)`, or `None` if variable margin `<= 0` or `NaN` ("Not reachable").

---

## 8. The 12 Verified Business Questions (`sql/questions/q01–q12.sql`, `src/answers.py`)

`src/answers.py` runs all 12 `.sql` files directly against DuckDB and generates `docs/ANSWERS.md` and `docs/answer_table.csv`. Every answer is independently cross-checked against raw-CSV pandas recomputation in `tests/test_data.py::test_sql_answers_match_independent_pandas`.

| # | Question | Verified Answer |
|---|---|---|
| Q1 | Delivered orders after cleaning (all 16 weeks) | `316,981` orders |
| Q2 | Net GMV by city since launch, ranked | #1 Bengaluru `₹3,21,23,771.74` · #2 Mumbai `₹2,91,64,027.49` · #3 Gurugram `₹1,70,17,372.66` · #4 Hyderabad `₹1,68,15,852.52` (Total `₹9,51,21,024.41`) |
| Q3 | Share of orders since launch that are night (%) | `16.89%` |
| Q4 | AOV (GMV) of night and day orders since launch | Night `₹475.08` · Day `₹575.30` |
| Q5 | On-time % for night and day since launch | Night `80.31%` · Day `66.58%` |
| Q6 | Contribution margin per order, night & day | Night `₹-21.52` · Day `₹97.17` |
| Q7 | City with most negative CM per night order | Hyderabad (`₹-52.14`/order) |
| Q8 | Night repeat rate (≥2 night orders) | `85.72%` |
| Q9 | Refund rate (refunded GMV / GMV) | Night `2.72%` · Day `1.81%` |
| Q10 | Duplicate order rows removed | `3,702` (`1,133` exact + `2,569` cross-system) |
| Q11 | Raw rows with UTC timestamps | `102,224` |
| Q12 | Experiment night orders/assigned user & lift | Free delivery `0.7467` (`21,098` users) vs Control `0.6501` (`20,902` users), **`+14.85%` lift** |

---

## 9. Statistical Experiment Analysis (`src/experiment.py`)

- **Design:** Intention-to-treat (ITT) across **all `42,000` assigned users**, preserving zero-order customers via `LEFT JOIN` from `dim_experiment`. Margins are **variable only** (before fixed night store cost, which is unchanged by the fee waiver).
- **Randomisation checks:**
  - Sample ratio mismatch (SRM) chi-square test: `p = 0.34` (balanced 50/50).
  - Standardised mean difference (`smd`) across `tenure_days`, `pre_orders`, `pre_gmv`, `pre_aov`, `pre_active`, and 4 city dummies: `max |SMD| = 0.031` (well below `0.10`).
  - Zero duplicate customer assignments.
- **Exposure / manipulation check:** Verifies actual `delivery_fee` charged post-launch by group and day/night.
- **Inference methods:**
  - Per-user means (`night_orders_per_user`, `night_cm_per_user`, `total_cm_per_user`): Welch's t-test (`equal_var=False`), delta-method 95% CI on relative lift.
  - Conversion (`night_conversion`): Two-proportion z-test + Wald 95% CI (`statsmodels`).
  - Order-weighted ratios (`night_aov`, `night_cm_per_order`): Seeded (`seed=42`) **2,000-rep customer-level bootstrap** respecting within-customer clustering.
  - Multiple testing: **Holm–Bonferroni** adjustment across all 5 secondary outcomes.
- **Novelty effect test:** Builds a `customer × week` panel (Weeks 1–8), computes each customer's linear weekly slope, and runs Welch's t-test across treatment vs control slopes (accounts for repeated measures!). Lift decayed from **`36.6%` (Week 1)** to **`0.0%` (Week 8)** (`p = 5.5e-14`).
- **Key results:** Night orders/user `+14.9%` (`+0.0966`, 95% CI `[0.07, 0.13]`, `p < 0.001`), conversion not significant (`p = 0.377`), AOV not significant (`p = 0.678`), night var. CM/user **`−₹12.48`** (`p < 0.001`), total var. CM/user `−₹7.47` (`p = 0.020`, Holm `p = 0.061`).

---

## 10. Customer Behaviour, Retention & Spillover (`src/customers.py`)

- **Behaviour table (`behaviour_table`):** One row per customer in `dim_customers` with pre/post day orders, post night orders, pre/post day GMV, `day_change`, `day_gmv_change`, `night_repeat`, and mutually exclusive `segment`:
  - `both`: `7,740` · `day_only`: `28,612` · `night_only`: `1,228` · `inactive`: `4,420`.
- **Daytime spillover (explicitly separating correlation vs causation):**
  - *Descriptive (`night_vs_other`):* Compares pre-to-post daytime change for night adopters vs non-adopters (restricts to `full_history` customers who joined on/before `2026-08-03`). Result: `−0.053` day orders (`p = 0.089`) — selection bias noted.
  - *Causal (`randomised_spillover`):* ITT effect of the free night-delivery offer on daytime purchasing across all 42,000 assigned users. Result: `+0.033` day orders (95% CI `[−0.026, 0.091]`, `p = 0.275`) — **no clear daytime spillover**.
- **Cohort retention (`cohorts`):** Calculates 14-day and 28-day repeat night ordering strictly for customers whose complete follow-up window fits inside the dataset (no right-censoring bias): 14-day `53–57%`, 28-day `77–80%`.

---

## 11. Demand Forecasting & Scenarios (`src/forecast.py`)

- **Series:** Daily night orders × city since launch (`56` days, zeros filled cleanly).
- **Rolling-origin backtest:** 3 origins (`28`, `35`, `42` training days), each testing `14` days ahead (history too short for a 28-day validation window). Strictly zero future leakage (verified by `test_backtest_has_no_future_leakage`).
- **3 candidate models (ordered simplest → complex):**
  1. `seasonal_naive` (repeat last 7 days) — WAPE `8.93%`
  2. `calendar_ridge` (7 weekday one-hot indicators + linear trend, `Ridge(alpha=1.0)`) — WAPE `8.97%`
  3. `holt_winters` (`ExponentialSmoothing`, additive damped trend, additive 7-day seasonality) — **WAPE `7.95%` (selected)**
- **Selection rule (`choose`):** Simplest model within `5%` (`tolerance=1.05`) of the lowest WAPE.
- **28-day forecast & intervals:** Predictions clipped to `>= 0`; city totals sum coherently to `All cities`. Approximate 80% interval uses `Z80 = 1.2816 × RMSE_daily` (weekly half-width scales by `√days` assuming independent daily errors). Next 28 days ≈ **`14,176` night orders** (`~3,545/week`).
- **Financial scenarios (28-day horizon):** Computes contribution after store cost using last-28-day variable margins for current fee mix vs control-group (paid-fee) margins:
  - `current_low`: `−₹4,20,699` · `current_base`: `−₹3,31,663` · `current_high`: `−₹2,42,626`
  - `fee_restored_same_demand`: `−₹1,47,048` *(Bengaluru & Mumbai positive)*
  - `fee_restored_13pct_less_demand`: `−₹2,61,884`

---

## 12. Zippto Insights Dashboard (`app.py`, `src/design.py`, `src/ui.py`, `assets/`, `views/`)

### 12.1 Design System (`assets/theme.css`, `.streamlit/config.toml`, `src/design.py`)
- **Visual identity:** Clean light-mode financial ledger interface designed around Zippto Insights' emerald brand palette and structured readability.
- **Color palette:** Canvas `#F6F8F5` · Cards `#FFFFFF` · Panel `#EFF3F0` · Hairline border `#DCE3DE` · Primary ink `#0E1B16` · Muted sage `#6B7A73` · Brand / Positive / Free delivery `#0B6B4D` · Night `#1D4ED8` · Day `#C27803` · Negative `#B91C1C` · Control `#6B7A73`.
- **Typography:** `Bricolage Grotesque` (headings, `-0.028em` tracking), `Hanken Grotesk` (body/UI), `IBM Plex Mono` (eyebrows, KPI labels, pills, SQL, chart ticks, tabular numerals).
- **Signature elements:** Faint `96px × 96px` spreadsheet grid fading down the top hero region (`[data-testid="stMain"]::before`), square hollow emerald cell-cursor eyebrow (`.zi-eyebrow::before`), official top-bar `st.logo(..., size="large")` emerald gradient icon + bold `Zippto Insights` wordmark (no version clutter), single-border flat KPI cards (`st.metric(..., border=False)` styled directly), emerald multiselect tags, translucent blurred top header bar.
- **Responsive design:** `@media` breakpoints at `1024px` and `768px`; KPI rows capped at max 3–4 cards per row (`3×2`, `3+2`, `2×2`) to avoid clipping/wrapping on laptops and mobile.
- **Hard-won Streamlit 1.41.1 fixes:**
  - Uses `[data-testid="stMainBlockContainer"]` (not legacy `.main .block-container`).
  - Uses flush-left single-line HTML strings inside `st.markdown(..., unsafe_allow_html=True)` so CommonMark never wraps indented HTML as `<pre><code>`.
  - Uses clean horizontal `st.radio` (avoiding Streamlit 1.41.1's upstream `st.segmented_control` `AppTest` `ButtonGroup.indices` bug).

### 12.2 Global Filter & Caching System (`src/ui.py`)
- **Filters:** `Period` (`Since launch` / `Before launch` / `All 16 weeks`), `City`, `Hour band` (`Night 00–04`, `Morning 04–12`, `Afternoon 12–17`, `Evening 17–24`), `Week starting`, `Experiment group` (`Free delivery` / `Control`), plus `Reset filters`.
- **Statistical safety:** Pages whose denominators would be invalidated by global filters (Experiment ITT, Customer Retention cohorts, Demand Forecast, Business Questions Q1–Q12) keep fixed populations and display clear scope banners.
- **Caching:** `@st.cache_resource` holds the read-only DuckDB connection; `@st.cache_data` keys queries on `(group_by, frozen_filters, db_mtime)` so database rebuilds automatically bust stale caches.

### 12.3 All 11 Functional Pages
| Section | Page | File | Key Features |
|---|---|---|---|
| EXECUTIVE | Executive Overview | `views/overview.py` | 6 mandatory KPIs with pre-launch deltas, Weekly Orders/Net GMV toggle, diverging city CM bars, Night vs Day snapshot, fixed-ITT experiment summary, evidence-based decision card, `City → Store → Date → Hour` drill-down + CSV export |
| EXECUTIVE | Unit Economics | `views/economics.py` | `3+2` GMV→CM KPI strip, Night/Day/Selection waterfall reconciling to `full_cm`, city diverging bar, stacked cost breakdown, hourly IST heatmap (`00–03` boxed), fixed-cost utilization incl. zero-order nights, store break-even table + interactive simulator |
| EXECUTIVE | Experiment Analysis | `views/experiment.py` | Design card, SRM & covariate balance table, fee-waiver manipulation check, primary `2×2` spotlight, secondary Holm-adjusted outcomes, dual-scale forest plot, weekly novelty lift chart + slope test, commercial interpretation |
| CUSTOMER & OPS | Customer Retention | `views/behaviour.py` | Repeat KPIs, order frequency histogram, 4 customer segments, repeat rate by city & group, 14d/28d cohort trend lines + heatmap matrix, descriptive vs randomised daytime spillover |
| CUSTOMER & OPS | Operational Performance | `views/operations.py` | `3×2` reliability KPIs, city Night vs Day on-time bars, GMV-share vs order-share refund table, weekly refund trend, hourly on-time heatmap, delivery-time distribution with avg promised line, store-level drill-down |
| CUSTOMER & OPS | Demand Forecast | `views/forecast.py` | Solid observed vs dashed 28d forecast + 80% interval, city selector, rolling backtest comparison & fold diagnostic, 28-day contribution scenarios, honest 8-week limitations |
| ANALYTICAL TRUST | Data Quality | `views/data_quality.py` | `3+2` audit KPIs, sequential reconciliation waterfall, overlapping vs at-step issue register + CSV export, UTC→IST & refund docs, 10 post-cleaning integrity checks |
| ANALYTICAL TRUST | Business Questions | `views/business_questions.py` | All 12 exact questions, live search box, structured tables, business interpretations, copyable exact SQL expanders, full CSV export |
| ANALYTICAL TRUST | Ask the Data | `views/ask.py` | Ask Zippto chat, 6 suggested prompts, 3-turn sanitized follow-up memory, `Clear conversation`, distinct status pills, verified result + table + chart + SQL + methodology expanders |
| DECISION | CFO Memo | `views/cfo_memo.py` | Real downloadable `cfo_memo.pdf` & `report.pdf`, decision card, Financial/Growth/Ops implications, risks, 4-step action plan |
| DECISION | Methodology | `views/methodology.py` | Sources, metric definitions, cost & stat methods, limitations, live Gemini eval metrics, embedded `docs/AI_USAGE_LOG.md` |

---

## 13. "Ask Zippto" Gen AI Assistant (`src/ai.py`, `views/ask.py`, `scripts/evaluate_ai.py`)

### 13.1 Execution Pipeline
```text
User Question
   │
   ▼
is_unsafe(q)  ──► True  ──► Blocked · safety guardrail (never hits Gemini or DuckDB)
   │ False
   ▼
_normalize_city_typos(q)    (difflib cutoff 0.78 on 4 cities, skipping unlisted cities)
   │
   ▼
Planner (Gemini JSON mode @ temp=0.0  ──on error/no key──►  plan_offline keyword rules)
   │
   ▼
Pydantic Strict Request Validation (extra="forbid", allowlisted tools/metrics/dims/cities, limit<=50)
   │
   ▼
execute(con, Request) via Read-Only DuckDB (src/metrics.py / sql/questions / experiment / forecast)
   │
   ├── tool == "unsupported" ──► Surfaces Request.reason + amber "Not available in dataset" pill
   │
   ▼
Gemini.word(result, question)  (direct Yes/No executive prose, preserves Night/Day/city labels)
   │
   ▼
Number-Grounding Gate:  numbers(wording) ⊆ numbers(source)
   ├── PASS ──► Display natural Gemini wording + "Verified database result" caption
   └── FAIL ──► Discard rewrite silently; display deterministic verified answer
```

### 13.2 Key Features & Tools
- **Approved tools (`Request.tool`):** `get_metric`, `get_summary`, `compare_groups`, `get_trend`, `rank_entities`, `get_experiment_results`, `get_forecast`, `get_data_quality`, `get_official_answer`, `unsupported`.
- **`get_summary` auto-split:** Whenever `hour_band` is unfiltered (post-launch/all), returns **`Total` + `Day` + `Night`** with explicit `profitable` / `at a loss` labels so daytime profit never masks night losses (e.g., Mumbai: overall `+₹42,24,145.68` profitable, Day `+₹43,08,567.26` profitable, **Night `−₹84,421.58` at a loss**).
- **Typo tolerance vs unlisted cities:** Auto-corrects `mumbsi → Mumbai`, `banglore → Bengaluru`, `gurgoan → Gurugram`, `hyderbad → Hyderabad` with zero false positives across 17 tested non-city/unlisted tokens. Unlisted cities (`Delhi`, `Pune`, `Chennai`, etc.) are honestly rejected in **both** Gemini and offline modes with the 4 supported cities listed.
- **Conversation memory:** `views/ask.py` sends the last 3 non-refused turns (`User` + `Assistant` summary, max `1,200` chars, **no PII, no SQL**) so follow-ups like `"what about hyderbad at night?"` resolve seamlessly.
- **Gemini 3.x response handling:** `Gemini._generate()` extracts only non-thought text parts (`not getattr(part, "thought", False)`), avoiding `thought_signature` warning spam and thinking leakage into JSON.
- **Model configuration:** Uses `gemini-3.5-flash-lite` (`.env` / `.env.example`) verified live with `0.5s` latency and `0` API errors (`gemini-3.8-flash` hit `503 UNAVAILABLE` during live probing on 27 Dec 2026).

### 13.3 Security Guardrails
1. Pre-API regex block (`is_unsafe`): rejects prompt injections, system-prompt/secret leaks, DDL/DML (`DROP`/`DELETE`/`INSERT`/`ALTER`), file/network access (`read_csv`, `http`), `customer_id`/PII exports, and inputs `> 500` chars.
2. Strict Pydantic schema (`extra="forbid"`, allowlisted enums, `limit <= 50`).
3. No free-form LLM-generated SQL ever executes against DuckDB.
4. Read-only DuckDB with `enable_external_access=False`, `memory_limit=1GB`, `threads=2`.
5. Numeric grounding check discards any rewrite containing an unverified number.
6. Graceful automatic fallback to deterministic planner on any network, quota, timeout, or JSON error.

### 13.4 Live 30-Question Evaluation (`scripts/evaluate_ai.py`)
Scored against SQL-verified expectations with bounded retry (max 2 retries on transient `ServerError`):
- Baseline: `26 / 30` (`0` API errors) — saved in `outputs/ai_evaluation_baseline.json`
- Iter 2: `21 / 26` (`4` transient `ServerError`s) — saved in `outputs/ai_evaluation_iter2.json`
- **Final (Iter 3):** **`29 / 30` strict tool match, `0` API errors** (`outputs/ai_evaluation.json`); sole strict mismatch (Q2) returned `rank_entities(metric="net_gmv", group_by=["city"], sort="descending")`, verified numerically identical to `sql/questions/q02.sql` (no Q2-specific prompt hack added, avoiding overfitting).

---

## 14. Executive PDF Reports (`scripts/report.py`)

Generates three artifacts directly from `data/zippto.duckdb` using one shared `evidence(con)` function:
1. **`docs/cfo_memo.pdf` (1 page):** Decision headline, 3 numbered evidence points, risks & uncertainty, and 4 next actions.
2. **`docs/report.pdf` (9 pages):** Executive summary, business context, data quality tables & reconciliation, metric definitions, all 12 questions with result tables + exact SQL, unit economics + bar chart + store break-even table, experiment balance + effects + weekly lift bar chart + novelty p-value, customer segments + spillover + cohorts, forecast backtest + weekly forecast + 28-day scenarios, recommendation + city decision matrix, concise **AI judgment** summary + live evaluation score (from `docs/AI_USAGE_LOG.md` & `outputs/ai_evaluation.json`), and limitations.
   - Styled with `keepWithNext` on `Heading1`/`Heading2` (zero orphaned headings) and widened `metric` column when `len(cols) >= 6` (zero mid-word wrapping).
3. **`README.md` (`<!-- findings --> ... <!-- /findings -->`):** Auto-syncs the headline decision and 3 findings block so GitHub, PDFs, and dashboard never drift out of sync.

---

## 15. Testing & CI (`tests/`, `.github/workflows/tests.yml`)

**112 total tests collected** (all Python 3.11 AST-compatible for GitHub Actions CI):

| Test File | Count | What It Verifies |
|---|---|---|
| `tests/test_data.py` | 22 | UTC→IST conversion (incl. launch-cutoff crossing), exact midnight/launch boundaries, exact + cross-system dedup, key-conflict quarantine, refund linkage/sign, unmatched refunds & test orders, unmapped city rejection, zero-order store-night cost reconciliation, subgroup allocation, refund non-multiplication, repeat rate, empty filter safety, allowlist blocking, break-even edge cases, independent raw-CSV pandas parity for Q1–Q12, nested zip extraction |
| `tests/test_analysis.py` | 8 | ITT zero-order customer retention, bootstrap reproducibility & constant-ratio test, Welch mean effect, mutually exclusive customer segments, cohort right-censoring exclusion, forecast zero-leakage backtest, non-negative coherent forecasts, simplest-within-5% model selection |
| `tests/test_dashboard.py` | 16 | All 11 views load with zero exceptions & titles, `app.py` shell loads, Overview night filter matches Q6 & Q8 SQL, global filters + drill-down + `Reset filters`, waterfall sums to `full_cm`, unreachable break-even simulator, fallback Ask Zippto chat |
| `tests/test_ai.py` | 66 | Q1–Q12 routing & exact SQL parity, 6 filtered metric queries vs metric layer, experiment/forecast tool routing, abstention, pre-API unsafe & adversarial fabrication blocking, Pydantic schema blocking, DuckDB read-only write/file blocking, API failure fallback, invented-number discarding, grounded wording with zero PII, unlisted-city rejection (`Delhi`), `get_summary` parity, `Night`/`Day` readable labels, fuzzy city typo correction (`mumbsi` → `Mumbai`) |

---

## 16. How to Run & Deploy

```powershell
# 1. Setup (PowerShell)
cd c:\Users\prasa\Downloads\Zippto\zippto-night-owl-analytics
uv venv --python 3.12 .venv
uv pip install -r requirements.txt --python .venv\Scripts\python.exe
copy .env.example .env   # add GEMINI_API_KEY (optional; works in fallback mode without it)

# 2. Build warehouse, outputs, and Q1–Q12 answers
.\.venv\Scripts\python.exe scripts/build.py

# 3. Generate PDFs and sync README findings
.\.venv\Scripts\python.exe scripts/report.py

# 4. Run full test suite (104 tests)
.\.venv\Scripts\python.exe -m pytest -q

# 5. Run live Gemini 30-question evaluation (requires GEMINI_API_KEY)
.\.venv\Scripts\python.exe scripts/evaluate_ai.py

# 6. Launch Zippto Insights dashboard
.\.venv\Scripts\streamlit.exe run app.py
```

**Streamlit Community Cloud deployment:**
1. Push repository to GitHub (raw CSVs, `.duckdb`, `outputs/`, and `.env` stay gitignored).
2. Deploy `app.py` with Python `3.11` (optionally add `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` in Streamlit Secrets).
3. On first visit, `src/ui.py::_build()` automatically runs `scripts/build.py`, downloads the dataset, builds `data/zippto.duckdb`, and caches everything cleanly.
4. Before final submission, fill `links.repo` and `links.dashboard` in `config.yaml` and re-run `python scripts/report.py`.

---

## 17. Known Limitations
- Only **8 weeks of post-launch data** exist — insufficient for a 28-day backtest, holiday effects, or annual seasonality.
- The randomised experiment tested the **free-delivery waiver**, not closing night operations altogether.
- Official contribution margin excludes refunds per `cost_sheet.json` (refund-adjusted sensitivity is reported alongside).
- Store-night break-even and 28-day scenarios assume control-group margin and do not model post-withdrawal elasticity.
- Automated headless browser screenshot QA is currently blocked on the local machine because `chrome-devtools-mcp` requires Node `>= 20.19.0` (system runs `v20.18.0`); all 11 views are tested via Streamlit `AppTest` and manually verified live at `http://localhost:8501`.
