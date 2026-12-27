"""Create docs/report.pdf, docs/cfo_memo.pdf and README findings: python scripts/report.py"""
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import duckdb
import pandas as pd
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import answers, customers, experiment, forecast  # noqa: E402
from src.clean import CFG, ROOT  # noqa: E402
from src.metrics import break_even_orders, kpis  # noqa: E402

NAVY, TEAL = colors.HexColor("#14213D"), colors.HexColor("#0F766E")
STYLES = getSampleStyleSheet()
for _name in ("Title", "Heading1", "Heading2"):
    STYLES[_name].textColor = NAVY
    if _name != "Title":
        STYLES[_name].keepWithNext = True
BODY, SMALL = STYLES["BodyText"], STYLES["Code"]
SMALL.fontSize, SMALL.leading, SMALL.leftIndent = 7, 8.5, 0
SINCE = {"post_launch": True}
NIGHT = {"post_launch": True, "is_night": True}
KEEP, CLOSE = "Keep", "Close"


def p(text: str, style=BODY) -> Paragraph:
    return Paragraph(text, style)


def table(frame: pd.DataFrame, digits: int = 2, width: float = 515) -> Table:
    cell = STYLES["BodyText"].clone("cell", fontSize=7.5, leading=9)
    head = cell.clone("head", textColor=colors.white, fontName="Helvetica-Bold")

    def text(v) -> str:
        if isinstance(v, float):
            return "-" if pd.isna(v) else f"{v:,.0f}" if v.is_integer() else f"{v:,.{digits}f}"
        return escape(str(v))

    rows = [[Paragraph(str(c).replace("_", " "), head) for c in frame.columns]]
    rows += [[Paragraph(text(v), cell) for v in r] for r in frame.astype(object).itertuples(index=False)]
    cols = list(frame.columns)
    if len(cols) >= 6 and cols[0] == "metric":
        unit_w = width / (len(cols) + 0.8)
        col_widths = [unit_w * 1.8] + [unit_w] * (len(cols) - 1)
    else:
        col_widths = [width / len(cols)] * len(cols)
    out = Table(rows, colWidths=col_widths, repeatRows=1)
    out.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1"))]))
    return out


def bars(title: str, labels: list, values: list) -> Drawing:
    d = Drawing(515, 190)
    d.add(String(0, 178, title, fontSize=9, fillColor=NAVY))
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 40, 30, 465, 135
    chart.data = [values]
    chart.categoryAxis.categoryNames = [str(x) for x in labels]
    chart.categoryAxis.labelAxisMode = "low"
    chart.valueAxis.valueMin = min(0, min(values) * 1.15)
    chart.valueAxis.valueMax = max(0, max(values) * 1.15)
    chart.bars[0].fillColor = TEAL
    d.add(chart)
    return d


def evidence(con: duckdb.DuckDBPyConnection) -> dict:
    """Every number used in the memo, report and README."""
    cost = con.execute("SELECT max(night_cost) FROM cost_params").fetchone()[0]
    nights = con.execute("SELECT count(DISTINCT order_date) FROM fact_store_night").fetchone()[0]
    stores = kpis(con, ["city", "store_id"], NIGHT)
    paid = kpis(con, ["store_id"], {**NIGHT, "experiment_group": "control"}).set_index("store_id")
    stores["orders_per_night"] = stores.orders / nights
    stores["break_even_paid"] = stores.store_id.map(
        paid.variable_cm_per_order.map(lambda v: break_even_orders(cost, v)))
    stores["covers_now"] = stores.full_cm >= 0
    stores["covers_paid"] = stores.orders_per_night >= stores.break_even_paid
    lift = experiment.run(con)
    outcomes = pd.DataFrame(lift[0]["outcomes"]).set_index("metric")
    drop = outcomes.lift_pct["night_orders_per_user"] / (100 + outcomes.lift_pct["night_orders_per_user"])
    stores["covers_paid_less_demand"] = stores.orders_per_night * (1 - drop) >= stores.break_even_paid
    by_city = stores.groupby("city")[["covers_now", "covers_paid", "covers_paid_less_demand"]].mean()
    decision = {c: KEEP if r.covers_paid_less_demand > 0.5 else "Test" if r.covers_paid > 0.5 else CLOSE
                for c, r in by_city.iterrows()}
    people = customers.behaviour_table(con)
    return {"night": kpis(con, filters=NIGHT).iloc[0],
            "day": kpis(con, filters={**SINCE, "is_night": False}).iloc[0],
            "cities": kpis(con, ["city"], NIGHT), "stores": stores, "decision": decision, "demand_drop": drop,
            "experiment": lift[0], "weekly": lift[1], "outcomes": outcomes, "people": people,
            "segments": customers.segments(people), "spill": customers.randomised_spillover(people),
            "forecast": forecast.run(con)}


def names(e: dict, action: str) -> str:
    return " and ".join(c for c, a in e["decision"].items() if a == action)


def headline(e: dict) -> str:
    parts = ["end free night delivery"]
    for action, verb in [(KEEP, "keep night operations in"), ("Test", "run a time-limited paid-fee test in"),
                         (CLOSE, "close night operations in")]:
        if names(e, action):
            parts.append(f"{verb} {names(e, action)}")
    return "Restructure: " + "; ".join(parts) + "."


def findings(e: dict) -> list[str]:
    night, day, o, s = e["night"], e["day"], e["outcomes"], e["stores"]
    return [
        f"<b>Nights lose money after store cost.</b> INR {night.cm_per_order:,.2f} per night order against "
        f"INR {day.cm_per_order:,.2f} by day, a total of INR {night.full_cm:,.0f} since launch. "
        f"{int(s.covers_now.sum())} of {len(s)} night stores cover their cost.",
        f"<b>Free delivery buys orders at a loss.</b> Night orders per user rose "
        f"{o.lift_pct['night_orders_per_user']:.1f}%, but night margin per user before store cost fell by INR "
        f"{-o['diff']['night_cm_per_user']:,.2f}. The weekly lift faded from {e['weekly'].lift_pct.iat[0]:.1f}% "
        f"to {abs(round(e['weekly'].lift_pct.iat[-1], 1)):.1f}%.",
        f"<b>The fee changes which stores can work.</b> At paid-fee margin, {int(s.covers_paid.sum())} of {len(s)} "
        f"stores cover cost if demand holds, and {int(s.covers_paid_less_demand.sum())} if demand falls "
        f"{100 * e['demand_drop']:.0f}% (the whole experimental lift).",
    ]


def risks(e: dict) -> list[str]:
    closing = [c for c, a in e["decision"].items() if a == CLOSE]
    home = e["cities"].set_index("city")
    lost = int(home.orders.reindex(closing).sum())
    night_only = int(e["segments"].set_index("segment").customers.get("night_only", 0))
    spill = e["spill"][0]
    return [
        "The experiment tested free delivery, not the existence of night delivery. It cannot show what closing does.",
        "Paid-fee store results use control-group margin and two demand assumptions; neither has been tested "
        "after withdrawing an offer people have had.",
        f"Closing puts {lost:,} night orders (since launch) at risk. Across all cities, {night_only:,} customers "
        "ordered only at night.",
        f"Free delivery showed no clear daytime spillover ({spill['diff']:+.2f} day orders per user, 95% interval "
        f"{spill['ci_low']:.2f} to {spill['ci_high']:.2f}). Eight weeks cannot show long-term habit or seasonality.",
    ]


def actions(e: dict) -> list[str]:
    out = ["Restore the night delivery fee, keeping a holdout group to measure the change in demand."]
    if names(e, CLOSE):
        out.append(f"Wind down night operations in {names(e, CLOSE)}, and track whether those customers shift "
                   "to daytime orders.")
    if names(e, "Test"):
        out.append(f"In {names(e, 'Test')}, continue for 4 weeks and close any store still below break-even.")
    out.append("Review store-level orders per night against break-even every week.")
    return out


def build_pdf(path: Path, story: list, margin: int = 40) -> None:
    def number(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(A4[0] - margin, 20, str(doc.page))

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin,
                      bottomMargin=margin).build(story, onFirstPage=number, onLaterPages=number)


def memo(e: dict) -> list:
    story = [p("Zippto night delivery: CFO memo", STYLES["Title"]), p("Decision", STYLES["Heading2"]),
             p(f"<b>{headline(e)}</b>"), p("Evidence", STYLES["Heading2"])]
    story += [p(f"{i}. {t}") for i, t in enumerate(findings(e), 1)]
    story += [p("Risks and uncertainty", STYLES["Heading2"]), *[p(f"• {t}") for t in risks(e)]]
    story += [p("Next actions", STYLES["Heading2"]), *[p(f"• {t}") for t in actions(e)]]
    return story


def _pdf_safe(text: str) -> str:
    """Replace Markdown markers and Unicode glyphs missing in ReportLab Helvetica."""
    return (
        text.replace("`", "")
        .replace("**", "")
        .replace("₹", "INR ")
        .replace("−", "-")
        .replace("→", "->")
    )


def ai_log() -> list:
    out = []
    compact = BODY.clone("ai_body", fontSize=8.0, leading=10.0, spaceAfter=1.8)
    sub_h = STYLES["Heading2"].clone("ai_sub", fontSize=9.5, leading=11.5, spaceBefore=5, spaceAfter=1.5)
    for line in (ROOT / "docs" / "AI_USAGE_LOG.md").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith(("# ", "|---", "| Stage")):
            continue
        if line.startswith("## "):
            out.append(p(escape(_pdf_safe(line[3:])), sub_h))
        elif line.startswith("|"):
            cells = [_pdf_safe(c.strip()) for c in line.strip("|").split("|")]
            out.append(p(escape("Stage " + " — ".join(cells)), compact))
        else:
            out.append(p(escape(_pdf_safe(line.lstrip("- "))), compact))
    path = ROOT / CFG["paths"]["outputs"] / "ai_evaluation.json"
    if path.exists():
        r = json.loads(path.read_text())
        out.append(p(f"Live evaluation of {r['model']}: {r['correct']} of {r['scored']} cases correct, "
                     f"{r['api_errors']} API errors.", compact))
    else:
        out.append(p("The live Gemini mode of the assistant has not been evaluated.", compact))
    return out


def utc_boundary_impact(con: duckdb.DuckDBPyConnection) -> tuple[int, int, int, int]:
    """Count (delivered, raw) UTC rows that flip night/day or pre/post launch after +05:30."""
    del_nd, del_launch = con.execute("""
        SELECT
          sum(((hour(created_at - INTERVAL 330 MINUTE) < 4) <> (hour(created_at) < 4))::INT),
          sum(((created_at - INTERVAL 330 MINUTE >= p.launch) <> (created_at >= p.launch))::INT)
        FROM fact_orders, cost_params p WHERE source_system = 'legacy_pos'
    """).fetchone()
    raw_nd, raw_launch = con.execute("""
        SELECT
          sum(((hour(replace(created_at, 'Z', '')::TIMESTAMP) < 4)
               <> (hour(replace(created_at, 'Z', '')::TIMESTAMP + INTERVAL 330 MINUTE) < 4))::INT),
          sum(((replace(created_at, 'Z', '')::TIMESTAMP >= p.launch)
               <> (replace(created_at, 'Z', '')::TIMESTAMP + INTERVAL 330 MINUTE >= p.launch))::INT)
        FROM raw_orders, cost_params p WHERE created_at LIKE '%Z'
    """).fetchone()
    return int(del_nd or 0), int(del_launch or 0), int(raw_nd or 0), int(raw_launch or 0)


def city_matrix(con: duckdb.DuckDBPyConnection, e: dict) -> pd.DataFrame:
    night_c = kpis(con, ["city"], NIGHT).set_index("city")
    drop_pct = round(e["demand_drop"] * 100)
    rows = []
    for city in sorted(e["decision"]):
        sub = e["stores"][e["stores"].city == city]
        nc = night_c.loc[city]
        rows.append({
            "city": city,
            "night_orders": int(nc.orders),
            "cm_per_order": round(float(nc.cm_per_order), 2),
            "repeat_pct": round(float(nc.repeat_rate_pct), 1),
            "on_time_pct": round(float(nc.on_time_pct), 1),
            f"stores (now/paid/-{drop_pct}%)": (
                f"{int(sub.covers_now.sum())}/{len(sub)} · "
                f"{int(sub.covers_paid.sum())}/{len(sub)} · "
                f"{int(sub.covers_paid_less_demand.sum())}/{len(sub)}"
            ),
            "action": e["decision"][city],
        })
    return pd.DataFrame(rows).sort_values("cm_per_order", ascending=False)


def report(con: duckdb.DuckDBPyConnection, e: dict) -> list:
    h1, h2 = STYLES["Heading1"], STYLES["Heading2"]
    quality = json.loads((ROOT / CFG["paths"]["outputs"] / "data_quality.json").read_text())
    del_nd, del_launch, raw_nd, raw_launch = utc_boundary_impact(con)
    links = [f"{k.title()}: {escape(v)}" for k, v in CFG["links"].items() if v]
    s = [p("Zippto Night Owl: profitability and growth", STYLES["Title"]), *[p(x) for x in links],
         p("1. Executive summary", h1), p(f"<b>{headline(e)}</b>"), *[p(x) for x in findings(e)],
         p("2. Business context", h1),
         p("Zippto began midnight-to-4 AM delivery in four cities on 28 September 2026 and waived the night "
           "delivery fee for a random half of users. Finance holds that nights burn cash; Growth holds that they "
           "build a habit. The data covers 16 weeks, eight before and eight after launch."),
         p("3. Data quality", h1),
         table(pd.DataFrame(quality["issues"])[["issue", "raw_rows", "rule", "removed", "modified", "status"]]),
         p(f"Timezone boundary impact: converting UTC legacy_pos timestamps (+05:30) flips <b>{del_nd:,}</b> "
           f"delivered orders between night and day and shifts <b>{del_launch:,}</b> delivered orders across the "
           f"28 September 2026 launch cutoff ({raw_nd:,} / {raw_launch:,} across all 102,224 raw UTC rows)."),
         Spacer(1, 8), p("Reconciliation", h2),
         table(pd.DataFrame(quality["reconciliation"].items(), columns=["step", "rows"]), width=300),
         Spacer(1, 8), p("Integrity checks (rows failing)", h2),
         table(pd.DataFrame(quality["checks"].items(), columns=["check", "rows"]), width=300),
         p("4. Metric definitions", h1)]
    s += [p(f"• {x}") for x in [
        "Night is 00:00 to 04:00 IST. Since launch is from 28 September 2026 00:00 IST.",
        "Net GMV is GMV minus refunds, with each refund attributed to its original order.",
        "Margin = 22% of (GMV - discount) + delivery fee - rider cost by IST hour - INR 7 packaging - night store "
        "cost (INR 2,300 per enabled store per night, including any night without orders).",
        "Refunds are not deducted from margin, following the cost sheet. A sensitivity deducting them is shown.",
        "The experiment is analysed by intention-to-treat over every assigned customer."]]
    s += [PageBreak(), p("5. The 12 business questions", h1)]
    for i, (question, unit, definition) in enumerate(answers.QUESTIONS, 1):
        s += [p(f"Q{i}. {question}", h2), table(answers.run(con, i), width=400),
              p(f"{definition}. Unit: {unit}."),
              Preformatted((ROOT / f"sql/questions/q{i:02d}.sql").read_text(), SMALL)]
    s += [p("The queries read the model defined in sql/model.sql.")]
    cities, grid = e["cities"], kpis(con, ["city", "hour_band"], SINCE)
    s += [PageBreak(), p("6. Unit economics", h1),
          p(f"Night orders earn INR {e['night'].variable_cm_per_order:,.2f} before store cost and INR "
            f"{e['night'].cm_per_order:,.2f} after it. Deducting refunded value as well gives INR "
            f"{e['night'].refund_adjusted_cm_per_order:,.2f}."),
          table(cities[["city", "orders", "aov", "variable_cm_per_order", "cm_per_order", "full_cm"]]),
          bars("Night margin per order after store cost (INR)", list(cities.city), list(cities.cm_per_order)),
          p("Margin per order by hour band and city (INR)", h2),
          table(grid.pivot(index="city", columns="hour_band", values="cm_per_order")
                [list(CFG["hour_bands"])].reset_index()),
          p("Night stores against break-even", h2),
          table(e["stores"].sort_values("full_cm", ascending=False)[
              ["city", "store_id", "orders_per_night", "break_even_paid", "full_cm", "covers_now",
               "covers_paid", "covers_paid_less_demand"]], 1)]
    x, check = e["experiment"], e["experiment"]["randomisation"]
    effects = e["outcomes"].reset_index()[["metric", "treatment", "control", "diff", "ci_low", "ci_high", "p",
                                           "p_holm"]]
    s += [p("7. Experiment: free night delivery", h1),
          p(f"{check['treatment_n']:,} free-delivery and {check['control_n']:,} control users; sample ratio test "
            f"p = {check['srm_p']:.2f}; largest standardised mean difference {check['max_abs_smd']:.3f}."),
          table(pd.DataFrame(check["balance"]), 3), Spacer(1, 8),
          p("Welch tests for per-user means, a two-proportion z-test for conversion and a customer bootstrap for "
            "per-order ratios. Holm correction covers the secondary outcomes. p values are shown to 4 places."),
          table(effects.assign(p=effects.p.map("{:.4f}".format),
                               p_holm=effects.p_holm.map(lambda v: "-" if pd.isna(v) else f"{v:.4f}")), 2),
          bars("Lift in night orders per user by week since launch (%)", list(e["weekly"].week),
               list(e["weekly"].lift_pct)),
          p(f"Novelty: the per-customer weekly slope differs between groups (p = {x['novelty']['p']:.2g}).")]
    cohorts = customers.cohorts(con)
    s += [p("8. Customer behaviour and daytime spillover", h1), table(e["segments"]), Spacer(1, 8),
          p("Night users against others (association only)", h2),
          table(pd.DataFrame(customers.night_vs_other(e["people"])), 3),
          p("Randomised effect of the offer on daytime behaviour", h2),
          table(pd.DataFrame(e["spill"])[["metric", "diff", "ci_low", "ci_high", "p"]], 3),
          p("Repeat night ordering after the first night order", h2),
          table(cohorts.assign(cohort_week=cohorts.cohort_week.astype(str).str[:10]), 1)]
    f = e["forecast"]
    weeks = f["forecast_weekly"].query("city == 'All cities'")
    totals = f["scenarios"].groupby("scenario", sort=False)[["orders", "contribution"]].sum().reset_index()
    s += [p("9. Night demand forecast", h1),
          p("Three rolling-origin folds with a 14-day test window; the history is too short to test 28 days."),
          table(f["model_comparison"]), Spacer(1, 8), table(weeks[["week", "orders", "low", "high"]], 0),
          p("28-day scenarios, all cities", h2), table(totals, 0),
          p("Intervals are approximate 80% ranges that assume independent daily errors."),
          p("10. Recommendation", h1), p(f"<b>{headline(e)}</b>"), *[p(f"• {t}") for t in actions(e)],
          p("City operating decision matrix", h2), table(city_matrix(con, e), 2), Spacer(1, 6),
          p("A city is kept if most of its stores cover cost at the paid fee even after losing the experimental "
            "lift, tested if they do so only when demand holds, and closed otherwise."),
          p("11. AI judgment", h1), *ai_log(),
          p("12. Limitations", h1), *[p(f"• {t}") for t in risks(e)],
          p("• Customer acquisition, long-term retention and staff or lease commitments are not in the data.")]
    return s


def update_readme(e: dict) -> None:
    path = ROOT / "README.md"
    lines = "\n".join("- " + re.sub(r"</?b>", "**", t) for t in findings(e))
    block = f"<!-- findings -->\n**{headline(e)}**\n\n{lines}\n<!-- /findings -->"
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r"<!-- findings -->.*<!-- /findings -->", lambda _: block, text, flags=re.S),
                    encoding="utf-8")


def main() -> None:
    with duckdb.connect(str(ROOT / CFG["paths"]["db"]), read_only=True) as con:
        e = evidence(con)
        build_pdf(ROOT / "docs" / "cfo_memo.pdf", memo(e))
        build_pdf(ROOT / "docs" / "report.pdf", report(con, e))
    update_readme(e)
    print(headline(e))


if __name__ == "__main__":
    main()
