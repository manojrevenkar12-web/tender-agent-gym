import base64
import random

from fastapi.testclient import TestClient

from tender.gym.world import Tender, draw_lanes, workbook
from tender.service.app import app


def test_tender_upload_returns_lanes_and_questions(W):
    t = Tender("T9", "Helios Retail", 0, 100, 20, 3, draw_lanes(W, random.Random(2), 20, "L"))
    t.workbook = workbook(t)
    r = TestClient(app).post("/v1/tenders/parse", files={"file": ("t.xlsx", t.workbook)}).json()
    assert r["ok"] and r["unit"] == "TEU" and len(r["lanes"]) == len(t.lanes)


def test_reply_parse_and_validation():
    c = TestClient(app)
    r = c.post("/v1/replies/parse", json={"format": "table", "text": "L001 | CNSHA | NLRTM | 40HC | EUR 2,100 | "
                                                                     "subject to BAF | valid 2027-03-01"}).json()
    assert r["lines"][0]["base"] == 2100 and r["lines"][0]["baf"] is None
    assert c.post("/v1/replies/parse", json={"format": "csv"}).status_code == 422
    assert c.post("/v1/tenders/parse", files={"file": ("x.xlsx", base64.b64decode("eA=="))}).status_code == 422
