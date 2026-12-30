# Limitations and troubleshooting

Kitty is a Scratch compiler, not a complete Python interpreter. This page
lists the limits that matter most.

## Imports

Supported compiled imports are `kitty` and `math`:

```python
import kitty
import math
from math import sin
```

Third-party modules are allowed only inside `@ignore` Python-only
functions. A third-party import produces a compile warning:

```text
warning: numpy imported and cannot be compiled
```

An ignored function is omitted from the Scratch project. It must not be called
from code that Kitty translates into a Scratch script, or compilation fails.

## Python values

Kitty supports numbers, text, booleans, one-dimensional lists, rectangular
grids, dictionaries, tuples, and sets.

These are not ordinary Python objects:

- Lists and dictionaries share references in some forms.
- Grids must be rectangular. A row is copied when it goes into a grid.
- Sets keep unique values.
- Tuples cannot be changed in place.
- Slice assignment is not supported.
- `+` between two variables adds them, even when they hold text. Write `str(first) + last` to join. See [Add or join](values-and-math.md#add-or-join).
- `int` and `float` give 0 for text that is not a number, instead of an error.
- `chr` of a number worked out while the project runs knows 9 to 255.
- `&`, `|`, `^`, `~`, `<<`, and `>>` take whole numbers and are exact up to
  `2 ** 53 - 1`. They do not work on sets or dictionaries. See
  [Bitwise math](values-and-math.md#bitwise-math).

- `None` is the text `None`. See [None](values-and-math.md#none).
- Generators hand out numbers and text, and keep some of their own limits. See
  [Generators](generators.md#limits).

## Files and output

For multiple input scripts or a directory with multiple files, the default
output is `project.sb3`. For one input script, the default is a `.sb3` file
beside that script.

Use `-o` to choose an output name:

```bash
kitty build cat.py mouse.py -o game.sb3
```

A directory scan is not recursive.

## Scratch exceptions

`try` and `except` catch only `raise` statements written in Kitty source.
Scratch runtime errors such as bad list indexes, division by zero, missing
dictionary keys, and unknown names do not become Python exceptions.

## Backdrops and costumes

Paths are relative to the `.py` file that adds the media.

```python
kitty.costume("cat.svg")
kitty.backdrop("beach.svg")
kitty.sound("meow.wav")
```

Costume declarations do not belong inside a loop. A backdrop belongs on the
stage, in `stage.py`, or on a `kitty.Stage` class.

- Costume and backdrop files are `svg`, `png`, or `jpg`. Save a GIF, BMP, or
  WEBP image as PNG first.
- A PNG or JPG shows one pixel per step. Use `resolution=2` for an image drawn
  at double size, such as a bitmap taken out of a Scratch project.
- The compiler warns when a bitmap shows bigger than the 480 x 360 stage.
- An SVG needs a `viewBox`, or a `width` and `height`, for Kitty to find its
  middle. Without one, the compiler warns and Scratch picks the center.

See [Bitmap images (PNG and JPG)](costumes-sounds-and-names.md#bitmap-images-png-and-jpg).

## Decompiling

`kitty decomp` keeps blocks Kitty has no Python for as comments and warns
about each one. See [Turn a Scratch project into Python](decompile.md#what-stays-a-comment).

## Class and sprite limits

- Constructor arguments can be numbers, text, or lists.
- A project can have only one stage.
- Hat functions cannot accept parameters. An `async def` can. See
  [async and await](messages.md#async-and-await).
- The first method parameter must be named `self`.
- Scratch clones share one sprite; Kitty instances are separate project
  targets, not dynamic Scratch clones.
- A method that returns a number or condition should be called on the sprite
  that owns it.

## Function limits

Custom blocks run without screen refresh unless they are written with
`warp=False`, as in `@kitty.block(warp=False)`.
`kitty.wait(...)` creates pauses even inside a custom block.

## Lean builds

`--lean` compiles a custom block as one procedure when it never waits and
never calls itself. Block, variable, list, and broadcast ids are short.
`--recursion` and `--pause` are allowed only together with `--lean`. They
keep the two-procedure form for blocks that call themselves and blocks that
wait. See [Lean builds](lean.md).

- A `--lean` build with no `--recursion` stops if any custom block calls
  itself, including two blocks that call each other.
- A `--lean` build with no `--pause` stops if any custom block waits, calls
  a block that waits, runs with `warp=False`, or calls a method on another
  sprite.
- A loop with no wait can still run long enough for Scratch to let another
  script in. After about 500 milliseconds, Scratch's engine (and `kitty run`)
  gives other scripts a turn. A lean block's variables are shared, so that
  second call can overwrite the first. The build with no `--lean` keeps a
  private copy for every call.

`--fast` includes `--lean --recursion --pause`, so the last point is true for
it too. See [Fast builds](fast.md) for what it changes and how fast Scratch can
go.

Both sides of `and` and `or` always run. Python skips the right side when the
left side settles the answer. This matters only when the right side calls a
function that changes something. Write a second `if` for that.

Additional function limits:

- `*args` supports at most 8 extra positional values.
- `**kwargs` supports at most 4 extra keyword pairs.
- List and dictionary default values are not supported.
- Positional-only parameters using `/` are not supported.
- A block marked `@kitty.block` cannot return a value. `return` on its own ends
  it early.
- A list input that is used only with `len` or `enumerate` is read as text.
  Loop over it with `for item in items`, or read `items[0]`, somewhere in the
  function.

## Range limits

`range()` accepts one, two, or three numeric arguments. A step of `0` is
rejected. Empty ranges do not create a loop variable.
