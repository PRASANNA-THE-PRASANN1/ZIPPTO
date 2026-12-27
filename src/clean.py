"""Audit and clean the raw files. Raw data is only read."""
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "config.yaml").read_text())
AMOUNTS = ["gmv", "discount", "delivery_fee"]


def load_raw(raw_dir: Path) -> dict[str, pd.DataFrame]:
    """Read every CSV; orders stay as text so exact duplicates are truly exact."""
    tables = {p.stem: pd.read_csv(p) for p in raw_dir.glob("*.csv") if p.stem != "orders"}
    tables["orders"] = pd.read_csv(raw_dir / "orders.csv", dtype=str, keep_default_na=False)
    return tables


def normalise(raw: pd.DataFrame) -> pd.DataFrame:
    """Type columns, convert timestamps to naive IST and canonicalise city."""
    df = raw.copy()
    utc = df.created_at.str.endswith("Z")
    stamp = pd.to_datetime(df.created_at.str.rstrip("Z"), format="ISO8601")
    df["created_at"] = stamp.where(~utc, stamp + pd.Timedelta(hours=5, minutes=30))
    city = df.city.str.strip().str.lower().map(CFG["city_map"])
    if city.isna().any():
        raise ValueError(f"Unmapped cities: {sorted(df.city[city.isna()].unique())}")
    df["city"] = city
    for col in AMOUNTS + ["promised_minutes", "delivered_minutes"]:
        df[col] = pd.to_numeric(df[col].replace("", None))
    df["is_test"] = df.is_test.map({"True": True, "False": False}).astype(bool)
    df["status"] = df.status.str.strip().str.upper()
    return df


def add_time_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Derive business date, hour, night flag, week and launch flag from IST."""
    launch = pd.Timestamp(CFG["launch"])
    start, end = CFG["night_hours"]
    ts = df.created_at
    df = df.assign(order_date=ts.dt.normalize(), hour=ts.dt.hour)
    df["is_night"] = df.hour.ge(start) & df.hour.lt(end)
    df["week_start"] = df.order_date - pd.to_timedelta(ts.dt.dayofweek, unit="D")
    df["post_launch"] = ts.ge(launch)
    return df


def clean_orders(raw: pd.DataFrame):
    """Return (delivered orders, refunds, quarantined rows, removal counts)."""
    exact = raw.duplicated()
    df = normalise(raw[~exact])

    # Same order logged by both systems: identical once time and city are normalised.
    df = df.sort_values("source_system", kind="stable")  # 'app' sorts first
    keys = [c for c in df.columns if c != "source_system"]
    cross = df.duplicated(subset=keys)
    df = df[~cross]

    conflict = df.order_id.duplicated(keep=False)
    quarantine = [df[conflict].assign(reason="conflicting order_id")]
    df = df[~conflict]

    test = df.is_test
    df = df[~test]
    cancelled = df.status.eq("CANCELLED")
    delivered = df[df.status.eq("DELIVERED")]
    refunds = df[df.status.eq("REFUNDED")]

    bad = delivered.gmv.le(0) | delivered.discount.lt(0) | delivered.discount.gt(delivered.gmv) | delivered.delivery_fee.lt(0)
    quarantine.append(delivered[bad].assign(reason="invalid amount"))
    delivered = delivered[~bad]

    refunds = refunds.assign(parent_order_id=refunds.order_id.str.replace(r"-R$", "", regex=True))
    orphan = ~refunds.parent_order_id.isin(delivered.order_id) | refunds.gmv.ge(0)
    quarantine.append(refunds[orphan].assign(reason="unmatched or non-negative refund"))
    refunds = refunds[~orphan].assign(refund_amount=lambda r: -r.gmv)

    quarantined = pd.concat(quarantine, ignore_index=True)
    removed = {
        "exact_duplicate": int(exact.sum()),
        "cross_system_duplicate": int(cross.sum()),
        "test_order": int(test.sum()),
        "cancelled": int(cancelled.sum()),
        "quarantined": len(quarantined),
    }
    fact_refunds = refunds[["order_id", "parent_order_id", "created_at", "refund_amount"]]
    return (add_time_fields(delivered).sort_values("order_id").reset_index(drop=True),
            fact_refunds.sort_values("order_id").reset_index(drop=True), quarantined, removed)


def audit(tables: dict, delivered: pd.DataFrame, refunds: pd.DataFrame, removed: dict) -> dict:
    """Build the issue table and the raw-to-clean row reconciliation."""
    raw = tables["orders"]
    city_variant = ~raw.city.isin(CFG["city_map"].values())
    utc = raw.created_at.str.endswith("Z")
    cancelled = raw.status.str.upper().eq("CANCELLED")
    test = raw.is_test.eq("True")
    kept = pd.concat([delivered.order_id, refunds.order_id])
    kept_rows = raw[~raw.duplicated()].drop_duplicates("order_id")
    kept_rows = kept_rows[kept_rows.order_id.isin(kept)]

    def issue(name, raw_n, step_n, rule, gone, changed, left, impact):
        return dict(issue=name, raw_rows=int(raw_n), rows_at_step=int(step_n), rule=rule,
                    removed=int(gone), modified=int(changed), remaining=int(left),
                    status="PASS" if left == 0 else "REVIEW", impact=impact)

    ex, cr = removed["exact_duplicate"], removed["cross_system_duplicate"]
    issues = [
        issue("Exact duplicate rows", ex, ex, "Keep first copy", ex, 0, 0, "Inflates orders and GMV"),
        issue("Cross-system duplicate orders", cr, cr, "Match on all fields after IST/city fix; keep app",
              cr, 0, delivered.order_id.duplicated().sum(), "Inflates orders and GMV"),
        issue("City spelling variants", city_variant.sum(), (~kept_rows.city.isin(CFG["city_map"].values())).sum(),
              "Map to 4 cities", 0, (~kept_rows.city.isin(CFG["city_map"].values())).sum(),
              (~delivered.city.isin(CFG["city_map"].values())).sum(), "Splits city totals"),
        issue("UTC timestamps", utc.sum(), kept_rows.created_at.str.endswith("Z").sum(), "Add 05:30",
              0, kept_rows.created_at.str.endswith("Z").sum(), 0, "Misclassifies night/day and launch date"),
        issue("Test orders", test.sum(), removed["test_order"], "Exclude", removed["test_order"], 0, 0,
              "Fake demand"),
        issue("Cancelled orders", cancelled.sum(), removed["cancelled"], "Exclude from delivered",
              removed["cancelled"], 0, 0, "No revenue or delivery"),
        issue("Refunds as negative rows", raw.status.eq("REFUNDED").sum(), len(refunds),
              "Move to fact_refunds, link by parent order_id", len(refunds), 0, 0, "Not extra orders"),
        issue("Quarantined rows", removed["quarantined"], removed["quarantined"],
              "Conflicts, invalid amounts, unmatched refunds", removed["quarantined"], 0, 0, "Unusable"),
    ]
    stores = tables["stores"].set_index("store_id")
    signup = delivered.customer_id.map(pd.to_datetime(tables["customers"].set_index("customer_id").signup_date))
    night_on = delivered.store_id.map(stores.night_enabled)
    checks = {
        "unknown_customer": ~delivered.customer_id.isin(tables["customers"].customer_id),
        "unknown_store": ~delivered.store_id.isin(stores.index),
        "unknown_rider": ~delivered.rider_id.isin(tables["riders"].rider_id),
        "order_city_differs_from_store": delivered.city.ne(delivered.store_id.map(stores.city)),
        "missing_delivered_minutes": delivered.delivered_minutes.isna(),
        "night_order_before_launch": delivered.is_night & ~delivered.post_launch,
        "night_order_at_non_night_store": delivered.is_night & ~night_on.astype(bool),
        "order_before_signup": delivered.order_date.lt(signup),
        "refund_exceeds_order_gmv": refunds.refund_amount.gt(
            refunds.parent_order_id.map(delivered.set_index("order_id").gmv) + 0.01),
        "refund_before_order": refunds.created_at.lt(
            refunds.parent_order_id.map(delivered.set_index("order_id").created_at)),
    }
    reconciliation = {"raw_rows": len(raw), **{f"less_{k}": v for k, v in removed.items()},
                      "less_refund_rows_moved": len(refunds), "delivered_orders": len(delivered)}
    reconciliation["balanced"] = len(raw) - sum(removed.values()) - len(refunds) == len(delivered)
    return {"issues": issues, "checks": {k: int(v.sum()) for k, v in checks.items()},
            "reconciliation": reconciliation,
            "date_range": [str(delivered.created_at.min()), str(delivered.created_at.max())]}
