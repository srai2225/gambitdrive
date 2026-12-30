"""Command line interface.

    gambitdrive encode photo.jpg -o photo.pgn
    gambitdrive encode --text "hello world"
    gambitdrive decode photo.pgn
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional, Sequence

from .codec import DEFAULT_MAX_PLIES
from .core import decode, encode
from .errors import CorruptDataError


def _safe_name(name: str) -> str:
    """Keep only the final path part of a stored name.

    The name comes out of a PGN anyone could have written, so a name such as
    "../../.bashrc" must not decide where we write.
    """
    base = os.path.basename(name.replace("\\", "/"))
    return "" if base in ("", ".", "..") else base


def _cmd_encode(args: argparse.Namespace) -> int:
    if args.text is not None:
        data, name = args.text.encode("utf-8"), ""
    else:
        with open(args.input, "rb") as handle:
            data = handle.read()
        name = "" if args.no_name else os.path.basename(args.input)

    result = encode(data, name=name, max_plies=args.max_plies)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(result.pgn)
    else:
        sys.stdout.write(result.pgn)

    s = result.stats
    print(
        f"{len(data)} bytes in, {result.payload_bytes} bytes stored, "
        f"{s.plies} moves across {s.games} game(s)\n"
        f"{s.bits_per_ply:.2f} bits per move; power-of-2 encoding would store "
        f"{s.bits_power_of_two} bits over the same positions, mixed radix stores "
        f"{s.bits_stored:.0f} ({s.gain_over_power_of_two:+.1%})",
        file=sys.stderr,
    )
    return 0


def _cmd_decode(args: argparse.Namespace) -> int:
    with open(args.input, "r", encoding="utf-8") as handle:
        text = handle.read()
    data, stored_name = decode(text)

    target = args.output or _safe_name(stored_name)
    if not target:
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
        return 0
    if os.path.exists(target) and not args.force:
        print(f"{target} already exists; use -o to choose another name or --force",
              file=sys.stderr)
        return 1
    with open(target, "wb") as handle:
        handle.write(data)
    print(f"wrote {len(data)} bytes to {target}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gambitdrive", description="Store any file as legal chess games (PGN)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    enc = sub.add_parser("encode", help="turn a file or text into chess games")
    source = enc.add_mutually_exclusive_group(required=True)
    source.add_argument("input", nargs="?", help="file to encode")
    source.add_argument("--text", help="encode this text instead of a file")
    enc.add_argument("-o", "--output", help="PGN file to write (default: stdout)")
    enc.add_argument("--no-name", action="store_true",
                     help="do not store the file name (saves about 2 moves per character)")
    enc.add_argument("--max-plies", type=int, default=DEFAULT_MAX_PLIES,
                     help=f"longest game before starting a new one (default {DEFAULT_MAX_PLIES})")
    enc.set_defaults(func=_cmd_encode)

    dec = sub.add_parser("decode", help="turn any legal chess games into data")
    dec.add_argument("input", help="PGN file to decode")
    dec.add_argument("-o", "--output", help="file to write (default: the stored name)")
    dec.add_argument("--force", action="store_true", help="overwrite an existing file")
    dec.set_defaults(func=_cmd_decode)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except CorruptDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
