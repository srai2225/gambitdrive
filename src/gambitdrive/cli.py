"""Command line interface.

    gambitdrive encode photo.jpg -o photo.pgn
    gambitdrive encode --text "hello world"
    gambitdrive decode photo.pgn -o photo.jpg
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional, Sequence

from .core import decode, encode
from .errors import CorruptDataError
from .filetype import TEXT, detect

# Encoding time grows with the square of the size: about 6 s for 64 KB and
# 1 minute for 256 KB on a laptop, so warn before a long wait.
SLOW_BYTES = 256 * 1024


def _cmd_encode(args: argparse.Namespace) -> int:
    if args.text is not None:
        data = args.text.encode("utf-8")
    else:
        with open(args.input, "rb") as handle:
            data = handle.read()
    if len(data) > SLOW_BYTES:
        print(f"{len(data) / 1024:.0f} KB: this will take a while, since encoding time grows "
              "with the square of the size", file=sys.stderr)

    result = encode(data)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(result.pgn)
    else:
        sys.stdout.write(result.pgn)

    s = result.stats
    print(
        f"{len(data)} bytes in, {s.plies} moves across {s.games} game(s)\n"
        f"{s.bits_per_ply:.2f} bits per move; power-of-2 encoding would store "
        f"{s.bits_power_of_two} bits over the same positions, mixed radix stores "
        f"{s.bits_stored:.0f} ({s.gain_over_power_of_two:+.1%})",
        file=sys.stderr,
    )
    return 0


def _cmd_decode(args: argparse.Namespace) -> int:
    with open(args.input, "r", encoding="utf-8") as handle:
        text = handle.read()
    data = decode(text)
    kind = detect(data)

    if not args.output:
        # The games hold no file name, so without -o the data goes to stdout,
        # where it can be piped. A file's bytes would garble a terminal.
        if kind != TEXT and sys.stdout.isatty():
            what = kind.label or "not text"
            print(f"this is {len(data)} bytes ({what}); save it with "
                  f"-o decoded.{kind.extension}", file=sys.stderr)
            return 1
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
        return 0

    if os.path.exists(args.output) and not args.force:
        print(f"{args.output} already exists; choose another name or use --force",
              file=sys.stderr)
        return 1
    with open(args.output, "wb") as handle:
        handle.write(data)
    print(f"wrote {len(data)} bytes to {args.output}"
          + (f" ({kind.label})" if kind.known else ""), file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gambitdrive", description="Store any file as legal chess games (PGN), one to one."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    enc = sub.add_parser("encode", help="turn a file or text into chess games")
    source = enc.add_mutually_exclusive_group(required=True)
    source.add_argument("input", nargs="?", help="file to encode")
    source.add_argument("--text", help="encode this text instead of a file")
    enc.add_argument("-o", "--output", help="PGN file to write (default: stdout)")
    enc.set_defaults(func=_cmd_encode)

    dec = sub.add_parser("decode", help="turn any legal chess games into data")
    dec.add_argument("input", help="PGN file to decode")
    dec.add_argument("-o", "--output", help="file to write (default: stdout)")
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
