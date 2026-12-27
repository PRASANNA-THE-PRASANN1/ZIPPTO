# AI Usage and Validation

## Architecture and Planning

I defined the project's objectives, analytical scope, technical requirements and implementation direction. ChatGPT assisted in refining the architectural approach, evaluating technology choices and structuring the development workflow around a single DuckDB metric layer, reproducible SQL answers, rigorous experiment analysis and a grounded Streamlit interface.

## Implementation

Claude and AI-assisted development tools supported script development, SQL queries, statistical workflows, dashboard implementation, debugging and technical refinement. Substantive implementation work was accelerated with these tools, and all design, metric and scope decisions remained tied to the original brief and cost sheet.

## Validation

Every analytical output and workflow was verified against the source data using automated tests (`pytest`), independent pure-pandas recomputation, raw-to-clean row reconciliation, SQL answer cross-checks, read-only database guardrails and regression testing. AI-generated code and suggestions were treated as provisional until backed by reproducible evidence. Detailed technical findings, test results and evaluation logs are retained separately in `docs/FINAL_QA.md` and `outputs/ai_evaluation.json`.

## AI Judgment: Error Identified and Corrected

An initial AI-generated data-profiling script used an incomplete city normalization map (omitting `BLR` and `Hyd`), which left **405 distinct conflicting `order_id`s** (`810` conflicting rows) unresolved after deduplication.

Cross-checking the raw city spellings against `orders.csv` identified `20,536` rows using `BLR` or `Hyd`. Expanding `city_map` in `config.yaml` to cover all 13 raw variants resolved every cross-system duplicate cleanly. Subsequent pipeline runs reported **`0` quarantined conflicts** in `outputs/data_quality.json` and full raw-to-clean reconciliation (`340,249` raw rows to `316,981` delivered orders), reinforcing the need to validate AI-generated transformations directly against the source dataset.
