"""Run the 12 SQL files and write the answer table."""
from pathlib import Path

import duckdb
import pandas as pd

from src.clean import ROOT

QUESTIONS = [
    ("Delivered orders after cleaning (all 16 weeks)", "orders", "Delivered, deduplicated, non-test orders"),
    ("Net GMV by city since launch, ranked", "INR", "GMV minus refunds, refunds attributed to the parent order"),
    ("Share of orders since launch that are night orders", "%", "Night = 00:00-04:00 IST"),
    ("Average order value of night and day orders since launch", "INR", "Mean GMV before discount"),
    ("On-time % for night and day orders since launch", "%", "delivered_minutes <= promised_minutes"),
    ("Contribution margin per order, night and day, since launch", "INR/order",
     "Net revenue - rider - packaging - night store cost (all store-nights)"),
    ("City with the most negative contribution margin per night order", "INR/order", "As Q6, by city"),
    ("Night repeat rate", "%", "Night customers since launch with 2 or more night orders"),
    ("Refund rate for night and day orders since launch", "%", "Refunded GMV / delivered GMV"),
    ("Duplicate order rows removed", "rows", "Exact copies plus app/legacy_pos double logging"),
    ("Raw rows with UTC timestamps", "rows", "created_at ending in Z, before cleaning"),
    ("Night orders per assigned user by group, and lift", "orders/user; %",
     "All assigned customers, since launch"),
]


def run(con: duckdb.DuckDBPyConnection, number: int) -> pd.DataFrame:
    return con.execute((ROOT / "sql" / "questions" / f"q{number:02d}.sql").read_text()).df()


def _text(frame: pd.DataFrame) -> str:
    rows = [", ".join(f"{c}={v}" for c, v in r.items()) for r in frame.to_dict("records")]
    return "; ".join(rows)


def write(con: duckdb.DuckDBPyConnection, docs: Path) -> pd.DataFrame:
    """Write docs/answer_table.csv and docs/ANSWERS.md."""
    records, sections = [], ["# Zippto Night Owl: answer table"]
    for i, (question, unit, definition) in enumerate(QUESTIONS, 1):
        answer = _text(run(con, i))
        file = f"sql/questions/q{i:02d}.sql"
        query = (ROOT / file).read_text().strip()
        records.append(dict(id=i, question=question, answer=answer, unit=unit,
                            definition=definition, sql=query, sql_file=file))
        sections.append(f"## Q{i}. {question}\n\n**Answer:** {answer}\n\n"
                        f"Unit: {unit}. Definition: {definition}. File: `{file}`\n\n```sql\n{query}\n```")
    table = pd.DataFrame(records)
    table.to_csv(docs / "answer_table.csv", index=False)
    (docs / "ANSWERS.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return table
