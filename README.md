# GambitDrive

Store any file as a sequence of legal chess games, using as few moves as possible, and turn any
legal chess game back into data. The mapping is **one to one**: every file has exactly one set of
games, and every set of games is exactly one file, so two different games never decode to the same
message.

```
$ gambitdrive encode --text "hi" -o hi.pgn
2 bytes in, 4 moves across 1 game(s)

$ gambitdrive decode hi.pgn
hi
```

The output is a standard PGN file: every move is legal, so any chess program can open and replay it.
Decoding works on any legal game from the usual starting position, not only ones GambitDrive made.
GambitDrive has a command line tool and a web app with a board that steps through the games move by
move, showing which choice each move made and how many bits it stored.

## How it works

Everything on a computer is a number. GambitDrive turns the data into one number and spends it, a
little at a time, on chess moves.

In any position there are `b` legal moves. Sort them the same way every time (by their UCI text, such
as `e2e4`) and number them as choices:

| Position | Choices |
|---|---|
| A game's first move | 1 to `b`: the moves |
| Any later position | 0 ends the game, 1 to `b` are the moves |
| A game that is over | only 0: the game ends and the next one starts |

Each choice is a digit in a base that changes with every position (`r` choices):

```
choice = digit of N in base r    -> make that choice
N      = what is left            -> keep going while N > 0
```

This is ordinary base conversion where the base changes with every move: **mixed radix** encoding.
Decoding replays the games, finds each choice, and rebuilds `N` from the digits. Both sides follow the
same deterministic rules, so nothing else needs to be stored.

### Why it is one to one

Three rules close every gap where two different games could spell the same number:

* **No move is worth zero.** The zeros in 0042 add nothing to 42. Every move is choice 1 or more, so
  every move, the last one included, changes the number.
* **Where a game ends is a choice.** "End the game here" is choice 0, so the same moves split into
  games differently spell different numbers.
* **The last step is always a move.** Choice 0 leaves something still to store, so another game
  always follows it.

The tests check this directly: every number from 1 to 5,000 has its own games, every list of games
with up to 2 moves has its own number, and decoding random games and encoding the result gives back
the same moves.

### Why mixed radix instead of powers of 2

The obvious approach, used in a viral short video that inspired this project, uses only a power of 2
of the legal moves: with 30 moves it uses 16 and stores 4 bits. But 30 choices can hold log2(30) ≈ 4.91
bits. Mixed radix uses every legal move, so no capacity is thrown away.

GambitDrive measures this directly. For every position it visits, it adds up what power-of-2 encoding
would store there (`floor(log2 b)`) and what mixed radix stores (`log2` of the number of choices).

### The minimum number of moves

"hi" is 2 bytes, one of 65,536 possible 2-byte messages, and each needs its own games. The first move
has 20 choices and so does Black's reply, so 2 moves make 400 different games, and 3 moves at most
about 20 × 20 × 30 = 12,000. That is fewer than 65,536, so no scheme can store every 2-byte message in
3 moves. GambitDrive stores "hi" in exactly 4.

### The pipeline

```
data --iter_games--> games --write_pgn--> PGN text
PGN text --read_pgn--> games --games_to_bytes--> data
```

| Module | Job |
|---|---|
| [codec.py](src/gambitdrive/codec.py) | One to one, mixed radix conversion between bytes and chess games |
| [pgn.py](src/gambitdrive/pgn.py) | Writes and reads the games as PGN |
| [core.py](src/gambitdrive/core.py) | Joins the two into `encode()` and `decode()` |
| [filetype.py](src/gambitdrive/filetype.py) | Recognises a decoded file's type from its first bytes |
| [replay.py](src/gambitdrive/replay.py) | Positions and choices for each move, for the board viewer |
| [cli.py](src/gambitdrive/cli.py) | Command line interface |
| [web/app.py](src/gambitdrive/web/app.py) | FastAPI web app |

## Design decisions

**Nothing added to the data.** No header, no checksum, no compression and no file name. Each of those
would be a second way to read the same moves, and the plain reading already gives every possible
message to some list of games. A second reading has no messages left, so it would have to repeat
one, and two different games would decode the same. So a file's games hold its contents only.

**File types instead of file names.** Without a stored name, a decoded file is recognised from its
first bytes, the way most programs do it: PNG, JPEG, GIF, PDF, ZIP, Word, Excel, PowerPoint, EPUB,
MP3, MP4 and others. The web app names the download from the type, such as `decoded.png`. Only
signatures of 3 bytes or more are used, because a game played online decodes to random bytes, which
would match a 2-byte signature (such as `BM` for BMP) about once in 65,536 games.

**Bijective numbering instead of a length field.** The data is numbered so that every byte string of
every length gets its own number: the empty string is 0, the 256 one-byte strings are 1 to 256, the
two-byte strings are 257 to 65,792, and so on. The length is part of the number, leading zero bytes
survive, and nothing is padded.

**One number for the whole file.** Cutting the data into fixed-size blocks would be faster, but a
game GambitDrive did not write can hold more than a block allows, and two such games would then share
a block's message. So the whole file is one number. Every move divides all of it, so encoding time
grows with the square of the file size. Decoding splits the moves in halves and multiplies the
halves' numbers together, which keeps it much faster.

**Every list of games decodes to its own message.** That includes ordinary games and games exported
from chess websites (tag lines, clock comments, `1...` markers). The web app shows bytes that are not
text or a known file type as characters (printable ones as themselves, the rest as dots), with the
raw bytes one click away. Only four things are rejected: illegal moves, moves after a game was over,
games from a custom starting position (the usual start already uses every number), and text without
a single chess move. The trade-off: with no checksum, an edited game decodes to different data
without any warning.

**Common move styles are standardized.** Before reading, one step rewrites the usual ways people
write moves as standard PGN, leaving tag lines and comments untouched:

| Written as | Read as |
|---|---|
| `♘f3`, `♞xe4` (piece symbols) | `Nf3`, `Nxe4` |
| `nf3`, `qxd5`, `bc4` (lowercase pieces) | `Nf3`, `Qxd5`, `Bc4` |
| `0-0`, `o-o-o` | `O-O`, `O-O-O` |
| `e:d5`, `N×f3` | `exd5`, `Nxf3` |
| `e8(Q)`, `e8/q` | `e8=Q` |
| `O–O`, `1–0`, `½-½` (typographic dashes) | `O-O`, `1-0`, `1/2-1/2` |

Long algebraic (`Ng1-f3`), computer notation (`e2e4`), `e8Q`, `e.p.`, `++` and annotations such as `!?`
already read correctly. A lowercase `b` can mean a bishop or a pawn on the b file; it is read as the
pawn whenever that move is legal, as standard PGN would, and as the bishop otherwise. The one to one
promise is about moves: results, comments, move numbers and spelling do not change the message.

**Games that end.** A game ends when the data chooses 0, or when it is over: checkmate, stalemate,
insufficient material, fivefold repetition or the 75-move rule. The last three end a game by
themselves under the rules of chess, so a game that goes on after one of them is refused. With random
data a game lasts about 26 moves on average.

**Memory stays flat.** Games flow through one at a time. The encoder writes each game out as soon as
it finishes; the decoder reads only the headers first, to learn the game order, then parses one game
at a time.

**Moves only.** The PGN has no tag lines, just the moves of each game followed by its result marker
(`*` while unfinished). PGN needs that marker to know where one game ends and the next begins, so it
is the only thing kept. Games are separated by blank lines and read in file order, so reordering them
changes the data. If a PGN from elsewhere has numeric `Round` tags on every game, the decoder sorts by
them.

## Measured results

| Input | Moves |
|---|---|
| "hi" | 4 |
| "hello" | 8 |
| "hello world" | 19 |

Random data, Python 3.12 on an Apple Silicon Mac:

| Input | Moves | Games | Bits per move | Gain over power-of-2 | Encode | Decode | PGN |
|---|---|---|---|---|---|---|---|
| 16 KB | 26,112 | 1,017 | 5.02 | +15.6% | 0.9 s | 0.7 s | 0.15 MB |
| 64 KB | 104,497 | 4,070 | 5.02 | +15.7% | 5.9 s | 3.5 s | 0.59 MB |
| 256 KB | 417,885 | 16,300 | 5.02 | +15.8% | 63 s | 12 s | 2.37 MB |

Ending a game is a choice that stores data without costing a move, so this one to one version needs
8 to 9% fewer moves than the earlier block version did (26,112 instead of 28,636 for 16 KB). Mixed
radix stores about **15.7% more data per move** than power-of-2 encoding over the same positions.

## Limits

* **Web app:** files up to 64 KB, which encode in about 6 seconds on a laptop (longer on a small
  server). Set the `GAMBITDRIVE_MAX_BYTES` environment variable to change it.
* **Command line:** no limit, but encoding time grows with the square of the file size: about
  6 seconds for 64 KB and a minute for 256 KB. By that growth 1 MB would take around 17 minutes
  (estimated, not measured).
* **Output size:** about 9 bytes of PGN per byte of data.
* **No compression and no file names:** both would break the one to one mapping (see above).
* **Hosting sites:** uploading games to a chess site as file storage may break that site's terms of
  service. GambitDrive produces standard PGN files; where you keep them is up to you.

## Running it

Requires Python 3.9 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[web,dev]"

gambitdrive encode photo.jpg -o photo.pgn
gambitdrive decode photo.pgn -o photo.jpg
gambitdrive decode some_real_game.pgn   # any legal game decodes to its own message

pytest                                  # run the tests

uvicorn gambitdrive.web.app:app         # web app at http://127.0.0.1:8000
```

## Tests

153 tests cover the one to one property (every number from 1 to 5,000, every list of games up to 2
moves, and random games all round tripping), round trips at many sizes, leading zero bytes, the
4-move minimum for "hi", the bijective numbering, games that used to share a message now differing,
games after checkmate, moves after a game was over and custom positions being refused, illegal moves
and text without chess being rejected, website exports and 17 move styles decoding like standard PGN,
file type recognition, the board viewer's choices matching what the decoder reads, the CLI, the web
API including the size limit, and the example game on the page. They pass on Python 3.9 and 3.12,
with python-chess 1.10 and 2.1.

## License

MIT. See [LICENSE](LICENSE).
