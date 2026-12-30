import os

import pytest

from gambitdrive import container
from gambitdrive.container import FLAG_COMPRESSED, FLAG_NAMED


@pytest.mark.parametrize("data", [b"", b"A", b"\x00\x00\x00", os.urandom(500), b"hello " * 200])
@pytest.mark.parametrize("name", ["", "notes.txt"])
def test_round_trip(data, name):
    assert container.unpack(*container.pack(data, name)) == (data, name)


def test_no_overhead_for_short_text():
    payload, flags = container.pack(b"hi")
    assert (payload, flags) == (b"hi", 0)


def test_compresses_only_when_it_helps():
    payload, flags = container.pack(b"a" * 1000)
    assert flags & FLAG_COMPRESSED and len(payload) < 20
    random_data = os.urandom(1000)
    assert container.pack(random_data) == (random_data, 0)


def test_name_is_stored_only_when_given():
    payload, flags = container.pack(b"x", "a.txt")
    assert flags & FLAG_NAMED and payload == b"\x05a.txtx"


def test_long_name_is_clipped_without_breaking_a_character():
    name = "é" * 200  # 400 bytes in UTF-8
    _, restored = container.unpack(*container.pack(b"x", name))
    assert len(restored.encode("utf-8")) <= container.MAX_NAME_BYTES
    assert set(restored) == {"é"}


@pytest.mark.parametrize("payload", [b"", b"\x09ab", b"\xff", os.urandom(50)])
def test_unpack_never_fails_on_bytes_it_did_not_make(payload):
    """Ordinary games decode to arbitrary payloads and flags; unpack must cope."""
    for flags in range(4):
        data, name = container.unpack(payload, flags)
        assert isinstance(data, bytes) and isinstance(name, str)
