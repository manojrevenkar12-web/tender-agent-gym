"""HTTP surface of the agent's readers: a tender workbook in, lanes out; a carrier reply in, rate lines out."""
from __future__ import annotations

import base64
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from ..config import agent
from ..parse.locations import normalise
from ..parse.replies import parse as parse_reply
from ..parse.workbook import parse as parse_workbook

app = FastAPI(title="tender-agent-gym", version="0.1.0")


@app.get("/v1/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/v1/tenders/parse")
async def parse_tender(file: Annotated[UploadFile, File()]) -> dict:
    data = await file.read()
    try:
        p = parse_workbook(data)
    except Exception as e:  # noqa: BLE001 - anything openpyxl cannot open is the caller's problem
        raise HTTPException(422, f"not a readable .xlsx workbook: {e}") from e
    threshold = agent()["location_confidence"]
    lanes, questions = [], []
    for pl in p.lanes:
        o, d = normalise(pl.origin_text), normalise(pl.dest_text)
        lane = {"ref": pl.ref, "origin": o.code, "dest": d.code, "equipment": pl.equipment, "reefer": pl.reefer,
                "volume_feu": pl.volume, "confidence": min(o.confidence, d.confidence)}
        lanes.append(lane)
        if lane["confidence"] < threshold:
            questions.append({"ref": pl.ref, "written": [pl.origin_text, pl.dest_text],
                              "candidates": [list(o.candidates[:2]), list(d.candidates[:2])]})
    return {"ok": p.ok, "sheet": p.sheet, "header_row": p.header_row, "columns": p.columns,
            "found_by_content": p.by_content, "unit": p.unit, "issues": p.issues, "lanes": lanes,
            "questions_for_shipper": questions}


class Reply(BaseModel):
    format: Literal["xlsx", "csv", "table", "free_text"]
    text: str = ""
    attachment_base64: str | None = None


@app.post("/v1/replies/parse")
def parse_carrier_reply(r: Reply) -> dict:
    att = base64.b64decode(r.attachment_base64) if r.attachment_base64 else None
    if r.format in ("xlsx", "csv") and att is None:
        raise HTTPException(422, f"{r.format} replies need attachment_base64")
    lines, unread = parse_reply({"format": r.format, "text": r.text, "attachment": att})
    return {"lines": [vars(x) for x in lines], "unread": unread}
