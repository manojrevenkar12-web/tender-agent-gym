import pytest

from tender.lab.sim import reduce
from tender.runtime.engine import Crash, Runtime


def _rt(durable):
    rt = Runtime(reduce, durable=durable)
    rt.append("T1", "started", {"id": "T1", "deadline": 100, "contract": 10})
    rt.append("T1", "rfq_sent", {"key": "k1", "carrier": "C1", "refs": ["L001"], "attempt": 0, "at": 1})
    return rt


def test_replay_rebuilds_the_same_state():
    rt = _rt(True)
    before = rt.state("T1")
    rt.crash()
    assert rt.state("T1") == before and rt.stats["replayed"] == 2


def test_crash_between_recording_and_sending_sends_once():
    rt = _rt(True)
    out = []
    rt.crash_next_send = True
    with pytest.raises(Crash):
        rt.send("T1", "k1", "rfq", {"key": "k1"}, out.append)
    assert out == []
    rt.crash()
    rt.recover(lambda wf, kind, data: out.append(data))
    assert len(out) == 1
    assert rt.send("T1", "k1", "rfq", {"key": "k1"}, out.append) is False and len(out) == 1


def test_without_durability_a_crash_loses_the_tender_and_resends():
    rt = _rt(False)
    out = []
    rt.send("T1", "k1", "rfq", {"key": "k1"}, out.append)
    rt.crash()
    assert rt.state("T1") is None
    rt.send("T1", "k1", "rfq", {"key": "k1"}, out.append)
    assert len(out) == 2
