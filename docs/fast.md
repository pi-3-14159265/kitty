# Fast builds

`--fast` rewrites your project so Scratch runs fewer blocks. Your Python stays
the same, and so do the answers. Use it for work that never waits: emulators,
sorting, searching, big grids, and 3D drawing.

```bash
kitty build game/ --fast -o game.sb3
```

`-fast` works too. `--fast` includes `--lean --recursion --pause`, so you do
not add those.

## How much faster

These are test programs played in Scratch's own engine, the one scratch.mit.edu
uses. The builds were played in turn on one computer, and each time is the
middle one of three plays. Yours will differ, but the order stays the same.

| Program | Before | Normal build now | `--lean` now | `--fast` |
| --- | --- | --- | --- | --- |
| A CPU with 256 opcodes, 3000 instructions | 812 ms | 453 ms | 299 ms | 85 ms |
| A CPU with 22 opcodes | 102 ms | 92 ms | 48 ms | 28 ms |
| Game of Life, 6 turns of an 8 by 8 grid | 67 ms | 51 ms | 40 ms | 20 ms |
| Sorting, searching, and a dictionary | 79 ms | 58 ms | 40 ms | 18 ms |

"Before" is the normal build before `--fast` was added. Lists, grids, and
dictionaries got smaller and faster in every build, with no flag.

## What one block costs

Scratch works through a project block by block, so the way to go faster is to
run fewer blocks. These are measured times in billionths of a second:

| Block | Time |
| --- | --- |
| `set x to 1` | 160 |
| `change x by 1` | 180 |
| `set x to (x + 1)` | 310 |
| reading a variable | 80 |
| `+` `-` `*` `/` `mod` | 60 to 100 |
| `=` `<` `>` | 60 to 80 |
| `not`, `and`, `or` | 160 |
| `floor`, `round` | 90 to 120 |
| `join`, `letter of` | 70 to 110 |
| `item (i) of list` | 220 |
| `replace item (i) of list` | 170 |
| `item # of`, `contains`, 256 items to look through | 4,500 to 17,000 |
| calling a custom block | 590, and 110 more for each input |

| Loop, one pass | Time |
| --- | --- |
| the same blocks written out, with no loop | 30 |
| `repeat (10)` | 230 |
| `for each` | 340 |
| `repeat` and `change i` | 360 |
| `repeat until (i = 200)` | 540 |
| `repeat until not (i < 200)` | 650 |
| `forever` with `if`, `stop this script` | 670 |

### Bitwise math

Scratch has no bitwise blocks. This is what each operator adds to `r = a`, in
billionths of a second:

| Python | Normal build | `--fast` |
| --- | --- | --- |
| `a & 15`, `a >> 4`, `a << 4`, `~a` | 90 to 190 | 110 to 170 |
| `a & 0x80`, `a \| 0x80`, `a ^ 0xFF` | 190 to 390 | 60 to 230 |
| `a << n`, `a >> n` | 470 | 370 |
| `a & b`, `a \| b`, `a ^ b`, both from 0 to 255 | 2,900 to 3,500 | 350 to 560 |
| the same, both from 0 to 65535 | 5,600 | 1,500 |
| the same, 32 bits | 15,000 | 14,000 |

`--fast` works out which bits each number can have. When it knows that both
sides of `a & b` are from 0 to 255, it looks the answer up in a list. In other
cases it calls a custom block, as a normal build does for any two variables.

To help it, mask a number when you store it: `a = (a + b) & 0xFF`. If every line
that sets `a` does that, Kitty knows that `a` is a byte. The same goes for lists,
as in `memory[i] = value & 0xFF`. `high << 8 | low` becomes one multiply and one
add when both are bytes.

The lists are `.and`, `.or`, and `.xor`, with 65,536 items each, and `.powers`.
Kitty adds only the ones your project needs. Each adds about 10 KB to the
`.sb3`. `kitty decomp` writes them as `&`, `|`, `^`, and `<<` again.

## What --fast changes

- **Functions.** A small function, or one called from a single place, is
  written out where you call it. That saves the call and its inputs.
- **Long `if` / `elif` chains.** Eight or more cases that compare one name with
  whole numbers become a search by halves. A chain of 256 opcodes takes about 8
  questions, not up to 256.
- **`while True` with a `break`.** It becomes one `repeat until`, with no
  `forever` and no variable to remember the break.
- **Short loops.** `for dx in range(-1, 2):` is written out three times.
- **Names that never change.** `SIZE = 64` becomes `64` where you read it, and
  sums of plain numbers are done while building.
- **Lists and grids.** A list that is always the same list becomes one ordinary
  Scratch list. Other lists stay in a shared list. A grid needs plain numbers
  or names that never change for its sizes, as in `[[0] * 8 for _ in range(6)]`.
- **Bitwise math.** Bytes are looked up in a list. See
  [Bitwise math](#bitwise-math).
- **Indexes.** `items[i]` checks for `i` below 0. When `i` can never be below 0,
  the check goes.
- **`return`.** It becomes `stop this script`.

Blocks that wait or call themselves keep a private copy of their variables, as
they do with [`--lean --recursion --pause`](lean.md).

If `--fast` cannot rewrite a project, Kitty builds it with `--lean` and prints
a note that starts with `--fast could not speed this project up`.

## Write fast code

Put the work in a function. A loop in an event script stops for the screen
after each pass. A loop in a function runs to the end:

```python
import kitty

SIZE = 1024
memory = [0] * SIZE
pc = 0
a = 0
running = 1

def fetch():
    global pc
    value = memory[pc % SIZE]
    pc += 1
    return value

def step():
    global a, running
    op = fetch()
    if op == 0:
        running = 0
    elif op == 1:
        a = fetch()
    elif op == 2:
        a = (a + fetch()) & 0xFF
    elif op == 3:
        memory[fetch()] = a

def run_frame():
    for _ in range(500):
        if running == 0:
            break
        step()

@kitty.green_flag
def start():
    while running == 1:
        run_frame()
```

- Compare opcodes as numbers, one name against one number in each case.
- Make a list once with `[0] * SIZE` and change its items. `items = other`
  points a name at a different list, so that list cannot be an ordinary one.
- `items[i % SIZE]` and `items[i & 0xFF]` can never be below 0, so they need no
  check.
- `x in items` and `items.index(x)` look at every item. For a question you ask
  often, keep a list of 0 and 1 and read `seen[x]`.
- Keep numbers as numbers. Text is slower to compare and to join.
- Keep `kitty.wait` and `kitty.say` out of the function that does the work.
- Keep [generators](generators.md) out of it too. One value from `yield` takes
  8 to 10 times as long as one pass of a simple `while` loop, and `--fast` does
  not change that.

## What Scratch can and cannot do

Scratch reads and runs one block at a time. On the computer above, the
256-opcode CPU ran about 35,000 instructions each second with `--fast`, up from
about 3,700.

- CHIP-8 runs well under 1,000 instructions each second. It fits with room to
  spare.
- An NES runs several hundred thousand instructions each second and draws its
  picture at the same time. That is more than ten times what Scratch can do,
  so an NES game runs in slow motion on scratch.mit.edu, with any build.

3D projects look fast because they draw a few large shapes and lines. An
emulator has to run every instruction of the game.

[TurboWarp](https://turbowarp.org) opens the same `.sb3` file and turns the
blocks into JavaScript before it runs them, so it is much faster than Scratch.
Use it for a large emulator, and still build with `--fast`.

## Check a fast build

A fast build has fewer custom blocks and variables than your Python has
functions and names. To look for a mistake, build without `--fast` first. If the
two builds give different answers, that is a mistake in Kitty.
