from tender.agent.winmodel import WinModel
from tender.gym.world import tenders
from tender.lab.sim import Analysts, Sim
from tender.lab.study import designs


def test_analysts_work_weekdays_in_office_hours():
    a = Analysts(1, (9, 17))
    assert a.book(4 * 24 + 16, 2) == 7 * 24 + 10   # Friday 16:00 + 2 h -> Monday 10:00


def _run(small, A, L, name, crashes=None):
    W = dict(small)
    if crashes is not None:
        W["runtime"] = {"crashes_per_day": crashes}
    ts = tenders(W, "dev", 3)
    return Sim(W, A, L, "dev", 3, designs(L)[name], ts, WinModel(W, 3)).run()


def test_durable_platform_never_sends_twice(small, A, L):
    out = _run(small, A, L, "platform", crashes=3.0)
    assert out["crashes"] > 0 and out["duplicate_emails"] == 0 and out["late_tenders"] == 0


def test_without_durability_crashes_resend_requests(small, A, L):
    assert _run(small, A, L, "platform_not_durable", crashes=3.0)["duplicate_emails"] > 0


def test_platform_bids_more_lanes_than_the_team_by_hand(small, A, L):
    p, m = _run(small, A, L, "platform"), _run(small, A, L, "manual")
    assert p["lanes_bid_share"] > m["lanes_bid_share"] and p["analyst_hours"] < m["analyst_hours"]
