import base64
import os

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from gambitdrive.web.app import MAX_FILE_BYTES, MAX_REPLAY_CHARS, app  # noqa: E402

client = TestClient(app)


def b64(data):
    return base64.b64encode(data).decode()


def test_index_page_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "GambitDrive" in response.text


def test_text_round_trip():
    encoded = client.post("/api/encode", json={"data_b64": b64(b"hello recruiter")})
    assert encoded.status_code == 200
    body = encoded.json()
    assert body["stats"]["moves"] > 0
    assert body["stats"]["bits_stored"] > body["stats"]["bits_power_of_two"]

    decoded = client.post("/api/decode", json={"pgn": body["pgn"]})
    assert decoded.status_code == 200
    out = decoded.json()
    assert out["text"] == "hello recruiter"
    assert (out["kind"], out["name"]) == ("text", "message.txt")


def test_binary_file_round_trip():
    data = b"\xff\xfe" + os.urandom(1000)   # not text, and no known file type
    pgn = client.post("/api/encode", json={"data_b64": b64(data)}).json()["pgn"]
    body = client.post("/api/decode", json={"pgn": pgn}).json()
    assert (body["kind"], body["type"], body["name"]) == ("unknown", "", "decoded.bin")
    assert base64.b64decode(body["data_b64"]) == data


def test_a_recognised_file_is_named_from_its_type():
    data = b"\x89PNG\r\n\x1a\n" + os.urandom(200)
    pgn = client.post("/api/encode", json={"data_b64": b64(data)}).json()["pgn"]
    body = client.post("/api/decode", json={"pgn": pgn}).json()
    assert (body["kind"], body["type"], body["name"]) == ("file", "PNG image", "decoded.png")


def test_upload_limit():
    response = client.post("/api/encode", json={"data_b64": b64(b"x" * (MAX_FILE_BYTES + 1))})
    assert response.status_code == 413
    assert "command line" in response.json()["detail"]


def test_config_reports_the_limit():
    body = client.get("/api/config").json()
    assert body["max_file_bytes"] == MAX_FILE_BYTES
    assert body["max_file_label"] == "64 KB"


def test_replay_takes_one_game_at_a_time():
    response = client.post("/api/replay", json={"pgn": "1. e4 " * (MAX_REPLAY_CHARS // 6 + 1)})
    assert response.status_code == 413


def test_a_file_at_the_limit_round_trips():
    data = os.urandom(MAX_FILE_BYTES)
    pgn = client.post("/api/encode", json={"data_b64": b64(data)}).json()["pgn"]
    body = client.post("/api/decode", json={"pgn": pgn}).json()
    assert base64.b64decode(body["data_b64"]) == data


def test_bad_base64():
    assert client.post("/api/encode", json={"data_b64": "not base64!"}).status_code == 400


def test_ordinary_game_decodes_with_a_preview():
    response = client.post("/api/decode", json={"pgn": "1. e4 e5 2. Nf3 Nc6 *"})
    assert response.status_code == 200
    body = response.json()
    assert body["size"] > 0 and isinstance(body["preview"], str)


def test_illegal_game_is_rejected():
    assert client.post("/api/decode", json={"pgn": "1. e4 e5 2. Ke4 *"}).status_code == 422


def test_replay_matches_what_the_decoder_reads():
    pgn = client.post("/api/encode", json={"data_b64": b64(os.urandom(600))}).json()["pgn"]
    body = client.post("/api/replay", json={"pgn": pgn})
    assert body.status_code == 200
    games = body.json()["games"]
    assert len(games) > 1
    for game in games:
        assert game["start"] == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
        for ply in game["plies"]:
            assert 1 <= ply["choice"] <= ply["choices"]
            assert ply["board"] and ply["san"] and len(ply["uci"]) in (4, 5)
        assert game["end_choices"] >= 1


def test_replay_rejects_garbage():
    assert client.post("/api/replay", json={"pgn": "not chess"}).status_code == 422


def test_decode_example_on_the_page_spells_checkmate():
    import re

    page = client.get("/").text
    pgn = re.search(r'id="dec-example"[^>]*data-pgn="([^"]+)"', page).group(1)
    body = client.post("/api/decode", json={"pgn": pgn}).json()
    assert body["text"] == "Checkmate!"
