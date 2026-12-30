# Lean builds

`--lean` changes only how Kitty turns a custom block into Scratch blocks.
Your Python stays the same. The pictures and the sounds stay the same. A build with no
`--lean` is the build Kitty has always made.

`kitty compile` and `kitty comp` take the same flags. So does
`py -m kitty build`.

```bash
kitty build game/ --lean -o game.sb3
kitty build game/ --lean --recursion --pause -o game.sb3
```

For speed, use [`--fast`](fast.md). It includes all three flags.

Use the second command for a full game. Waiting blocks and blocks that call
themselves keep a private copy of their variables. Every other custom block
becomes one short procedure.

## Which command

| Command | What you get |
| --- | --- |
| `kitty build game/` | Every custom block gets a private copy of its variables. This is the build to compare against when a lean file misbehaves. |
| `kitty build game/ --lean` | The smallest build. Kitty stops if any custom block waits or calls itself. |
| `kitty build game/ --lean --recursion` | Blocks that call themselves keep a private copy. A block that waits is still an error. |
| `kitty build game/ --lean --pause` | Blocks that wait keep a private copy. A block that calls itself is still an error. |
| `kitty build game/ --lean --recursion --pause` | The build to ship. Waiting and recursive blocks keep a private copy. Everything else is one procedure. |
| `kitty build game/ --fast` | The fastest build. It is the build above, rewritten to run fewer blocks. See [Fast builds](fast.md). |

`--recursion` and `--pause` belong with `--lean`. On their own, Kitty stops:

```text
--recursion is used with --lean
```

Both flags together say `--recursion and --pause are used with --lean`.

## What a normal build does

Every custom block (`def`, `@kitty.block`, `@kitty.number`, `@kitty.boolean`)
becomes two Scratch procedures.

The block you call is a wrapper. It takes a ticket from a free list, or
makes a new ticket when that list is empty. It grows one list for each
local, one for a temporary, one for the answer, and one for a "done" flag.
Then it calls the second procedure and passes the ticket as a hidden input.

The second procedure is named `tile run` when your function is `tile`. It
does the work. Reading a local is `item (ticket) of [tile c]`. Writing one
is `replace item (ticket) of [tile c]`. A `return` sets that call's "done"
item, and each later statement checks the flag. At the end the wrapper's
answer is copied into `.result tile` and the ticket goes back on the free
list.

Kitty does this so two calls can be in progress in the same sprite:

- The block calls itself, so the inner call must not erase the outer call's
  variables.
- The block pauses. While it is paused, another script in that sprite can
  call it. Each call still needs its own variables.

Most blocks do neither. They still pay for the ticket, the lists, and the
second procedure.

Hat scripts are not custom blocks. `@kitty.green_flag` and the other hats
are the same in both builds.

## Which blocks stay framed

Before it writes any blocks, Kitty maps which custom blocks call which,
one sprite at a time. A block keeps the two-procedure form when any of
these is true:

- It can call itself, directly or through other blocks. `factorial` calling
  `factorial` counts. So does `ping` calling `pong` calling `ping`. A block
  that only calls `factorial` is not itself recursive. `factorial` is the
  one that keeps the ticket.
- It can pause. The calls that pause are `kitty.wait`, `kitty.wait_until`,
  `kitty.ask`, `kitty.broadcast_and_wait`, `kitty.glide_to`,
  `kitty.glide_to_xy`, `kitty.say_for`, `kitty.think_for`,
  `kitty.play_until_done`, `kitty.switch_backdrop_and_wait`, the
  [Music](music.md) blocks that take beats, and the [WeDo](wedo.md) blocks
  that send something to the hub.
  `@kitty.block(warp=False)` pauses too, because the screen draws between
  its blocks and another script can run. The same is true for
  `@kitty.number(warp=False)` and `@kitty.boolean(warp=False)`.
- It calls a block that pauses. It is paused while that block waits, so it
  keeps a ticket as well.
- It calls a method on another sprite, such as `mouse.jump()`. Kitty sends
  a message and waits, so the caller pauses. Reading a property such as
  `mouse.x_position` does not pause.

A lambda is a custom block and is judged the same way. A function nested
inside another function is judged on its own.

With no extra flag, any block on that list is a compile error. Kitty prints
every such block before it writes the `.sb3`:

```text
game/cat.py:12: factorial calls itself, or calls something that calls it. A lean build leaves recursion out. Pass --recursion to allow it.
game/cat.py:20: walk waits, or calls something that waits, so another script can run it. A lean build leaves that out. Pass --pause to allow it.
```

Pass the matching flag and those blocks compile exactly as they do today.
Everything else goes lean.

### One procedure

| Normal build | Lean block |
| --- | --- |
| A wrapper plus a `tile run` procedure | One procedure, `tile` |
| A hidden ticket input on every call | No hidden input |
| Each local is a list, read with `item (ticket) of [tile c]` | Each local is a sprite variable, `tile c` |
| Writing a local replaces one item of that list | `set [tile c] to ...` |
| The answer is an item, copied to `.result tile` at the end | `set [.result tile] to ...` |
| The "done" flag is an item in a list | A variable named `double done double` when the function is `double` |
| A local list is a slice of a shared list, one slice per ticket | That block's own list, cleared when the block starts |

The caller already reads `.result tile` immediately after the call. That
stays the same, so a later call cannot overwrite an answer that is still
needed.

At the start of a lean block, Kitty sets each of that block's variables to `0` and clears its lists, so a previous call cannot leak through. It then copies each input into a variable. `double(n)` copies with `set [double n] to (n)`. A nested function and `nonlocal` read that variable, so they see this call's value.

A list or dictionary made inside the block is cleared at the start, so the
next call does not see the previous call's items. `return items` still
hands that list to the caller. Two names can still point at one list. See
[Two names, one list](lists.md#two-names-one-list).

`*args` and `**kwargs` can be lean. Their extra inputs are blanks on that
one call. They keep the ticket form only when the block also recurses or
pauses.

### Short ids

In a normal build, Scratch ids look like `b000000000000042214`. A lean
build uses short ids for every block, variable, list, and broadcast in the
project, including the blocks that kept their tickets. The first character
is a letter. The rest are letters or digits. The first ids are one
character (`a`, `b`, `B`). Then two, then three. A project passes three
characters only after about 200,000 ids.

The names you see do not change. The block is still `double`, and the
variable is still `double n`. Scratch keeps these ids when you press Save,
so the file stays small after a round trip through the editor.

## Why a lean block behaves the same

Four facts make the shared variables safe:

- Clones do not share variables. Scratch gives every clone its own copy of
  a sprite's variables, the same way it gives every clone its own copy of
  the lists in a normal build.
- Nothing else in that clone runs during a lean block. The block never
  waits, and it runs without screen refresh, so no other script can call it
  between its first block and its last.
- It cannot be running twice. A lean block is not on a cycle of calls, so
  two calls in the same clone do not overlap.
- The caller copies `.result` into its own temporary as soon as the call
  returns.

A block that breaks one of those facts keeps its ticket when you passed
`--recursion` or `--pause`.

## A long loop

Scratch's engine, which `kitty run` uses, runs a "no screen refresh" block
for about 500 milliseconds and then lets other scripts in that sprite take
a turn. A lean block stores `c` in one variable. If another script calls
the same block during that gap, the second call overwrites the first
call's variables.

`--pause` does not see this. It only sees a real wait, a `warp=False`
block, or a call into one of those. A tight loop with no wait is still
lean. If a lean project misbehaves only after a long calculation, build
the same source with no `--lean` and play that file.

## What you see in Scratch

Normal build of `double`:

```text
define double (n)
  take a ticket, or make one
  grow the lists for this call
  double run (n) (ticket)

define double run (n) (frame)
  replace item (frame) of [double n] with (n)
  set [.result double] to ((item (frame) of [double n]) * (2))
  give the ticket back
```

Lean build of the same function. The zeros at the start are omitted here:

```text
define double (n)
  set [double n] to (n)
  set [.result double] to ((double n) * (2))
```

`factorial`, once you pass `--recursion`, still has `factorial` and
`factorial run`. In a `--lean --recursion --pause` project the two shapes
sit side by side. Their ids are short either way.

## Check a lean build

Build both files from the same Python:

```bash
kitty build game/ -o game.sb3
kitty build game/ --lean --recursion --pause -o game-lean.sb3
```

Play both. The pictures, the sounds, and the way you call your functions
in Python are the same. In the lean file the blocks are shorter, and names
such as `tile c` are variables where the normal file has lists.

If one block is wrong only in the lean file, that block was compiled as
one procedure when it still needed a ticket. The normal file is the
reference. Nested functions, local lists, and boolean blocks are the
places to look first.
