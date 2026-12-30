"""Prepares data for the codec, and turns decoded bytes back into data.

There is no fixed header: every byte costs chess moves, so the only extra
information is two flag bits that the codec stores alongside the payload.

    flag bit 0  COMPRESSED  the body is raw DEFLATE (used only when it is smaller)
    flag bit 1  NAMED       the payload starts with a file name:
                            one length byte, then the name in UTF-8

    payload = [name length][name]  body

Decoding never fails here. Any legal chess game decodes to some payload and
flags, including games that GambitDrive never made, so unpack() always
returns something: if the flags promise a name or compressed data that is not
really there, it falls back to treating the bytes as plain data.
"""

from __future__ import annotations

import zlib
from typing import NamedTuple, Tuple

FLAG_COMPRESSED = 0b01
FLAG_NAMED = 0b10
FLAG_BITS = 2
MAX_NAME_BYTES = 255
# A hostile game could claim to hold compressed data that inflates to gigabytes.
MAX_INFLATED_BYTES = 256 * 1024 * 1024


class Unpacked(NamedTuple):
    data: bytes
    name: str


def _clip_name(name: str) -> bytes:
    """Encode the name as UTF-8, cut to 255 bytes without splitting a character."""
    raw = name.encode("utf-8")
    if len(raw) <= MAX_NAME_BYTES:
        return raw
    return raw[:MAX_NAME_BYTES].decode("utf-8", errors="ignore").encode("utf-8")


def _deflate(data: bytes) -> bytes:
    # wbits=-15: raw DEFLATE, without zlib's 6 bytes of header and checksum.
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return packer.compress(data) + packer.flush()


def _inflate(body: bytes) -> bytes:
    unpacker = zlib.decompressobj(-15)
    data = unpacker.decompress(body, MAX_INFLATED_BYTES)
    if unpacker.unconsumed_tail or not unpacker.eof or unpacker.unused_data:
        raise zlib.error("not a complete DEFLATE stream")
    return data


def pack(data: bytes, name: str = "") -> Tuple[bytes, int]:
    """Return (payload, flags) for the codec."""
    flags = 0
    body = data
    compressed = _deflate(data)
    if len(compressed) < len(data):
        body = compressed
        flags |= FLAG_COMPRESSED

    prefix = b""
    name_bytes = _clip_name(name)
    if name_bytes:
        prefix = bytes([len(name_bytes)]) + name_bytes
        flags |= FLAG_NAMED
    return prefix + body, flags


def unpack(payload: bytes, flags: int) -> Unpacked:
    """Turn a decoded payload back into data. Never raises."""
    name = ""
    body = payload
    if flags & FLAG_NAMED and payload and len(payload) > payload[0]:
        name = payload[1:1 + payload[0]].decode("utf-8", errors="replace")
        body = payload[1 + payload[0]:]

    if flags & FLAG_COMPRESSED:
        try:
            body = _inflate(body)
        except zlib.error:
            pass  # not really compressed (e.g. an ordinary game): keep the bytes as they are
    return Unpacked(body, name)
