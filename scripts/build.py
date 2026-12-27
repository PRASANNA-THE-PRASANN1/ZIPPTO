"""Run the pipeline: python scripts/build.py"""
import io
import json
import os
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import answers, customers, experiment, forecast, warehouse  # noqa: E402
from src.clean import CFG, audit, clean_orders, load_raw  # noqa: E402
from src.metrics import break_even_orders, kpis  # noqa: E402


def economics(con, out: Path) -> None:
    since = {"post_launch": True}
    kpis(con, ["city", "hour_band"], since).to_csv(out / "unit_economics.csv", index=False)
    cost = warehouse.cost_params().night_cost[0]
    night = kpis(con, ["city"], {**since, "is_night": True})
    night["break_even_orders_per_store_night"] = [break_even_orders(cost, v) for v in night.variable_cm_per_order]
    night.to_csv(out / "night_break_even.csv", index=False)
    cols = ["orders", "variable_cm_per_order", "fixed_cost", "cm_per_order", "refund_adjusted_cm_per_order"]
    print(kpis(con, ["is_night"], since)[["is_night", *cols]].round(2).to_string(index=False))
    print(night[["city", *cols, "break_even_orders_per_store_night"]].round(2).to_string(index=False))
    print(con.execute("""SELECT count(*) store_nights, sum(fixed_cost) ledger_cost,
        (SELECT sum(fixed_cost) FROM v_ledger) allocated_plus_unallocated,
        (SELECT count(*) FROM v_ledger WHERE orders = 0) zero_order_nights,
        count(*) / count(DISTINCT order_date) stores, count(DISTINCT order_date) nights
        FROM fact_store_night""").df().to_string(index=False))


NEEDED = ["orders.csv", "customers.csv", "stores.csv", "riders.csv",
          "experiment_assignment.csv", "cost_rider_by_hour.csv", "cost_sheet.json"]


def fetch_raw(url: str, dest: Path) -> None:
    """Download the organiser's zip when raw files are absent; nothing is redistributed."""
    if all((dest / name).exists() for name in NEEDED):
        return
    dest.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    found = {Path(n).name: n for n in archive.namelist() if not n.startswith("__MACOSX")}
    missing = [n for n in NEEDED if n not in found]
    if missing:
        raise FileNotFoundError(f"Not in the download: {missing}")
    for name in NEEDED:
        (dest / name).write_bytes(archive.read(found[name]))


def main() -> None:
    fetch_raw(CFG["data_url"], ROOT / CFG["paths"]["raw"])
    tables = load_raw(ROOT / CFG["paths"]["raw"])
    delivered, refunds, quarantined, removed = clean_orders(tables["orders"])
    report = audit(tables, delivered, refunds, removed)
    if not report["reconciliation"]["balanced"]:
        raise RuntimeError("Row counts do not reconcile")

    out = ROOT / CFG["paths"]["outputs"]
    out.mkdir(exist_ok=True)
    (out / "data_quality.json").write_text(json.dumps(report, indent=2))

    frames = {
        "raw_orders": tables["orders"],
        "fact_orders": delivered.drop(columns=["is_test", "status"]),
        "fact_refunds": refunds,
        "quarantine": quarantined,
        "dim_customers": tables["customers"],
        "dim_stores": tables["stores"],
        "dim_riders": tables["riders"],
        "dim_experiment": tables["experiment_assignment"],
        "dim_hourly_cost": tables["cost_rider_by_hour"],
        "cost_params": warehouse.cost_params(),
    }
    db_path = ROOT / CFG["paths"]["db"]
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = db_path.with_name(f"{db_path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp_wal = Path(f"{tmp_db}.wal")
    for leftover in (tmp_db, tmp_wal):
        leftover.unlink(missing_ok=True)
    try:
        # Build in an isolated temp file and swap atomically so concurrent read-only
        # sessions never open the live database while a read-write connection is active.
        with duckdb.connect(str(tmp_db)) as con:
            warehouse.build(con, frames)
            economics(con, out)
            results, weekly = experiment.run(con)
            (out / "experiment_results.json").write_text(json.dumps(results, indent=2))
            weekly.to_csv(out / "experiment_weekly.csv", index=False)
            people = customers.behaviour_table(con)
            folder = out / "customer_analysis"
            folder.mkdir(exist_ok=True)
            customers.segments(people).to_csv(folder / "segments.csv", index=False)
            customers.cohorts(con).to_csv(folder / "cohorts.csv", index=False)
            (folder / "spillover.json").write_text(json.dumps({
                "night_vs_other": customers.night_vs_other(people),
                "randomised": customers.randomised_spillover(people)}, indent=2))
            for name, frame in forecast.run(con).items():
                frame.to_csv(out / f"{name}.csv", index=False)
            print(answers.write(con, ROOT / "docs")[["id", "answer"]].to_string(index=False))
            con.execute("CHECKPOINT")
        os.replace(tmp_db, db_path)
    finally:
        for leftover in (tmp_db, tmp_wal):
            leftover.unlink(missing_ok=True)
    print("Reconciliation:", report["reconciliation"])


if __name__ == "__main__":
    main()
