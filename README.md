# Zippto Insights — Night Owl Analytics

[![Tests](https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO/actions/workflows/tests.yml/badge.svg)](https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO/actions/workflows/tests.yml)

**Is midnight-to-4 AM grocery delivery profitable, and does waiving the delivery fee build a durable habit?**

Zippto launched midnight-to-4 AM delivery across 4 cities (16 night-enabled stores) and waived the ₹25 night delivery fee for a random half of its 42,000 customers. This project cleans 16 weeks of raw order logs (`340,249 → 316,981` delivered orders), builds a DuckDB analytical warehouse with zero-order store-nights, reads out the randomised experiment, forecasts 4-week night demand, and serves everything inside an 11-page Streamlit decision app with a grounded AI query assistant.

## Decision & Key Findings
<!-- findings -->
**Restructure: end free night delivery; keep night operations in Bengaluru; run a time-limited paid-fee test in Mumbai; close night operations in Gurugram and Hyderabad.**

- **Nights lose money after store cost.** INR -21.52 per night order against INR 97.17 by day, a total of INR -631,513 since launch. 1 of 16 night stores cover their cost.
- **Free delivery buys orders at a loss.** Night orders per user rose 14.9%, but night margin per user before store cost fell by INR 12.48. The weekly lift faded from 36.6% to 0.0%.
- **The fee changes which stores can work.** At paid-fee margin, 8 of 16 stores cover cost if demand holds, and 4 if demand falls 13% (the whole experimental lift).
<!-- /findings -->

| City | Night orders (8 wks) | Night CM / order | Repeat % | On-time % | Stores covering (Now / Paid / −13%) | Action |
|---|---:|---:|---:|---:|---|---|
| Bengaluru | 10,070 | −₹1.77 | 86.0% | 80.3% | 1/4 · 4/4 · 4/4 | **Keep** |
| Mumbai | 8,973 | −₹9.41 | 86.0% | 80.7% | 0/4 · 4/4 · 0/4 | **Test (4 wks paid)** |
| Gurugram | 5,239 | −₹50.65 | 85.8% | 79.9% | 0/4 · 0/4 · 0/4 | **Close** |
| Hyderabad | 5,061 | −₹52.14 | 84.7% | 80.1% | 0/4 · 0/4 · 0/4 | **Close** |

## Links & Documentation

- **Full Report (PDF, 9 pages):** [docs/report.pdf](docs/report.pdf)
- **CFO Decision Memo (PDF, 1 page):** [docs/cfo_memo.pdf](docs/cfo_memo.pdf)
- **12 Business Questions & SQL:** [docs/ANSWERS.md](docs/ANSWERS.md) · [docs/answer_table.csv](docs/answer_table.csv)
- **AI Usage & Validation:** [docs/AI_USAGE_LOG.md](docs/AI_USAGE_LOG.md)
- **Architecture & Feature Guide:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **QA, Checklist & Walkthrough:** [docs/FINAL_QA.md](docs/FINAL_QA.md) · [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) · [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md)
- **Live Dashboard:** *Deploy `app.py` on Streamlit Community Cloud (instructions below) and add the URL to `config.yaml`.*

## Suggested Review Path

1. **Executive Overview** — 6 KPIs, weekly Day vs Night trends, city margins, experiment summary, recommendation, and `City → Store → Date → Hour` drill-down.
2. **Unit Economics** — GMV-to-CM waterfall, hourly IST heatmap, fixed store-night cost inclusion (`896` store-nights = `₹20,60,800`), and break-even simulator.
3. **Experiment Analysis** — SRM (`p = 0.34`), balance (`max |SMD| = 0.031`), fee check (`₹0` vs `₹25`), primary/secondary Holm-adjusted outcomes, forest plot, and novelty slope test (`p = 5.5e-14`).
4. **Customer Retention** — repeat rate (`85.7%`), 14d/28d cohorts, and daytime spillover (descriptive vs randomised offer).
5. **Demand Forecast** — rolling-origin backtest (`holt_winters`, 14-day WAPE `7.95%`), 28-day forecast (`~14,176` orders), and financial scenarios.
6. **Data Quality & Business Questions** — exact `340,249 → 316,981` reconciliation, UTC→IST flips (`15,484` delivered orders), and all 12 verified queries.
7. **Ask Zippto** — natural-language assistant backed by read-only DuckDB, Pydantic validation, number grounding, and offline fallback.
8. **CFO Memo & Methodology** — city decision matrix, downloadable PDFs, definitions, and AI usage summary.

## Architecture

```text
data/raw/ (auto-fetched if absent)
   └─▶ src/clean.py        normalise UTC→IST, map 13 city spellings, dedup, move refunds, audit
         └─▶ data/zippto.duckdb (sql/model.sql: fact_store_night, v_order_economics, v_ledger)
               ├─▶ src/metrics.py       single parameterised metric layer
               ├─▶ sql/questions/       q01.sql – q12.sql (verified against pandas)
               ├─▶ src/experiment.py    ITT, SRM, SMD, bootstrap, Holm, novelty slope
               ├─▶ src/customers.py     segments, cohorts, descriptive vs causal spillover
               ├─▶ src/forecast.py      rolling backtest + Holt-Winters 28-day outlook
               ├─▶ src/ai.py            Ask Zippto (Gemini structured planner + fallback)
               ├─▶ scripts/report.py    cfo_memo.pdf (1 p.), report.pdf (9 p.), README sync
               └─▶ app.py + views/      11-page Streamlit + Plotly dashboard
```

## Run Locally

```powershell
git clone https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO.git
cd ZIPPTO
python -m venv .venv
.\.venv\Scripts\Activate.ps1    # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python scripts/build.py         # fetches raw v1.1 zip if data/raw/ is empty and builds DuckDB
python scripts/report.py        # builds docs/cfo_memo.pdf & docs/report.pdf
python -m pytest -q             # 112 tests (data, analysis, dashboard, AI & guardrails)
streamlit run app.py            # opens Zippto Insights at http://localhost:8501
```

Optional Gemini mode for **Ask Zippto**: copy `.env.example` to `.env` and add `GEMINI_API_KEY` (default model: `gemini-3.5-flash-lite`). Without a key, the assistant runs in deterministic fallback mode. Score the planner with `python scripts/evaluate_ai.py`.

## Verification Snapshot

- **Automated tests:** `112 passed, 0 failed` (`test_ai.py`: 66 · `test_data.py`: 22 · `test_dashboard.py`: 16 · `test_analysis.py`: 8).
- **Analytical cross-check:** All 12 SQL answers independently recomputed from raw CSVs in pure pandas with exact match.
- **Ask Zippto live eval (`gemini-3.5-flash-lite`):** `29 / 30` strict tool matches, `0` API errors (`outputs/ai_evaluation.json`; Q2 returned identical ranked Net GMV via `rank_entities`).

## Deploy (Streamlit Community Cloud)

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Click **Create app** → Repository: `PRASANNA-THE-PRASANN1/ZIPPTO`, Branch: `main`, Main file path: `app.py`, Python version: **`3.11`**.
3. Under **Advanced settings → Secrets**, optionally add:
   ```toml
   GEMINI_API_KEY = "your-new-rotated-key"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   ```
4. Click **Deploy**. On first load, `src/ui.py` downloads the raw dataset and builds `data/zippto.duckdb` automatically.
5. Paste the live URL into `links.dashboard` in `config.yaml`, rerun `python scripts/report.py`, and push the updated PDFs.

## Limitations

- Only 8 weeks of post-launch data exist — too short for a 28-day backtest, holiday effects, or annual seasonality.
- The randomised experiment tested the free-delivery fee waiver, not closing night operations altogether.
- Official contribution margin excludes refunds per `cost_sheet.json` (a refund-adjusted sensitivity is reported separately).
- Raw competition data is not redistributed in this repository.
