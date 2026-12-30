"""The GambitDrive web app: turn text or a file into chess games, and back.

Run it with:

    uvicorn gambitdrive.web.app:app

Data travels as base64 inside JSON, so the server needs no multipart parser.
"""

from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..core import decode, encode
from ..errors import CorruptDataError
from ..filetype import TEXT, detect
from ..pgn import read_pgn
from ..replay import replay

# The whole file is one number, so encoding time grows with the square of its
# size: on a laptop about 6 seconds for 64 KB and 1 minute for 256 KB. 64 KB
# keeps a request short. Set GAMBITDRIVE_MAX_BYTES to change it. The command
# line tool has no limit.
MAX_FILE_BYTES = int(os.environ.get("GAMBITDRIVE_MAX_BYTES", 64 * 1024))
# A PGN is about 10 characters per byte of data; leave headroom.
MAX_PGN_CHARS = MAX_FILE_BYTES * 16 + 1_000_000
PREVIEW_BYTES = 2000
# One game is at most a few hundred moves; the board viewer asks for one at a time.
MAX_REPLAY_CHARS = 200_000

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="GambitDrive", docs_url=None, redoc_url=None)


class EncodeRequest(BaseModel):
    data_b64: str


class PgnRequest(BaseModel):
    pgn: str


def _size_label(n: int) -> str:
    return f"{n / (1024 * 1024):g} MB" if n >= 1024 * 1024 else f"{n / 1024:g} KB"


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/config")
def api_config() -> dict:
    return {"max_file_bytes": MAX_FILE_BYTES, "max_file_label": _size_label(MAX_FILE_BYTES)}


@app.post("/api/encode")
def api_encode(req: EncodeRequest) -> dict:
    try:
        data = base64.b64decode(req.data_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "data_b64 is not valid base64") from None
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(
            413,
            f"files can be up to {_size_label(MAX_FILE_BYTES)} here; "
            "use the gambitdrive command line tool for larger files",
        )

    try:
        result = encode(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    s = result.stats
    return {
        "pgn": result.pgn,
        "stats": {
            "input_bytes": len(data),
            "moves": s.plies,
            "games": s.games,
            "bits_per_move": round(s.bits_per_ply, 3),
            "bits_stored": round(s.bits_stored, 1),
            "bits_power_of_two": s.bits_power_of_two,
            "gain_over_power_of_two": round(s.gain_over_power_of_two, 4),
        },
    }


@app.post("/api/decode")
def api_decode(req: PgnRequest) -> dict:
    if len(req.pgn) > MAX_PGN_CHARS:
        raise HTTPException(413, f"the PGN is larger than a {_size_label(MAX_FILE_BYTES)} file produces")
    try:
        data = decode(req.pgn)
    except CorruptDataError as exc:
        raise HTTPException(422, str(exc)) from None

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    kind = detect(data)
    return {
        # "text": plain text, "file": a recognised file type, "unknown": neither,
        # which is what a game played online usually decodes to.
        "kind": "text" if kind == TEXT else "file" if kind.known else "unknown",
        "type": kind.label,
        # The games hold no file name, so the download is named from the type.
        "name": "message.txt" if kind == TEXT else f"decoded.{kind.extension}",
        "size": len(data),
        "text": text,
        # Any legal game decodes, so the bytes are often not valid text. The
        # preview shows them anyway, with unreadable bytes replaced.
        "preview": data[:PREVIEW_BYTES].decode("utf-8", errors="replace"),
        "data_b64": base64.b64encode(data).decode("ascii"),
    }


@app.post("/api/replay")
def api_replay(req: PgnRequest) -> dict:
    """Every position of the given game(s), for the board viewer.

    The page sends one game at a time, so a file with thousands of games never
    has to be replayed all at once.
    """
    if len(req.pgn) > MAX_REPLAY_CHARS:
        raise HTTPException(413, "send one game at a time")
    try:
        return {"games": replay(read_pgn(req.pgn))}
    except CorruptDataError as exc:
        raise HTTPException(422, str(exc)) from None
