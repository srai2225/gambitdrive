# GambitDrive

Store any file as a sequence of legal chess games, using as few moves as possible, and turn any
legal chess game back into data.

```
$ gambitdrive encode --text "hi" -o hi.pgn
2 bytes in, 2 bytes stored, 4 moves across 1 game(s)

$ gambitdrive decode hi.pgn
hi
```

The output is a standard PGN file: every move is legal, so any chess program can open and replay it.
Decoding works on any legal game, not only ones GambitDrive made. GambitDrive has a command line tool
and a web app with a board that steps through the games move by move, showing which choice each move
made and how many bits it stored.

## How it works

Everything on a computer is a number. GambitDrive turns the data into numbers and spends them, a
little at a time, on chess moves.

In any position there are `b` legal moves. Sort them the same way every time (by their UCI text, such
as `e2e4`), then:

```
digit = N % b    -> play the move at that index
N     = N // b   -> keep going with what is left
```

This is ordinary base conversion where the base changes with every move: **mixed radix** encoding.
Decoding replays the games, finds each played move's index among the sorted legal moves, and rebuilds
`N` from the digits. Both sides follow the same deterministic rules, so nothing else needs to be stored.

### Why mixed radix instead of powers of 2

The obvious approach, used in a viral short video that inspired this project, uses only a power of 2
of the legal moves: with 30 moves it uses 16 and stores 4 bits. But 30 choices can hold log2(30) ≈ 4.91
bits. Mixed radix uses every legal move, so no capacity is thrown away.

GambitDrive measures this directly. For every position it visits, it adds up what power-of-2 encoding
would store there (`floor(log2 b)`) and what mixed radix stores (`log2 b`).

### The minimum number of moves

"hi" is 2 bytes, one of 65,536 possible 2-byte messages, and each needs its own game. The first move has
20 choices and so does Black's reply, so 2 moves make 400 different games, and 3 moves at most about
20 × 20 × 30 = 12,000. That is fewer than 65,536, so no scheme can store every 2-byte message in 3
moves. Four moves make roughly 360,000 games, enough. GambitDrive stores "hi" in exactly 4.

### The pipeline

```
data --pack--> payload + 2 flag bits --iter_games--> games --write_pgn--> PGN text
PGN text --read_pgn--> games --games_to_bytes--> payload + 2 flag bits --unpack--> data
```

| Module | Job |
|---|---|
| [container.py](src/gambitdrive/container.py) | Optional compression and file name, signalled by 2 flag bits |
| [codec.py](src/gambitdrive/codec.py) | Mixed-radix conversion between bytes and chess moves |
| [pgn.py](src/gambitdrive/pgn.py) | Writes and reads the games as PGN |
| [core.py](src/gambitdrive/core.py) | Joins the three into `encode()` and `decode()` |
| [replay.py](src/gambitdrive/replay.py) | Positions and choices for each move, for the board viewer |
| [cli.py](src/gambitdrive/cli.py) | Command line interface |
| [web/app.py](src/gambitdrive/web/app.py) | FastAPI web app |

## Design decisions

**No header, only 2 flag bits.** Every byte costs moves, so there is no magic number, version, length
field or checksum. The only extra information is two bits: "compressed" and "has a file name". They
ride in the lowest bits of the final number, so they rarely cost even one move.

**Bijective numbering instead of a length field.** The final bytes are numbered so that every byte
string of every length gets its own number: the empty string is 0, the 256 one-byte strings are 1 to
256, the two-byte strings are 257 to 65,792, and so on. The length is part of the number, leading zero
bytes survive, and nothing is padded.

**Blocks for large files.** Dividing one giant integer takes time proportional to its size on every
move, so time would grow with the square of the file size. Full 256-byte blocks are each their own
small integer, so time grows in a straight line: 256 KB takes 13 seconds instead of 68. The encoder
plays moves for a block until the product of the move counts it used reaches 2^2048, and the decoder
tracks the same product, so blocks need no boundary markers. The cost is under one move per block.
The final, partial segment uses the bijective numbering above, and it provably stays below the
block threshold, so it can never be mistaken for a full block.

**Any legal game decodes.** Every legal sequence of moves maps to some number, so any game decodes to
some bytes, including ordinary games and games from a custom starting position. The flags of a game
GambitDrive never made may promise compressed data or a name that is not really there; decoding then
falls back to plain bytes instead of failing. Only illegal moves, and text without a single chess
move, are rejected. The trade-off: with no checksum, an edited game decodes to different data
without any warning.

**Games that end.** Encoding can steer a game into checkmate, stalemate, insufficient material,
fivefold repetition or the 75-move rule. When a game ends, or reaches `--max-plies` (default 200), the
encoder starts a new game. Game boundaries carry no data, so the decoder reads every game as one
continuous stream, whatever split was used.

**Memory stays flat.** Games flow through one at a time. The encoder writes each game out as soon as it
finishes; the decoder reads only the headers first, to learn the game order, then parses one game at a
time. Peak memory for a 1 MB file is about 65 MB to encode and 104 MB to decode.

**Compression only when it helps.** Raw DEFLATE, without zlib's 6-byte wrapper. 4,500 bytes of
repetitive text is stored as 73 bytes, 123 moves.

**Moves only.** The PGN has no tag lines, just the moves of each game followed by its result marker
(`*` while unfinished). PGN needs that marker to know where one game ends and the next begins, so it
is the only thing kept. Games are separated by blank lines and read in file order, so reordering them
changes the data. If a PGN from elsewhere has numeric `Round` tags on every game, the decoder sorts by
them.

**Untrusted file names.** A decoded name comes from a PGN anyone could have written. Only its final
path part is used, so a name like `../../.bashrc` cannot choose where the file is written.

## Measured results

| Input | Moves |
|---|---|
| "hi" | 4 |
| "hello" | 9 |
| "hello world" | 20 |

Random (incompressible) data, Python 3.12 on an Apple Silicon Mac:

| Input | Moves | Games | Bits per move | Gain over power-of-2 | Encode | Decode | PGN |
|---|---|---|---|---|---|---|---|
| 16 KB | 28,636 | 154 | 4.58 | +10.7% | 0.8 s | 0.7 s | 0.2 MB |
| 256 KB | 456,313 | 2,400 | 4.60 | +10.8% | 12.9 s | 10.6 s | 3.1 MB |
| 1 MB | 1,828,491 | 9,561 | 4.59 | +10.8% | 52 s | 43 s | 12.3 MB |

Mixed radix stores about **10.8% more data per move** than power-of-2 encoding over the same
positions. Time is about 50 seconds per MB; profiling shows it is spent almost entirely inside
python-chess, generating legal moves and writing move text.

## Limits

* **Web app:** files up to 5 MB, which keeps each request under about five minutes. Set the
  `GAMBITDRIVE_MAX_BYTES` environment variable to change it.
* **Command line:** no limit; time and memory grow in a straight line with the file size.
* **Output size:** about 12 bytes of PGN per byte of data.
* **File names cost moves:** about 2 per character. Typed text stores no name; use `--no-name` to
  skip it for files.
* **Hosting sites:** uploading games to a chess site as file storage may break that site's terms of
  service. GambitDrive produces standard PGN files; where you keep them is up to you.

## Running it

Requires Python 3.9 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[web,dev]"

gambitdrive encode photo.jpg -o photo.pgn
gambitdrive decode photo.pgn            # restores photo.jpg
gambitdrive decode some_real_game.pgn   # any legal game decodes to something

pytest                                  # run the tests

uvicorn gambitdrive.web.app:app         # web app at http://127.0.0.1:8000
```

## Tests

112 tests cover round trips at many sizes and every block boundary, the 4-move minimum for "hi", the
bijective numbering, ordinary games, random legal games and custom-position games all decoding,
illegal moves and text without chess being rejected, games that end naturally, decoding independent
of where games were split, reordered games, unsafe file names, the board viewer's data matching
what the decoder reads, the CLI, the web API including the size limit, and the example game on the page. They pass on Python 3.9
and 3.12.

## License

MIT. See [LICENSE](LICENSE).
