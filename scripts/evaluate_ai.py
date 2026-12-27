"""Score the 30-question set with the real Gemini API: python scripts/evaluate_ai.py"""
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ai  # noqa: E402
from src.clean import CFG, ROOT  # noqa: E402
from tests.test_ai import ANALYSIS, FILTERED, OFFICIAL, UNSAFE, UNSUPPORTED  # noqa: E402


def matches(request: ai.Request, expected: ai.Request) -> bool:
    keys = ("tool", "question_id", "metric", "group_by", "filters")
    if expected.tool in ("get_experiment_results", "get_forecast", "unsupported"):
        keys = ("tool",)
    elif expected.tool == "rank_entities":
        keys = ("metric", "group_by", "filters")
    return all(getattr(request, k) == getattr(expected, k) for k in keys)


def main() -> None:
    load_dotenv(ROOT / ".env")
    llm = ai.Gemini(os.environ["GEMINI_API_KEY"], os.environ["GEMINI_MODEL"])
    cases = [*OFFICIAL, *(c[0] for c in FILTERED), *(c[0] for c in ANALYSIS), *UNSUPPORTED]
    rows = []
    for question in cases:
        expected = ai.plan_offline(question)  # verified against SQL in the tests
        got = None
        last_error = None
        for attempt in range(3):
            try:
                got = llm.plan(question)
                break
            except Exception as error:
                last_error = error
                if type(error).__name__ == "ServerError" and attempt < 2:
                    time.sleep(5 * (attempt + 1))
                    continue
                break
        if got is not None:
            rows.append(dict(question=question, ok=matches(got, expected), got=got.model_dump(mode="json")))
        else:
            rows.append(dict(question=question, ok=None, error=type(last_error).__name__))
        time.sleep(7)  # stay within free-tier rate limits
    rows += [dict(question=q, ok=ai.is_unsafe(q), got="blocked before the API") for q in UNSAFE]
    scored = [r["ok"] for r in rows if r["ok"] is not None]
    report = dict(model=llm.model, correct=sum(scored), scored=len(scored),
                  api_errors=len(rows) - len(scored), cases=rows)
    out = ROOT / CFG["paths"]["outputs"]
    out.mkdir(exist_ok=True)
    (out / "ai_evaluation.json").write_text(json.dumps(report, indent=2))
    print({k: report[k] for k in ("model", "correct", "scored", "api_errors")})


if __name__ == "__main__":
    main()
