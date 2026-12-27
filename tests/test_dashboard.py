import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import answers, ui  # noqa: E402
from src.clean import CFG, ROOT  # noqa: E402
from src.metrics import kpis  # noqa: E402
from src.warehouse import connect_readonly  # noqa: E402

pytestmark = pytest.mark.skipif(not (ROOT / CFG["paths"]["db"]).exists(), reason="run scripts/build.py first")


def app() -> AppTest:
    return AppTest.from_file(str(ROOT / "views" / "overview.py"), default_timeout=90).run()


def metrics(at: AppTest) -> dict:
    return {m.label: m.value for m in at.metric}


def test_overview_loads_and_night_filter_matches_sql():
    at = app()
    assert not at.exception
    at.multiselect(key="hour_band").set_value(["night"]).run()
    with connect_readonly(str(ROOT / CFG["paths"]["db"])) as con:
        cm = answers.run(con, 6).set_index("period").cm_per_order_inr["night"]
        repeat = answers.run(con, 8).iat[0, 0]
    assert metrics(at)["Margin per order"] == ui.inr(cm, 2)
    assert metrics(at)["Repeat rate"] == ui.pct(repeat)


def test_every_filter_and_drill_down_run():
    at = app()
    at.multiselect(key="city").set_value(["Mumbai"]).run()
    at.multiselect(key="group").set_value(["control"]).run()
    at.selectbox[0].set_value("Mumbai").run()
    at.selectbox[1].set_value(at.selectbox[1].options[1]).run()
    assert not at.exception
    at.button(key="reset_filters_btn").click().run()
    assert not at.exception
    assert at.multiselect(key="city").value == []
    assert at.multiselect(key="group").value == []


def view(name: str) -> AppTest:
    return AppTest.from_file(str(ROOT / "views" / f"{name}.py"), default_timeout=120).run()


@pytest.mark.parametrize(
    "name",
    [
        "economics",
        "experiment",
        "behaviour",
        "operations",
        "forecast",
        "data_quality",
        "business_questions",
        "ask",
        "cfo_memo",
        "methodology",
    ],
)
def test_view_loads(name):
    at = view(name)
    assert not at.exception and at.title


def test_app_shell_loads_without_exception():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
    assert not at.exception


def test_waterfall_sums_to_contribution():
    with connect_readonly(str(ROOT / CFG["paths"]["db"])) as con:
        row = kpis(con, filters={"post_launch": True, "is_night": True}).iloc[0]
    assert sum(ui.waterfall_steps(row).values()) == pytest.approx(row.full_cm)


def test_simulator_reports_unreachable_break_even():
    at = view("economics")
    at.number_input[2].set_value(-5.0).run()
    assert {m.label: m.value for m in at.metric}["Break-even orders per store-night"] == "Not reachable"


def test_ask_page_answers_in_fallback_mode(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    at = view("ask")
    at.chat_input[0].set_value("Refund rate by city at night").run()
    assert not at.exception and at.warning and at.dataframe
