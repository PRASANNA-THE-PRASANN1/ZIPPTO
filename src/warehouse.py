"""Load cleaned frames into DuckDB and create the analytical model."""
import json

import duckdb
import pandas as pd

from src.clean import CFG, ROOT


def cost_params() -> pd.DataFrame:
    sheet = json.loads((ROOT / CFG["paths"]["raw"] / "cost_sheet.json").read_text())
    return pd.DataFrame([{
        "margin": sheet["gross_margin_on_goods"],
        "packaging": sheet["packaging_cost_per_order"],
        "night_cost": sheet["night_store_cost_per_store_per_night_inr"],
        "launch": pd.Timestamp(CFG["launch"]),
    }])


def with_hour_band(orders: pd.DataFrame) -> pd.DataFrame:
    band = {h: name for name, (a, b) in CFG["hour_bands"].items() for h in range(a, b)}
    return orders.assign(hour_band=orders.hour.map(band))


def build(con: duckdb.DuckDBPyConnection, frames: dict[str, pd.DataFrame]) -> None:
    """Create base tables from frames, then run sql/model.sql."""
    frames = {**frames, "fact_orders": with_hour_band(frames["fact_orders"])}
    for name, frame in frames.items():
        con.register("frame", frame)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM frame")
        con.unregister("frame")
    con.execute((ROOT / "sql" / "model.sql").read_text())


def connect_readonly(path: str) -> duckdb.DuckDBPyConnection:
    """No writes, no file or network access, bounded resources."""
    return duckdb.connect(path, read_only=True, config={
        "enable_external_access": False, "memory_limit": "1GB", "threads": 2})
