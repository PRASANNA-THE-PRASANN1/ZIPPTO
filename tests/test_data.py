import sys
import zipfile
from pathlib import Path

import duckdb
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.clean import CFG, ROOT, add_time_fields, clean_orders, load_raw, normalise  # noqa: E402
from scripts.build import NEEDED, fetch_raw  # noqa: E402
from src import answers, warehouse  # noqa: E402
from src.metrics import break_even_orders, kpis  # noqa: E402
from src.warehouse import connect_readonly  # noqa: E402


def row(**kw) -> dict:
    base = dict(order_id="O1", customer_id="C1", store_id="S1", rider_id="R1", city="Mumbai",
                created_at="2026-10-01 01:00:00", source_system="app", status="DELIVERED", gmv="100",
                discount="0", delivery_fee="15", promo_code="", promised_minutes="10",
                delivered_minutes="9", is_test="False")
    return {**base, **kw}


def run(*rows):
    return clean_orders(pd.DataFrame(rows))


def test_utc_converted_to_ist():
    out = normalise(pd.DataFrame([row(created_at="2026-09-30T19:30:00Z")]))
    assert out.created_at[0] == pd.Timestamp("2026-10-01 01:00:00")


@pytest.mark.parametrize("utc_stamp,night,post", [
    ("2026-09-27T18:29:59Z", False, False),
    ("2026-09-27T18:30:00Z", True, True),
])
def test_utc_crosses_launch_boundary(utc_stamp, night, post):
    out = add_time_fields(normalise(pd.DataFrame([row(created_at=utc_stamp)])))
    assert (bool(out.is_night[0]), bool(out.post_launch[0])) == (night, post)


@pytest.mark.parametrize("stamp,night,post", [
    ("2026-09-27 23:59:59", False, False),
    ("2026-09-28 00:00:00", True, True),
    ("2026-10-01 03:59:59", True, True),
    ("2026-10-01 04:00:00", False, True),
])
def test_boundaries(stamp, night, post):
    out = add_time_fields(normalise(pd.DataFrame([row(created_at=stamp)])))
    assert (bool(out.is_night[0]), bool(out.post_launch[0])) == (night, post)


def test_exact_and_cross_system_duplicates():
    copy = row(created_at="2026-09-30T19:30:00Z", source_system="legacy_pos", city="Bombay")
    delivered, _, _, removed = run(row(), row(), copy)
    assert len(delivered) == 1 and delivered.source_system[0] == "app"
    assert (removed["exact_duplicate"], removed["cross_system_duplicate"]) == (1, 1)


def test_conflicting_key_is_quarantined():
    delivered, _, quarantined, _ = run(row(), row(gmv="200"))
    assert delivered.empty and len(quarantined) == 2


def test_refund_linked_and_positive():
    delivered, refunds, _, _ = run(row(), row(order_id="O1-R", status="REFUNDED", gmv="-40"))
    assert len(delivered) == 1
    assert (refunds.parent_order_id[0], refunds.refund_amount[0]) == ("O1", 40)


def test_unmatched_refund_and_test_order():
    delivered, refunds, quarantined, removed = run(
        row(order_id="O9-R", status="REFUNDED", gmv="-40"), row(order_id="O2", is_test="True"))
    assert delivered.empty and refunds.empty
    assert len(quarantined) == 1 and removed["test_order"] == 1


def test_unknown_city_fails():
    with pytest.raises(ValueError):
        normalise(pd.DataFrame([row(city="Pune")]))


RAW = ROOT / CFG["paths"]["raw"]


@pytest.mark.skipif(not (RAW / "orders.csv").exists(), reason="raw data absent")
def test_real_data_invariants():
    raw = load_raw(RAW)["orders"]
    delivered, refunds, quarantined, removed = clean_orders(raw)
    assert len(raw) == len(delivered) + len(refunds) + sum(removed.values())
    assert delivered.order_id.is_unique and refunds.parent_order_id.isin(delivered.order_id).all()
    assert delivered.city.nunique() == 4 and delivered.gmv.gt(0).all()


def small_warehouse():
    orders = [row(order_id="O1", customer_id="C1", created_at="2026-09-28 01:00:00"),
              row(order_id="O2", customer_id="C1", created_at="2026-09-28 02:00:00"),
              row(order_id="O3", customer_id="C2", created_at="2026-09-29 12:00:00"),
              row(order_id="O1-R", status="REFUNDED", gmv="-10")]
    delivered, refunds, _, _ = run(*orders)
    con = duckdb.connect()
    warehouse.build(con, {
        "fact_orders": delivered, "fact_refunds": pd.concat([refunds, refunds]),
        "dim_stores": pd.DataFrame({"store_id": ["S1", "S2"], "city": ["Mumbai"] * 2,
                                    "night_enabled": [True, True]}),
        "dim_experiment": pd.DataFrame({"customer_id": ["C1"], "experiment_group": ["control"]}),
        "dim_hourly_cost": pd.DataFrame({"hour": range(24), "rider_cost_per_order": [40.0] * 24}),
        "cost_params": pd.DataFrame([{"margin": 0.22, "packaging": 7.0, "night_cost": 100.0,
                                      "launch": pd.Timestamp(CFG["launch"])}]),
    })
    return con


def test_zero_order_nights_and_fixed_cost_reconcile():
    con = small_warehouse()  # 2 stores x 2 nights
    assert kpis(con).fixed_cost[0] == 400
    for dim in ("city", "store_id", "order_date", "week_start", "hour_band", "is_night"):
        assert kpis(con, [dim]).fixed_cost.sum() == 400


def test_subgroup_gets_only_allocated_cost():
    out = kpis(small_warehouse(), filters={"experiment_group": "control"})
    assert (out.orders[0], out.fixed_cost[0]) == (2, 100)


def test_refunds_do_not_multiply_orders():
    out = kpis(small_warehouse())
    assert (out.orders[0], out.gross_gmv[0], out.refunds[0]) == (3, 300, 20)


def test_formula_and_repeat_rate():
    out = kpis(small_warehouse(), filters={"is_night": True})
    assert out.net_revenue[0] == pytest.approx(2 * (0.22 * 100 + 15))
    assert out.cm_per_order[0] == pytest.approx((2 * (37 - 40 - 7) - 400) / 2)
    assert out.repeat_rate_pct[0] == 100


def test_empty_selection_and_allowlist():
    con = small_warehouse()
    assert pd.isna(kpis(con, filters={"city": []}).cm_per_order[0])
    with pytest.raises(ValueError):
        kpis(con, ["customer_id"])


def test_break_even():
    assert break_even_orders(2300, 10) == 230
    assert break_even_orders(2300, -1) is None


@pytest.mark.skipif(not (RAW / "orders.csv").exists(), reason="raw data absent")
def test_real_warehouse_reconciles():
    db = ROOT / CFG["paths"]["db"]
    if not db.exists():
        pytest.skip("run scripts/build.py first")
    with connect_readonly(str(db)) as con:
        total = kpis(con)
        assert total.orders[0] == con.execute("SELECT count(*) FROM fact_orders").fetchone()[0]
        ledger = con.execute("SELECT sum(fixed_cost) FROM fact_store_night").fetchone()[0]
        assert total.fixed_cost[0] == pytest.approx(ledger)


def test_sql_answers_match_independent_pandas():
    """Recompute from the raw CSVs, bypassing the SQL model."""
    db = ROOT / CFG["paths"]["db"]
    if not (db.exists() and (RAW / "orders.csv").exists()):
        pytest.skip("run scripts/build.py first")
    tables = load_raw(RAW)
    o, r, _, _ = clean_orders(tables["orders"])
    post = o[o.post_launch]
    night = post[post.is_night]
    groups = tables["experiment_assignment"]
    per_user = night.customer_id.value_counts()
    means = groups.assign(n=groups.customer_id.map(per_user).fillna(0)).groupby("experiment_group").n.mean()
    with connect_readonly(str(db)) as con:
        q = {i: answers.run(con, i) for i in range(1, 13)}
    assert q[1].iat[0, 0] == len(o)
    net = post.gmv.sum() - r[r.parent_order_id.isin(post.order_id)].refund_amount.sum()
    assert q[2].net_gmv_inr.sum() == pytest.approx(net, abs=0.1)
    assert q[3].iat[0, 0] == pytest.approx(100 * post.is_night.mean(), abs=0.01)
    assert q[8].iat[0, 0] == pytest.approx(100 * night.customer_id.value_counts().ge(2).mean(), abs=0.01)
    assert q[10].iat[0, 0] == len(tables["orders"]) - tables["orders"].order_id.nunique()
    got = q[12].set_index("experiment_group").night_orders_per_user
    assert got.to_dict() == pytest.approx(means.to_dict(), abs=1e-4)
    with connect_readonly(str(db)) as con:
        layer = kpis(con, ["is_night"], {"post_launch": True}).set_index("is_night").cm_per_order
    assert q[6].set_index("period").cm_per_order_inr["night"] == pytest.approx(layer[True], abs=0.01)


def test_download_extracts_nested_zip(tmp_path):
    source = tmp_path / "data.zip"
    with zipfile.ZipFile(source, "w") as z:
        for name in NEEDED:
            z.writestr(f"zippto/{name}", name)
    fetch_raw(source.as_uri(), tmp_path / "raw")
    assert (tmp_path / "raw" / "orders.csv").read_text() == "orders.csv"


def test_build_atomic_swap_allows_same_process_readonly(tmp_path, monkeypatch):
    """After scripts/build.py writes via temp file + swap, same-process read-only open must succeed."""
    import scripts.build as build_mod

    monkeypatch.setitem(build_mod.CFG["paths"], "db", str(tmp_path / "zippto.duckdb"))
    monkeypatch.setitem(build_mod.CFG["paths"], "outputs", str(tmp_path / "outputs"))
    build_db = tmp_path / "zippto.duckdb"
    if not (ROOT / CFG["paths"]["raw"] / "orders.csv").exists():
        pytest.skip("raw data absent")
    # Run atomic build end-to-end when raw data is present, then open read-only in the same process.
    build_mod.main()
    assert build_db.exists()
    assert not list(tmp_path.glob("*.tmp*"))
    with connect_readonly(str(build_db)) as con:
        assert con.execute("SELECT count(*) FROM fact_orders").fetchone()[0] == 316_981
