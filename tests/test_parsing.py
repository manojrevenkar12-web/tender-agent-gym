import random

from tender.gym.carriers import reply
from tender.gym.world import Tender, draw_lanes, tenders, workbook
from tender.parse.locations import normalise
from tender.parse.replies import parse, parse_free_text
from tender.parse.workbook import parse as parse_workbook


def test_ports_by_code_alias_and_typo():
    assert normalise("NLRTM").code == "NLRTM"
    assert normalise("Antwerpen").code == "BEANR"
    m = normalise("Shnaghai")
    assert m.code == "CNSHA" and m.confidence > 0.6


def test_a_region_name_is_not_trusted():
    assert normalise("LA/LB").confidence < 0.85


def _tender(W, layout):
    r = random.Random(4)
    t = Tender("T1", "Helios Retail", 10, 200, 20, layout, draw_lanes(W, r, 30, "L"))
    t.workbook = workbook(t)
    return t


def test_every_known_layout_reads_exactly(W):
    for layout in (0, 1, 2):
        t = _tender(W, layout)
        p = parse_workbook(t.workbook, content_typing=False)
        truth = {ln.ref: ln for ln in t.lanes}
        assert p.ok and len(p.lanes) == len(t.lanes)
        for pl in p.lanes:
            ln = truth[pl.ref]
            assert (pl.equipment, pl.reefer, pl.volume) == (ln.equipment, ln.reefer, ln.volume)


def test_unseen_german_template_needs_content_typing(W):
    t = _tender(W, 3)
    assert not parse_workbook(t.workbook, content_typing=False).ok
    p = parse_workbook(t.workbook, content_typing=True)
    assert p.ok and p.unit == "TEU" and len(p.lanes) == len(t.lanes)
    assert {pl.ref: pl.volume for pl in p.lanes} == {ln.ref: ln.volume for ln in t.lanes}


def test_structured_replies_match_carrier_truth(W):
    t = tenders(W, "dev", 2)[0]
    seen = set()
    for c in W["carriers"]:
        msg = reply(W, 2, "dev", c, t.id, t.lanes, t.arrival_h, 0)
        if msg is None or msg["format"] == "free_text":
            continue
        seen.add(msg["format"])
        lines, unread = parse(msg)
        by_ref = {x.ref: x for x in lines}
        fx = W["usd_eur"] if msg["currency"] == "USD" else 1
        for q in msg["truth"]:
            x = by_ref[q["ref"]]
            assert abs(x.base * fx - q["base_eur"]) < 1 and x.valid_until_day == q["valid_until_day"]
            assert (x.baf is None) == q["base_only"]
    assert seen


def test_amounts_in_words_are_left_for_a_model():
    lines, unread = parse_free_text("Hi,\n\nL001: two thousand 100 EUR ocean freight subject to BAF, valid until "
                                    "2027-03-01. L002: EUR 1,200 plus BAF EUR 240, validity 2027-03-01.\n\nBye")
    assert [x.ref for x in lines] == ["L002"] and lines[0].baf == 240 and len(unread) == 1
