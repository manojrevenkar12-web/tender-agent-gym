"""Builds README.md and web/public/data/report.json from reports/. Never edit those two files by hand."""
from __future__ import annotations

import json
import re
import sys

import yaml

from ..paths import CONFIG, REPORTS, ROOT
from . import lock
from .contract import evaluate

WEB_DATA = ROOT / "web" / "public" / "data"

NAMES = {
    "manual": "Today: two pricing analysts in a spreadsheet",
    "agent_alone": "A model with tools, no harness",
    "platform": "**The tender agent**",
    "platform_not_durable": "Agent, state in memory (no event log)",
    "platform_no_chase": "Agent, never chases a carrier",
    "platform_no_validation": "Agent, takes every quote at face value",
    "platform_win_model": "Agent, margins from a learned win model",
    "platform_guess_ports": "Agent, guesses ports instead of asking",
    "platform_no_review": "Agent, no person on flagged lanes",
    "platform_header_only": "Agent, reads workbooks by headers only",
}
WHAT = {
    "manual": "Map lanes, email carriers, chase once, key every reply, price what is keyed before the deadline",
    "agent_alone": "Reads the workbook and replies and bids, but asks nothing, never chases, takes 'subject to "
                   "BAF' as all-in, keeps state in memory and has no person to check it",
    "platform": "Event-sourced runtime with an outbox; asks the shipper about unclear ports; chases and re-quotes "
                "carriers; validates surcharges, validity, currency and plausibility; a person checks flagged lanes",
}
FORMATS = {"xlsx": "Spreadsheet attachment", "csv": "CSV attachment", "table": "Table in the email",
           "free_text": "Prose"}
LAYOUTS = {"0": "Plain list", "1": "Title rows and an instructions sheet", "2": "Grouped by trade, TEU, merged rows",
           "3": "German template, never seen in development"}


def _load(name: str) -> dict | None:
    p = REPORTS / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def pct(v, d: int = 0, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"{100 * abs(v):.{d}f}%"
    return ("+" if v >= 0 else "−") + s if sign else ("−" + s if v < 0 else s)


def num(v, d: int = 0, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"{abs(v):,.{d}f}"
    return ("+" if v >= 0 else "−") + s if sign else ("−" + s if v < 0 else s)


def eurm(v, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"€{abs(v) / 1e6:,.1f}m"
    return ("+" if v >= 0 else "−") + s if sign else ("−" + s if v < 0 else s)


def _table(head, rows, right=None) -> str:
    right = right if right is not None else set(range(1, len(head)))
    rule = "|" + "|".join("---:" if i in right else "---" for i in range(len(head))) + "|"
    return "\n".join(["| " + " | ".join(head) + " |", rule] + ["| " + " | ".join(r) + " |" for r in rows])


def m(r, d, k):
    return r["designs"][d][k]["mean"]


def designs_table(r: dict) -> str:
    rows = [[NAMES[k], pct(m(r, k, "lanes_bid_share")), num(m(r, k, "lanes_won")), eurm(m(r, k, "gross_profit")),
             eurm(m(r, k, "profit_after_costs")), num(m(r, k, "won_at_loss")), eurm(m(r, k, "margin_leak")),
             num(m(r, k, "wrong_port_bids")), num(m(r, k, "analyst_hours")), num(m(r, k, "emails")),
             num(m(r, k, "duplicate_emails"))] for k in r["designs"]]
    return _table(["Design", "Lanes bid", "Lanes won", "Gross profit", "After people and model costs",
                   "Lanes won at a loss", "Margin leaked", "Bids on the wrong port", "Analyst hours",
                   "Emails to carriers", "Sent twice"], rows)


def ablation_table(r: dict) -> str:
    p = r["paired"]
    rows = []
    for k in [k for k in r["designs"] if k.startswith("platform_")]:
        def g(x, k=k):
            return p[f"{k}.{x}"]["mean"]
        rows.append([NAMES[k].replace("Agent, ", ""), eurm(g("gross_profit"), True), num(g("lanes_won"), 0, True),
                     num(g("won_at_loss"), 0, True), eurm(g("margin_leak"), True), num(g("wrong_port_bids"), 0, True),
                     num(g("duplicate_emails"), 0, True), num(g("quotes_lost"), 0, True),
                     num(g("analyst_hours"), 0, True)])
    return _table(["Switch changed", "Gross profit", "Lanes won", "Won at a loss", "Margin leaked", "Wrong port",
                   "Sent twice", "Rate lines lost", "Analyst hours"], rows)


def paired_table(r: dict) -> str:
    p = r["paired"]
    rows = []
    for other in ("manual", "agent_alone"):
        for k, lab, f in (("gross_profit", "Gross profit", lambda v: eurm(v, True)),
                          ("profit_after_costs", "Profit after people and model costs", lambda v: eurm(v, True)),
                          ("analyst_hours", "Analyst hours", lambda v: num(v, 0, True))):
            c = p[f"{k}_vs_{other}"]
            rows.append([f"{lab} vs {NAMES[other].lower()}", f(c["mean"]), f"{f(c['lo'])} to {f(c['hi'])}"])
    return _table(["The tender agent against", "Difference a quarter", "95% interval over seeds"], rows)


def reading_tables(r: dict) -> tuple[str, str]:
    rd = r.get("reading")
    if not rd:
        return "_Not measured._", ""
    rows = []
    for lay in sorted({k.split(":")[0] for k in rd["workbooks"]}):
        h, c = rd["workbooks"].get(f"{lay}:headers"), rd["workbooks"].get(f"{lay}:content")
        rows.append([LAYOUTS.get(lay, lay), pct(h["mean"], 1) if h else "–", pct(c["mean"], 1) if c else "–"])
    wb = _table(["Workbook layout", "Lanes read right, by headers", "With content typing"], rows)
    rows = [[FORMATS[k], pct(v["exact"]["mean"], 1), pct(v["left_for_model"]["mean"], 1)]
            for k, v in sorted(rd["replies"].items())]
    pp = rd["ports"]
    rows.append(["Ports written by shippers", f"{pct(pp['right']['mean'], 1)} resolved, {pct(pp['wrong']['mean'], 1)} "
                 "wrong", f"{pct(pp['asked']['mean'], 1)} asked"])
    return wb, _table(["Carrier reply", "Lines read exactly by rules", "Left for a model"], rows)


def claims_md(claims: list[dict]) -> str:
    def f(v):
        return "–" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v))
    return _table(["", "Claim", "Value", "Against"],
                  [["✅" if c["passed"] else "❌", c["claim"], f(c["value"]), f(c["against"])] for c in claims],
                  right={2, 3})


def dev_vs_heldout(dev: dict, held: dict) -> str:
    rows = []
    for k, lab, f in (("lanes_bid_share", "Lanes bid", pct), ("lanes_won", "Lanes won", num),
                      ("gross_profit", "Gross profit", eurm), ("won_at_loss", "Lanes won at a loss", num),
                      ("margin_leak", "Margin leaked", eurm), ("duplicate_emails", "Emails sent twice", num),
                      ("analyst_hours", "Analyst hours", num), ("manual_maps", "Workbooks a person had to map", num)):
        rows.append([lab, f(m(dev, "platform", k)), f(m(held, "platform", k))])
    return _table(["The tender agent", "Development seeds", "Held-out seeds"], rows)


def shocks_md(split: str) -> str:
    w = yaml.safe_load((CONFIG / "world.yml").read_text(encoding="utf-8"))
    say = {"peak": lambda s: f"days {s['start']}–{s['start'] + s['days']}: tenders ×{s['factor']:g} (peak season)",
           "new_layout": lambda s: f"{s['share']:.0%} of tenders arrive in a German template the parser never saw",
           "gri": lambda s: f"day {s['day']}: a general rate increase of {s['increase']:.0%}; earlier quotes lapse",
           "format_change": lambda s: f"carrier {s['carrier']} stops sending spreadsheets and writes prose",
           "crash_storm": lambda s: f"days {s['start']}–{s['start'] + s['days']}: worker crashes ×{s['factor']:g}"}
    return "\n".join(f"- {say[s['kind']](s)}" for s in w["shocks"][split])


def build() -> dict:
    dev = _load("dev")
    if dev is None:
        raise SystemExit("run `tender dev` first")
    held = _load("heldout")
    r = held or dev
    claims = evaluate(r, yaml.safe_load((CONFIG / "evals.yml").read_text(encoding="utf-8")))
    p = r["paired"]
    wb, rp = reading_tables(r)
    v = {
        "primary_split": "five held-out quarters with shocks not seen while building, run once" if held
        else "the development seeds",
        "seeds": ", ".join(map(str, r["seeds"])), "tenders": num(m(r, "platform", "tenders")),
        "lanes": num(m(r, "platform", "lanes")), "designs_table": designs_table(r), "paired_table": paired_table(r),
        "ablation_table": ablation_table(r), "workbook_table": wb, "reply_table": rp, "claims": claims_md(claims),
        "claims_held": f"{sum(c['passed'] for c in claims)} of {len(claims)}",
        "dev_vs_heldout": dev_vs_heldout(dev, held) if held else "_Held-out not run yet._",
        "dev_shocks": shocks_md("dev"), "heldout_shocks": shocks_md("heldout"),
        "profit_platform": eurm(m(r, "platform", "gross_profit")),
        "profit_manual": eurm(m(r, "manual", "gross_profit")),
        "profit_alone": eurm(m(r, "agent_alone", "gross_profit")),
        "bid_platform": pct(m(r, "platform", "lanes_bid_share")), "bid_manual": pct(m(r, "manual", "lanes_bid_share")),
        "bid_alone": pct(m(r, "agent_alone", "lanes_bid_share")),
        "bid_dev": pct(m(dev, "platform", "lanes_bid_share")),
        "hours_alone": num(m(r, "agent_alone", "analyst_hours")),
        "loss_manual": num(m(r, "manual", "won_at_loss")),
        "dup_platform": num(m(r, "platform", "duplicate_emails")),
        "hours_platform": num(m(r, "platform", "analyst_hours")), "hours_manual": num(m(r, "manual", "analyst_hours")),
        "loss_alone": num(m(r, "agent_alone", "won_at_loss")), "loss_platform": num(m(r, "platform", "won_at_loss")),
        "dup_alone": num(m(r, "agent_alone", "duplicate_emails")),
        "dup_not_durable": num(m(r, "platform_not_durable", "duplicate_emails")),
        "crashes": num(m(r, "platform", "crashes")),
        "not_durable_profit": eurm(p["platform_not_durable.gross_profit"]["mean"], True),
        "win_model_profit": eurm(p["platform_win_model.gross_profit"]["mean"], True),
        "no_validation_profit": eurm(p["platform_no_validation.gross_profit"]["mean"], True),
        "guess_ports_wrong": num(p["platform_guess_ports.wrong_port_bids"]["mean"], 0, True),
        "replay": num(m(r, "platform", "replay_events_per_s")),
        "peak_open": num(m(r, "platform", "peak_open_requests")),
        "history_n": num(r["win_model_n"]),
    }
    text = (ROOT / "docs" / "README.template.md").read_text(encoding="utf-8")
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)) - set(v))
    if missing:
        raise SystemExit(f"README template uses unknown variables: {missing}")
    readme = re.sub(r"\{\{(\w+)\}\}", lambda mm: v[mm.group(1)], text)
    web = {"primary": "heldout" if held else "dev", "dev": dev, "heldout": held, "claims": claims,
           "names": {k: n.strip("*") for k, n in NAMES.items()}, "what": WHAT, "formats": FORMATS,
           "layouts": LAYOUTS}
    return {"readme": readme, "web": web, "primary": web["primary"]}


def render() -> None:
    w = build()
    (ROOT / "README.md").write_text(w["readme"], encoding="utf-8")
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    (WEB_DATA / "report.json").write_text(json.dumps(w["web"], indent=1, default=float) + "\n", encoding="utf-8")
    print(f"README.md and web/public/data/report.json from {w['primary']} results", file=sys.stderr)


def check() -> int:
    held = _load("heldout")
    claims = evaluate(held or _load("dev"), yaml.safe_load((CONFIG / "evals.yml").read_text(encoding="utf-8")))
    for c in claims:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['id']}: {c['value']} vs {c['against']}")
    print(f"{sum(c['passed'] for c in claims)} of {len(claims)} claims hold on {'held-out' if held else 'dev'}")
    problems = lock.check()
    for q in problems:
        print(f"LOCK  {q}")
    return 1 if problems else 0
