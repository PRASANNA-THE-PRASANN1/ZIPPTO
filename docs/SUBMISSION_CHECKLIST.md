# Zippto Insights — Submission Compliance Checklist

Status legend: **PASS** (verified locally with evidence) · **PARTIAL** (implemented locally; external or manual action pending) · **FAIL** · **NOT VERIFIED**.

---

## 1. Mandatory Requirements (M1–M7)

| ID | Requirement | Implementation | Dashboard / Report | Verification Evidence | Status |
|---|---|---|---|---|---|
| M1 | Data quality audit: every issue, rows affected, fix, before/after counts | `src/clean.py`, `scripts/build.py`, `outputs/data_quality.json` | Data Quality page; Report §3 | `340,249 → 316,981` (`balanced=True`); `1,133` exact + `2,569` cross-sys dupes; `102,224` UTC (`15,484` delivered Night/Day flips, `171` launch flips; `17,710` / `201` raw); `900` test; `8,661` cancelled; `10,005` refunds moved; `0` quarantined; `10/10` integrity checks = `0` failing | **PASS** |
| M2 | Unit economics: GMV → net revenue → rider, packaging, night store cost (incl. zero-order nights) by hour band & city | `sql/model.sql` (`fact_store_night`, `v_order_economics`, `v_ledger`), `src/metrics.py` | Unit Economics page; Report §6 | Independent pandas parity: Night `−₹21.52/order` (`₹48.71` var., `−₹6,31,513.43` total), Day `+₹97.17/order`; `896` store-nights = `₹20,60,800`; refund-adj. sensitivity labeled separately (`−₹34.44/order`) | **PASS** |
| M3 | The 12 business questions with answers and exact executable SQL | `sql/questions/q01–q12.sql`, `src/answers.py`, `docs/ANSWERS.md`, `docs/answer_table.csv` | Business Questions page; Report §5 | Independent raw-CSV pandas recomputation matches all 12 SQL outputs within floating tolerance; verified in `test_sql_answers_match_independent_pandas` | **PASS** |
| M4 | Free-delivery experiment readout: randomisation, conversion, frequency, AOV, margin, CIs, significance, novelty | `src/experiment.py`, `outputs/experiment_results.json`, `outputs/experiment_weekly.csv` | Experiment Analysis page; Report §7 | ITT `42,000` users (`21,098` / `20,902`), SRM `p=0.34`, `max|SMD|=0.031`, fee check `₹0` vs `₹25`, orders/user `+14.9%` (`p<0.001`), var. CM/user `−₹12.48` (`p<0.001`), Holm correction, novelty slope test `p=5.5e-14` (`36.6% → 0.0%`) | **PASS** |
| M5 | Dashboard: orders, GMV, AOV, CM/order, repeat rate, on-time %, filtered by city, hour band, week, experiment group, with drill-down | `app.py`, `src/ui.py`, `src/design.py`, `views/*.py` | All 11 pages | `AppTest` verifies all 11 views, global filters, reset, SQL parity, drill-down (`City → Store → Date → Hour`); **automated browser screenshot QA blocked locally by Node `v20.18.0`** (manual visual review pending) | **PARTIAL** |
| M6 | 1-page CFO memo: decision, 3 evidence points, risks | `scripts/report.py`, `docs/cfo_memo.pdf`, `views/cfo_memo.py` | CFO Memo page; `docs/cfo_memo.pdf` | Visually inspected PDF: **exactly 1 page**, clear restructure decision, 3 data-backed evidence points, risks/limitations, 4 concrete next actions, real PDF download button | **PASS** |
| M7 | AI judgment: where AI helped, how checked, ≥1 genuine AI mistake | `docs/AI_USAGE_LOG.md`, `views/methodology.py`, `scripts/report.py` | Methodology page; Report §11 | Concise first-person methodology covering planning, implementation, validation, and verified city-map error (`405` distinct conflicting `order_id`s / `810` rows → `0` quarantined in `outputs/data_quality.json`); detailed technical QA logs retained separately in `docs/FINAL_QA.md` | **PASS** |

---

## 2. Bonus Features (3 / 3)

| Bonus | Requirement | Implementation | Verification Evidence | Status |
|---|---|---|---|---|
| B1 | Do night users order more during the day too? | `src/customers.py`, `views/behaviour.py` | Descriptive (`−0.053`, `p=0.089`, selection bias noted) vs randomised offer ITT (`+0.033`, 95% CI `[−0.026, 0.091]`, `p=0.275`); right-censoring-safe 14d/28d cohorts | **PASS** |
| B2 | 4-week night demand forecast | `src/forecast.py`, `views/forecast.py` | 3-model rolling-origin backtest (14-day test folds, zero future leakage); `holt_winters` selected (WAPE `7.95%`); 28-day forecast `~14,176` orders with approx. 80% intervals + 5 financial scenarios | **PASS** |
| B3 | "Ask the data" chat | `src/ai.py`, `views/ask.py`, `scripts/evaluate_ai.py` | Pydantic strict schema, read-only DuckDB, pre-API adversarial blocks, number-grounding gate, `get_summary` auto Day/Night split, fuzzy typo correction, 3-turn memory, live eval `29/30` strict (`0` API errors) + offline fallback | **PASS** |

---

## 3. External Submission Deliverables (Manual Actions Pending)

| Deliverable | Requirement | Local Status | Pending Action |
|---|---|---|---|
| Public GitHub repo | Public repo created after brief unlocked, containing SQL/code/README/PDFs | Local folder is **not yet a Git repo** | Run `git init`, commit (verifying `.env`, `data/raw/`, `data/*.duckdb`, `outputs/` are excluded), push to new public GitHub repo |
| Public live dashboard link | Live Streamlit Community Cloud URL | Tested locally at `http://localhost:8501` | Deploy `app.py` (Python 3.11) on Streamlit Community Cloud; add `GEMINI_API_KEY` & `GEMINI_MODEL=gemini-3.5-flash-lite` in Secrets |
| Public report doc link | Public PDF link in repo (`docs/report.pdf` + `docs/cfo_memo.pdf`) | Built locally; `links.repo` and `links.dashboard` still blank in `config.yaml` | Populate `config.yaml` URLs, rerun `python scripts/report.py`, commit & push |
| Security hygiene | Zero committed secrets; rotate exposed dev key | `0` secrets found outside gitignored `.env` | **Rotate** the Gemini API key pasted in chat earlier |
| Human visual check | Desktop (1440px, 1280px) & mobile (390px) check across 11 pages | Automated browser tool blocked by Node `v20.18.0` | Inspect live app & optionally save 2–3 screenshots for `README.md` |

---

## 4. Exact Verification Links to Fill Before Final Submit

- **GitHub Repository URL:** https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO
- **Live Dashboard URL:** `______________________________`
- **Report PDF URL (GitHub blob):** https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO/blob/main/docs/report.pdf
- **CFO Memo PDF URL (GitHub blob):** https://github.com/PRASANNA-THE-PRASANN1/ZIPPTO/blob/main/docs/cfo_memo.pdf
