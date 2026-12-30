# Kitty

Kitty is a Python library and compiler for creating Scratch 3 projects.

Write Python syntax directly. Use normal variables, functions, conditionals,
lists, dictionaries, `for` loops, and `while` loops. Use `kitty` for blocks
that are specific to Scratch.

Kitty source is compiled into an `.sb3` file. It is not interpreted by the
Python runtime when the resulting Scratch project runs.

## Example

```python
import kitty

score = 0

@kitty.green_flag
def start():
    global score

    while True:
        kitty.move(10)
        score += 1

        if kitty.touching("edge"):
            break
```

The same Python constructs used outside Kitty are preferred:

```python
names = ["Ada", "Lin", "Sam"]

for name in names:
    if name == "Ada":
        continue
    kitty.say("Hello " + name)
```

```python
@kitty.number
def double(value):
    return value * 2

kitty.say(double(4))
```

## Language mapping

| Python syntax | Kitty behavior |
| --- | --- |
| `while True:` | Forever loop |
| `break` | Exit the current loop |
| `continue` | Skip to the next loop pass |
| `for item in items:` | Iterate over a list or dictionary |
| `for i in range(10):` | Repeat ten times |
| `if` / `elif` / `else` | Conditional execution |
| `def name(...):` | Named function or custom block |
| `return value` | Return a number or text value |
| `int(x)`, `float(x)`, `str(x)`, `chr(x)` | Convert between numbers and text |
| `&` `\|` `^` `~` `<<` `>>` | Bitwise math on whole numbers |

| Kitty API | Scratch operation |
| --- | --- |
| `kitty.move(10)` | Move ten steps |
| `kitty.say("Hello")` | Say text |
| `kitty.touching("edge")` | Edge sensing |
| `kitty.broadcast("message")` | Broadcast a message |
| `kitty.costume("cat.png")` | Add an SVG, PNG, or JPG costume |
| `kitty.switch_costume("name")` | Switch costume |
| `kitty.create_clone()` | Create a clone |

## Python-only helpers

Use `@ignore` for code that Python libraries provide but Kitty
cannot compile into Scratch:

```python
import numpy

@ignore
def average(values):
    return numpy.mean(values)
```

Kitty emits a warning that `numpy` cannot be compiled and omits the function
from the `.sb3`. Do not call an ignored function from code that runs in Scratch;
that is a compile error.

## Compile

### Install

```bash
pip install kitty-scratch
```

After installation, keep `import kitty` in source files. Use the standalone
`kitty` command first:

```bash
kitty build script.py
kitty build cat.py mouse.py -o game.sb3
kitty build folder/
kitty build folder/ --lean --recursion --pause -o game.sb3
kitty build folder/ --fast -o game.sb3
kitty compile game.py
kitty comp game.py
kitty run game.sb3
kitty run game.sb3 --verbose
kitty decomp game.sb3
```

If `kitty` is unavailable or Windows blocks the convenience command, use:

```bash
py -m kitty build script.py
python -m kitty build script.py
```

### Windows launcher setup

The first Kitty CLI invocation automatically creates Windows command shims in
`%LOCALAPPDATA%\Microsoft\WindowsApps`:

- `kitty`
- `kitty-build`
- `kitty-decomp`

No Python `Scripts` directory or manual `PATH` edit is required. Open a new
terminal and verify:

```powershell
kitty --help
kitty comp tests/project
```

If the standalone command is not recognized, use `py -m kitty comp tests/project`
or `python -m kitty comp tests/project` instead.

For maintainers, see
[Testing and publishing a release on GitHub](https://github.com/pi-3-14159265/kitty/blob/main/docs/releasing.md).

Documentation is maintained on the
[GitHub Kitty Wiki](https://github.com/pi-3-14159265/kitty/wiki).

```bash
kitty build cat.py mouse.py -o game.sb3
kitty build folder/
```

`kitty decomp game.sb3` does the reverse: it writes `game/` with `Assets/`,
`Sounds/`, `stage.py`, one Python file per sprite, and `blocksAsText.txt`.
`kitty build game/` builds it again.

`kitty run game.sb3` plays an `.sb3` file in your browser. Scratch's engine
is bundled in Kitty, so the browser is all it needs: no Node.js, no git, and
no internet connection. `--verbose` prints what the project does while it
plays. Cloud variables (`kitty.variable("high", 0, cloud=True)`) are shared
between every tab playing the project, so two tabs are two players.

One source file produces an adjacent `.sb3` file. Multiple source files
produce `project.sb3` by default. Use `-o` to select an output name. A
directory compiles eligible `.py` files directly inside that directory.

`--lean` compiles custom blocks that never wait and never call themselves
as one Scratch procedure, and it shortens block, variable, list, and
broadcast ids. `--recursion` and `--pause` go with `--lean`: blocks that
call themselves, and blocks that wait, keep the usual two-procedure form.
A build with no `--lean` is unchanged. See
[Lean builds](https://github.com/pi-3-14159265/kitty/wiki/lean).

`--fast` rewrites the project to run fewer blocks, for emulators, big grids,
and anything else that works without waiting. It includes the three flags
above. In a test, a CPU with 256 opcodes ran about 10 times faster. See
[Fast builds](https://github.com/pi-3-14159265/kitty/wiki/fast).

## Documentation

- [Getting started](https://github.com/pi-3-14159265/kitty/wiki/getting-started)
- [Python control flow](https://github.com/pi-3-14159265/kitty/wiki/choices-and-loops)
- [Scripts and functions](https://github.com/pi-3-14159265/kitty/wiki/functions)
- [Values, lists, and dictionaries](https://github.com/pi-3-14159265/kitty/wiki/values-and-math)
- [Sprites and targets](https://github.com/pi-3-14159265/kitty/wiki/sprites)
- [API reference](https://github.com/pi-3-14159265/kitty/wiki/reference)
- [Play a project: kitty run](https://github.com/pi-3-14159265/kitty/wiki/run)
- [Cloud variables](https://github.com/pi-3-14159265/kitty/wiki/cloud)
- [Turn a Scratch project into Python](https://github.com/pi-3-14159265/kitty/wiki/decompile)
- [Lean builds](https://github.com/pi-3-14159265/kitty/wiki/lean)
- [Limitations](https://github.com/pi-3-14159265/kitty/wiki/limitations)

## License

Kitty is released under the [MIT License](LICENSE).

`kitty run` bundles Scratch's runtime (scratch-vm, scratch-render,
scratch-storage, scratch-svg-renderer, and scratch-audio) by the Massachusetts
Institute of Technology, in its last BSD-3-Clause releases. Those files keep
their own license; see `kitty_player/vendor/licenses/`. Scratch, the Scratch
logo, and the Scratch Cat are trademarks of MIT. Kitty is not made or endorsed
by MIT or the Scratch Foundation.

Project and maintainer links:

- [GitHub repository](https://github.com/pi-3-14159265/kitty)
- [GitHub documentation Wiki](https://github.com/pi-3-14159265/kitty/wiki)
- [Issue tracker](https://github.com/pi-3-14159265/kitty/issues)
- Maintainer: [Thayaden Pi](mailto:thayaden_pi@proton.me)
