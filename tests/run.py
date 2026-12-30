"""Test Kitty: compile the suite, check what must compile and what must not,
then run the suite on Scratch.

    python tests/run.py
    python tests/run.py --no-scratch

The last step builds tests/project into tests/suite.sb3, decompiles that with
kitty decomp, builds the decompiled Python again, and runs both projects in
Scratch's engine (kitty run's player) in a browser, then a --lean build and a
--fast build. Each must finish with failed 0. A headless Microsoft Edge, Google Chrome, or Chromium runs it with
no window; without one, your default browser opens the page. --no-scratch
skips this step.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import webbrowser
import zipfile
import zlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from comp import CompileError, comp
import cli

SUITE = ROOT / "tests" / "suite.sb3"
PROJECT = ROOT / "tests" / "project"
PARSER = Path(r"C:\Users\thaya\AppData\Local\Temp\scratchparse\check.js")
TMP = ROOT / "tests" / "_reject"

# Each snippet must fail to compile, and the message must contain the text.
REJECTS = [
    ("drum name", "unknown drum 'kazoo'. Use snare drum, bass drum", 'import kitty\nkitty.play_drum("kazoo", 1)\n'),
    ("note name", "a note is a number", 'import kitty\nkitty.play_note("C", 1)\n'),
    ("video state", "unknown video state 'sideways'", 'import kitty\nkitty.turn_video("sideways")\n'),
    ("key code", "5 is not a key code", "import kitty\nkitty.say(kitty.key_pressed(5))\n"),
    ("for_each number", "expected a variable", "import kitty\nwith kitty.for_each(3, 4):\n    pass\n"),
    ("for_each inputs", "for_each needs a variable and a number", "import kitty\ni = 0\nwith kitty.for_each(i):\n    break\n"),
    ("while_ alone", "use with kitty.while_", "import kitty\ni = 0\nkitty.while_(i < 3)\n"),
    ("counter with", "with expects kitty.repeat", "import kitty\nwith kitty.counter():\n    pass\n"),
    ("touching hat", "when_touching needs", "import kitty\n\n@kitty.when_touching(3)\ndef go():\n    pass\n"),
    ("distance hat", "when_wedo_distance needs", "import kitty\n\n@kitty.when_wedo_distance(5)\ndef go():\n    pass\n"),
    (
        "ignored call",
        "ignored function",
        "import numpy\n\n@ignore\ndef numpyFunc():\n    numpy.mean([1, 2])\n\nnumpyFunc()\n",
    ),
    (
        "ignored call in hat",
        "ignored function",
        "import numpy\n\n@ignore\ndef numpyFunc():\n    numpy.mean([1, 2])\n\n@kitty.green_flag\ndef start():\n    numpyFunc()\n",
    ),
    (
        "ragged",
        "rectangular",
        "grid = [[1, 2], [3]]\n",
    ),
    (
        "ragged runtime",
        "rectangular",
        "def build():\n    grid = [[1, 2], [3]]\n",
    ),
    (
        "range step",
        "range step cannot be 0",
        "for i in range(3, 0, 0):\n    pass\n",
    ),
    (
        "empty range",
        "unknown name",
        "import kitty\nfor i in range(0):\n    pass\nkitty.say(i)\n",
    ),
    (
        "tuple item",
        "tuple cannot be changed",
        "point = (1, 2)\npoint[0] = 9\n",
    ),
    (
        "block return",
        "return belongs",
        "import kitty\n\n@kitty.block\ndef show():\n    return 1\n",
    ),
    (
        "star args",
        "pass at most",
        "def total(first, *args):\n    return first\n\ntotal(0, 1, 2, 3, 4, 5, 6, 7, 8, 9)\n",
    ),
    (
        "kwargs",
        "pass at most",
        "def show(**kwargs):\n    return kwargs['a']\n\nshow(a=1, b=2, c=3, d=4, e=5)\n",
    ),
    (
        "format spec",
        "f-string format specs",
        "import kitty\nn = 1\nkitty.say(f'{n:.2f}')\n",
    ),
    (
        "slice assign",
        "slice assignment",
        "items = [1, 2, 3]\nitems[0:2] = [9]\n",
    ),
    (
        "break",
        "break is outside",
        "break\n",
    ),
    (
        "continue",
        "continue is outside",
        "continue\n",
    ),
    (
        "rank",
        "dimensions",
        "grid = [[1, 2], [3, 4]]\ngrid = [[[1], [2]], [[3], [4]]]\n",
    ),
    (
        "rows of different lengths",
        "every row of a grid has the same length",
        "def build(n):\n    grid = [[0] * r for r in range(n)]\n",
    ),
    (
        "rows made different",
        "every row of a grid has the same length",
        "def build(n):\n    grid = [[c for c in range(4) if c > r] for r in range(n)]\n",
    ),
    (
        "rows written different",
        "rectangular",
        "def build():\n    grid = [[0] * 2, [0] * 3]\n",
    ),
    (
        "same row again",
        "every row would be the same list",
        "def build(n):\n    grid = [[0] * 3] * n\n",
    ),
    (
        "list in a grid name",
        "dimensions",
        "def build():\n    grid = [[0] * 3 for r in range(2)]\n    grid = [1, 2]\n",
    ),
    (
        "item in a grid",
        "dimensions",
        "def build():\n    grid = [[0] * 3 for r in range(2)]\n    grid.append(5)\n",
    ),
    (
        "grid param",
        "dimensions",
        "def paint(grid):\n    grid[0][1] = 8\n\nitems = [1, 2, 3, 4]\npaint(items)\n",
    ),
    (
        "positional",
        "without /",
        "def add(a, /, b):\n    return a + b\n",
    ),
    (
        "mixed return",
        "same kind",
        "def bad(n):\n    if n == 0:\n        items = []\n        return items\n    return 1\n",
    ),
    (
        "return width",
        "same number",
        "def bad(n):\n    if n:\n        return 1, 2\n    return 1\n",
    ),
    (
        "div zero",
        "division by zero",
        "n = 1 / 0\n",
    ),
    (
        "set item",
        "set has no positions",
        "seen = {1, 2}\nseen[0] = 3\n",
    ),
    (
        "text item",
        "text cannot be changed",
        "word = 'hi'\nword[0] = 'H'\n",
    ),
    (
        "unknown block",
        "unknown Scratch block",
        "import kitty\nkitty.not_a_block()\n",
    ),
    ("raise uncaught", "nothing catches this raise", "try:\n    raise Exception('x')\nfinally:\n    pass\n"),
    ("yield in script", "an event script cannot yield", "import kitty\n\n@kitty.green_flag\ndef go():\n    yield 1\n"),
    ("yield value", "on a line of its own", "def count():\n    x = yield 1\n"),
    ("yield return", "Write return on its own", "def count():\n    yield 1\n    return 2\n"),
    ("yield widths", "the same number of values", "def count():\n    yield 1\n    yield 1, 2\n\nfor n in count():\n    pass\n"),
    ("yield list", "not a list", "def count():\n    items = [1]\n    yield items\n\nfor n in count():\n    pass\n"),
    ("generator length", "has no length", "import kitty\n\ndef count():\n    yield 1\n\nkitty.say(len(count()))\n"),
    ("generator index", "has no indexes", "import kitty\n\ndef count():\n    yield 1\n\nkitty.say(count()[0])\n"),
    ("next of a list", "next takes a generator", "import kitty\nitems = [1]\nkitty.say(next(items))\n"),
    ("async value", "does not give back a value", "import kitty\n\nasync def jump():\n    kitty.move(1)\n\nn = 0\nn += jump()\n"),
    ("async return", "does not give back a value", "async def jump():\n    return 1\n"),
    ("async list", "A list cannot be sent", "import kitty\nitems = [1]\n\nasync def show(n):\n    kitty.say(n)\n\nshow(items)\n"),
    ("async for", "write for without async", "async def go():\n    async for n in range(3):\n        pass\n"),
    ("await a value", "await takes a call", "async def go():\n    n = 1\n    await n\n"),
    ("del step", "takes no step", "items = [1, 2, 3]\ndel items[::2]\n"),
    ("del tuple item", "tuple cannot be changed", "point = (1, 2)\ndel point[0]\n"),
    ("del set item", "discard", "seen = {1, 2}\ndel seen[0]\n"),
    ("int text", "invalid literal", "n = int('abc')\n"),
    ("int base", "A base needs text in quotes", "word = 'ff'\nn = 0\nn += int(word, 16)\n"),
    ("int list", "not a list", "items = [1, 2]\nn = 0\nn += int(items)\n"),
    ("str list", "Join a list", "items = [1, 2]\nn = 0\nn += str(items)\n"),
    ("str math", "is text. Text works with + only", "n = 5\nn = str(n) * 3\n"),
    ("float nan", "no nan", "n = float('nan')\n"),
    ("chr text", "chr('a') does not work in Python", "n = chr('a')\n"),
    ("chr range", "not in range", "n = chr(1114112)\n"),
    ("bits of a list", "not on a list, a set, or a dictionary", "items = [1, 2]\nn = 0\nn += items & 3\n"),
    ("bits of a set", "not on a list, a set, or a dictionary", "seen = {1, 2}\nn = 3\nn |= seen\n"),
    ("bits of text", "Text works with + only", "n = 5\nn = str(n) & 3\n"),
    ("bits of a fraction", "works on whole numbers", "n = 5\nn = n | 1.5\n"),
    ("shift below zero", "a number of places from 0 to 1023", "n = 5\nn = n << -1\n"),
    ("shift too far", "a number of places from 0 to 1023", "n = 5\nn = n >> 5000\n"),
]


def green_flags(sb3):
    with zipfile.ZipFile(sb3) as archive:
        project = json.loads(archive.read("project.json"))
    counts = {}
    vm = project.get("meta", {}).get("vm")
    for target in project["targets"]:
        count = 0
        blocks = target.get("blocks", {})
        for block in blocks.values():
            if (
                isinstance(block, dict)
                and block.get("opcode") == "event_whenflagclicked"
                and block.get("parent") is None
            ):
                count += 1
        counts[target["name"]] = count
    return vm, counts


def compile_cli_aliases():
    failures = []
    if os.name == "nt":
        cli._ensure_windows_launchers()
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            launcher_dir = Path(local_app_data) / "Microsoft" / "WindowsApps"
            for name in ("kitty.cmd", "kitty-build.cmd", "kitty-decomp.cmd"):
                if not (launcher_dir / name).is_file():
                    failures.append(f"{name}: Windows launcher was not created")
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    script = TMP / "game.py"
    script.write_text(
        "import kitty\n@kitty.green_flag\ndef start():\n    kitty.say(\"alias\")\n",
        encoding="utf-8",
    )
    for alias in ("build", "compile", "comp"):
        output = TMP / f"{alias}.sb3"
        code = cli.main([alias, str(script), "-o", str(output)])
        if code != 0:
            failures.append(f"{alias}: CLI returned {code}")
        elif not output.is_file():
            failures.append(f"{alias}: output was not created")
    shutil.rmtree(TMP, ignore_errors=True)
    return failures


def compile_ignored():
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    folder = TMP / "ignored"
    folder.mkdir()
    cases = [
        "import numpy\n\n@ignore\ndef numpyFunc():\n    return numpy.mean([1, 2])\n",
        "import numpy\n\n@ignore()\ndef numpyFunc():\n    return numpy.mean([1, 2])\n",
        "import kitty\nimport numpy\n\n@kitty.ignore\ndef numpyFunc():\n    return numpy.mean([1, 2])\n",
    ]
    for number, source in enumerate(cases):
        script = folder / f"case{number}.py"
        script.write_text(source, encoding="utf-8")
        output = folder / f"case{number}.sb3"
        warnings = []
        try:
            comp(script, output, warnings)
            if not any("numpy imported and cannot be compiled" in warning for warning in warnings):
                failures.append(f"ignored case {number}: missing numpy import warning")
        except CompileError as exc:
            failures.append(f"ignored case {number}: {exc}")
    shutil.rmtree(TMP, ignore_errors=True)
    return failures


# Each loop test runs blocks before it can be read. Those blocks must run
# again inside the loop, or the loop keeps reading its first answer.
LOOP_TESTS = [
    (
        "while in",
        'import kitty\nitems = ["a"]\n\n@kitty.green_flag\ndef start():\n'
        '    while "z" not in items:\n        items.append("z")\n',
    ),
    (
        "while call",
        "import kitty\nn = 0\n\ndef big(v):\n    return v > 10\n\n@kitty.green_flag\ndef start():\n"
        "    global n\n    while not big(n):\n        n += 1\n",
    ),
    (
        "repeat_until in",
        'import kitty\nitems = ["a"]\n\n@kitty.green_flag\ndef start():\n'
        '    with kitty.repeat_until("z" in items):\n        items.append("z")\n',
    ),
    (
        "wait_until in",
        'import kitty\nitems = ["a"]\n\n@kitty.green_flag\ndef start():\n'
        '    kitty.wait_until("z" in items)\n',
    ),
]


def _subtree(blocks, block_id, follow_next):
    found = []
    stack = [block_id]
    while stack:
        current = stack.pop()
        if not isinstance(current, str) or current not in blocks:
            continue
        found.append(blocks[current])
        if follow_next:
            stack.append(blocks[current].get("next"))
        for value in blocks[current].get("inputs", {}).values():
            if isinstance(value, list) and len(value) > 1:
                stack.append(value[1])
    return found


def _loop_rereads_test(sb3):
    with zipfile.ZipFile(sb3) as archive:
        project = json.loads(archive.read("project.json"))
    for target in project["targets"]:
        blocks = target.get("blocks", {})
        for block in blocks.values():
            if not isinstance(block, dict) or block.get("opcode") != "control_repeat_until":
                continue
            condition = block.get("inputs", {}).get("CONDITION", [None, None])[1]
            body = block.get("inputs", {}).get("SUBSTACK", [None, None])[1]
            read = {
                item["fields"]["VARIABLE"][0]
                for item in _subtree(blocks, condition, False)
                if item.get("opcode") == "data_variable"
            }
            written = {
                item["fields"]["VARIABLE"][0]
                for item in _subtree(blocks, body, True)
                if item.get("opcode") == "data_setvariableto"
            }
            if read & written:
                return True
    return False


def compile_loop_tests():
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        for name, source in LOOP_TESTS:
            folder = TMP / name.replace(" ", "_")
            folder.mkdir()
            script = folder / "case.py"
            script.write_text(source, encoding="utf-8")
            output = folder / "case.sb3"
            try:
                comp(script, output)
            except CompileError as exc:
                failures.append(f"{name}: {exc}")
                continue
            if not _loop_rereads_test(output):
                failures.append(f"{name}: the loop test is worked out once, before the loop")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def _png(width, height):
    """A plain white PNG of this size."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = (b"\x00" + b"\xff\xff\xff" * width) * height
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def _jpg_header(width, height, orientation=1):
    """The start of a JPEG, with an EXIF orientation: enough for the compiler to read its size."""
    tiff = b"II*\x00" + struct.pack("<IH", 8, 1) + struct.pack("<HHIHH", 0x0112, 3, 1, orientation, 0) + struct.pack("<I", 0)
    exif = b"Exif\x00\x00" + tiff
    frame = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    return (
        b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif
        + b"\xff\xc0" + struct.pack(">H", len(frame) + 2) + frame + b"\xff\xd9"
    )


IMAGE_FILES = {
    "wide.png": lambda: _png(100, 60),
    "odd.png": lambda: _png(5, 3),
    "huge.png": lambda: _png(500, 10),
    "photo.jpg": lambda: _jpg_header(120, 80),
    "turned.jpg": lambda: _jpg_header(120, 80, orientation=6),
    "really-png.jpg": lambda: _png(10, 10),
    "box.svg": lambda: b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="-10 0 64 32"/>',
    "sized.svg": lambda: b'<svg xmlns="http://www.w3.org/2000/svg" width="40px" height="20"/>',
    "bare.svg": lambda: b'<svg xmlns="http://www.w3.org/2000/svg"/>',
    "cat.gif": lambda: b"GIF89a" + bytes(20),
    "ping.wav": lambda: b"RIFF\x04\x00\x00\x00WAVE",
}

# (script name, declaration, expected costume fields; None means the field is left out)
IMAGE_COSTUMES = [
    ("case", 'kitty.costume("wide.png")', {"dataFormat": "png", "bitmapResolution": 1, "rotationCenterX": 50, "rotationCenterY": 30}),
    ("case", 'kitty.costume("wide.png", resolution=2)', {"bitmapResolution": 2, "rotationCenterX": 50, "rotationCenterY": 30}),
    ("case", 'kitty.costume("odd.png")', {"rotationCenterX": 2.5, "rotationCenterY": 1.5}),
    ("case", 'kitty.costume("photo.jpg")', {"dataFormat": "jpg", "rotationCenterX": 60, "rotationCenterY": 40}),
    ("case", 'kitty.costume("turned.jpg")', {"rotationCenterX": 40, "rotationCenterY": 60}),
    ("case", 'kitty.costume("really-png.jpg")', {"dataFormat": "png", "rotationCenterX": 5}),
    ("case", 'kitty.costume("box.svg")', {"dataFormat": "svg", "bitmapResolution": 1, "rotationCenterX": 22, "rotationCenterY": 16}),
    ("case", 'kitty.costume("sized.svg")', {"rotationCenterX": 20, "rotationCenterY": 10}),
    ("case", 'kitty.costume("bare.svg")', {"rotationCenterX": None, "rotationCenterY": None}),
    ("case", 'kitty.costume("wide.png", center=(1, 2.5))', {"rotationCenterX": 1, "rotationCenterY": 2.5}),
    ("case", 'kitty.costume("bare.svg", center=(7, 8))', {"rotationCenterX": 7, "rotationCenterY": 8}),
    ("stage", 'kitty.backdrop("wide.png", name="field")', {"name": "field", "rotationCenterX": 50, "rotationCenterY": 30}),
]

# (declaration, text that must be in the error)
IMAGE_REJECTS = [
    ('kitty.costume("cat.gif")', "svg, png, or jpg"),
    ('kitty.costume("wide.png", resolution=3)', "resolution is 1 or 2"),
    ('kitty.costume("box.svg", resolution=2)', "resolution is for png and jpg"),
    ('kitty.sound("ping.wav", resolution=2)', "resolution and center belong on a costume"),
    ('kitty.costume("wide.png", center=5)', "center is two numbers"),
]

# (declaration, text that must be in a warning, or None for no warning)
IMAGE_WARNINGS = [
    ('kitty.costume("huge.png")', "500 x 10, bigger than the 480 x 360 stage"),
    ('kitty.costume("huge.png", resolution=2)', None),
    ('kitty.costume("bare.svg")', "no viewBox"),
    ('kitty.costume("bare.svg", center=(7, 8))', None),
    ('kitty.costume("box.svg")', None),
]


def _image_case(folder, script_name, line):
    folder.mkdir()
    for name, make in IMAGE_FILES.items():
        (folder / name).write_bytes(make())
    script = folder / f"{script_name}.py"
    script.write_text(f"import kitty\n{line}\n", encoding="utf-8")
    output = folder / "case.sb3"
    warnings = []
    comp(script, output, warnings)
    with zipfile.ZipFile(output) as archive:
        project = json.loads(archive.read("project.json"))
    target = next(item for item in project["targets"] if item["isStage"] == (script_name == "stage"))
    return target["costumes"][0], warnings


def compile_images():
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    count = 0

    def folder():
        nonlocal count
        count += 1
        return TMP / f"image{count}"

    try:
        for script_name, line, expected in IMAGE_COSTUMES:
            try:
                costume, _warnings = _image_case(folder(), script_name, line)
            except CompileError as exc:
                failures.append(f"{line}: {exc}")
                continue
            for key, want in expected.items():
                if costume.get(key) != want:
                    failures.append(f"{line}: {key} is {costume.get(key)!r}, expected {want!r}")
        for line, needle in IMAGE_REJECTS:
            try:
                _image_case(folder(), "case", line)
            except CompileError as exc:
                if needle not in str(exc):
                    failures.append(f"{line}: expected {needle!r} in {exc}")
            else:
                failures.append(f"{line}: compiled, but it must be rejected")
        for line, needle in IMAGE_WARNINGS:
            try:
                _costume, warnings = _image_case(folder(), "case", line)
            except CompileError as exc:
                failures.append(f"{line}: {exc}")
                continue
            if needle is None and warnings:
                failures.append(f"{line}: unexpected warning {warnings}")
            elif needle is not None and not any(needle in warning for warning in warnings):
                failures.append(f"{line}: expected a warning with {needle!r}, got {warnings}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


NATIVE = ROOT / "tests" / "native.sb3"


def _project_json(sb3):
    with zipfile.ZipFile(sb3) as archive:
        return json.loads(archive.read("project.json"))


def _proccodes_unique(project):
    """Scratch finds a custom block by its proccode, so two definitions must not share one."""
    problems = []
    for target in project["targets"]:
        codes = [
            block["mutation"]["proccode"]
            for block in target["blocks"].values()
            if isinstance(block, dict) and block.get("opcode") == "procedures_prototype"
        ]
        for code in sorted({code for code in codes if codes.count(code) > 1}):
            problems.append(f"{target['name']}: two custom blocks are both {code!r}")
    return problems


def _names(target):
    """Variable and list names the script chose. Kitty's own start with a dot."""
    found = {("var", item[0]) for item in target["variables"].values()}
    found |= {("list", item[0]) for item in target["lists"].values()}
    return {item for item in found if not item[1].startswith(".")}


# What Scratch 3.0 loads and Kitty leaves out: blocks that do nothing, and two menus of old blocks.
IDLE_BLOCKS = {
    "sound_beats_menu", "sound_effects_menu",
    "motion_scroll_right", "motion_scroll_up", "motion_align_scene", "motion_xscroll", "motion_yscroll",
    "looks_hideallsprites", "looks_setstretchto", "looks_changestretchby", "sensing_userid",
    "coreExample_exampleWithInlineImage",
}
# The blocks that Kitty takes straight from Python, or from a hidden or hacked block, as decomp must write them.
HIDDEN_LINES = [
    'kitty.play_drum("snare drum", 0.25)', "kitty.rest(0.25)", "kitty.play_note(60, 0.25)", 'kitty.set_instrument("flute")',
    "kitty.set_tempo(90)", "kitty.change_tempo(10)", "kitty.say(kitty.tempo())", "kitty.play_midi_drum(38, 0.25)",
    "kitty.set_midi_instrument(74)", "kitty.increment_counter()", "kitty.clear_counter()", "kitty.say(kitty.counter())",
    "kitty.say(kitty.stage_name())", 'kitty.turn_video("on flipped")', "kitty.set_video_transparency(20)",
    'kitty.say(kitty.video("motion", "stage"))', 'kitty.say(kitty.video("direction", "sprite"))', "kitty.set_pen_hue(100)",
    "kitty.set_pen_shade(20)", "kitty.change_pen_shade(5)", "kitty.change_pen_color(5)", 'kitty.wedo_motor_on_for("motor", 1)',
    'kitty.wedo_motor_on("motor a")', 'kitty.wedo_motor_off("all motors")', 'kitty.wedo_motor_power("motor b", 50)',
    'kitty.wedo_motor_direction("motor", "that way")', "kitty.wedo_light(50)", "kitty.wedo_note(60, 0.5)",
    "kitty.say(kitty.wedo_distance())", 'kitty.say(kitty.wedo_tilt_angle("up"))', "with kitty.while_(kitty.loud()):",
    "with kitty.while_(kitty.is_turbowarp()):", "with kitty.while_(kitty.is_compiled()):", 'with kitty.while_(kitty.wedo_tilted("any")):',
    "with kitty.for_each(lap, 3):", "with kitty.all_at_once():", 'kitty.point_towards("random direction")',
    'kitty.stop("other scripts in stage")', 'kitty.switch_costume("previous costume")', 'kitty.say(kitty.key_pressed("/"))',
]
HIDDEN_HATS = [
    '@kitty.when_touching("edge")', '@kitty.when_touching("mouse-pointer")', '@kitty.when_touching("Cat")', "@kitty.when_video_motion(10)",
    '@kitty.when_wedo_distance("<", 5)', '@kitty.when_wedo_tilted("up")', '@kitty.when_key("/")',
]


def _engine_blocks():
    """Every block that the Scratch engine in kitty_player runs, from its own code."""
    import re

    engine = (ROOT / "kitty_player" / "vendor" / "scratch-vm.js").read_text(encoding="utf-8")
    found = set(re.findall(r"^\s+((?:motion|looks|sound|event|control|sensing|operator|data)_\w+): this\.", engine, re.M))
    for name, start in (
        ("pen", "\nclass Scratch3PenBlocks {"), ("music", "\nclass Scratch3MusicBlocks {"), ("wedo2", "\nclass Scratch3WeDo2Blocks {"),
        ("videoSensing", "\nclass Scratch3VideoSensingBlocks {"), ("coreExample", "\nclass Scratch3CoreExample {"),
    ):
        code = engine[engine.index(start):]
        found.update(f"{name}_{item}" for item in re.findall(r"opcode: '(\w+)'", code[:code.index("module.exports")]))
    return found


def compile_hidden():
    """Every block that Scratch runs has a Kitty name, the editor knows it, and decomp writes it back the same."""
    import decomp
    import kitty

    failures = []
    opcodes = _engine_blocks()
    known = (ROOT / "comp.py").read_text(encoding="utf-8") + (ROOT / "kitty.py").read_text(encoding="utf-8")
    missing = sorted(item for item in opcodes - IDLE_BLOCKS if f'"{item}"' not in known)
    if len(opcodes) < 150 or missing:
        failures.append(f"hidden blocks: of {len(opcodes)} blocks in the engine, Kitty has no {missing}")
    types = (ROOT / "kitty.pyi").read_text(encoding="utf-8")
    untyped = [name for name in kitty.BLOCKS if f"\ndef {name}(" not in types or f"\n    def {name}(self" not in types]
    if untyped:
        failures.append(f"hidden blocks: kitty.pyi has no {untyped}")
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        folder = TMP / "first"
        folder.mkdir()
        lines = ["import kitty", "lap = 0", "", "@kitty.green_flag", "def go():"]
        for line in HIDDEN_LINES:
            lines.append(f"    {line}")
            if line.endswith(":"):
                lines.append("        kitty.move(1)")
        for number, hat in enumerate(HIDDEN_HATS):
            lines.extend(["", hat, f"def hat{number}():", f"    kitty.move({number})"])
        (folder / "Dog.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
        start = 'kitty.start_with(video="off", video_transparency=20)'
        (folder / "stage.py").write_text(f"import kitty\n{start}\n", encoding="utf-8")
        built = comp(folder, TMP / "first.sb3")
        warnings = []
        decomp.decomp(built, TMP / "second", warnings)
        if warnings:
            failures.append(f"hidden blocks: decomp warned {warnings}")
        text = (TMP / "second" / "Dog.py").read_text(encoding="utf-8")
        failures.extend(f"hidden blocks: decomp did not write {line}" for line in HIDDEN_LINES + HIDDEN_HATS if line not in text)
        if start not in (TMP / "second" / "stage.py").read_text(encoding="utf-8"):
            failures.append("hidden blocks: decomp lost how the video starts")
        projects = [_project_json(built), _project_json(comp(TMP / "second", TMP / "second.sb3"))]
        extensions = [sorted(project["extensions"]) for project in projects]
        if extensions != [["coreExample", "music", "pen", "videoSensing", "wedo2"]] * 2:
            failures.append(f"hidden blocks: the extensions are {extensions}")
        counts = [
            sorted((block["opcode"], json.dumps([value[0] for value in block["fields"].values()]))
                   for target in project["targets"] for block in target["blocks"].values())
            for project in projects
        ]
        if counts[0] != counts[1]:
            failures.append("hidden blocks: the rebuilt project has other blocks")
    except (CompileError, OSError, KeyError, ValueError) as exc:
        failures.append(f"hidden blocks: {type(exc).__name__}: {exc}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def compile_decomp():
    """kitty decomp writes a Kitty project that kitty build turns back into the same project."""
    import decomp

    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        original = _project_json(SUITE)
        failures.extend(_proccodes_unique(original))
        folder = TMP / "suite"
        if cli.main(["decomp", str(SUITE), str(folder)]) != 0:
            return failures + ["kitty decomp tests/suite.sb3 failed"]
        for name in ("Assets", "Sounds", "stage.py", "suite.py", "felix.py", "blocksAsText.txt"):
            if not (folder / name).exists():
                failures.append(f"decomp suite: {name} is missing")
        try:
            decomp.decomp(SUITE, folder)
        except FileExistsError:
            pass
        else:
            failures.append("decomp suite: wrote into a folder that already had files")
        rebuilt = _project_json(comp(folder, TMP / "suite.sb3"))
        failures.extend(_proccodes_unique(rebuilt))
        before = {target["name"]: target for target in original["targets"]}
        after = {target["name"]: target for target in rebuilt["targets"]}
        if set(before) != set(after):
            failures.append(f"decomp suite: sprites {sorted(before)} became {sorted(after)}")
        for name in set(before) & set(after):
            if [c["name"] for c in before[name]["costumes"]] != [c["name"] for c in after[name]["costumes"]]:
                failures.append(f"decomp suite: {name} costumes changed")
            missing = _names(before[name]) - _names(after[name])
            if missing:
                failures.append(f"decomp suite: {name} lost {sorted(missing)}")

        warnings = []
        folder = TMP / "native"
        decomp.decomp(NATIVE, folder, warnings)
        expected = ["cloud variable '☁ odd' was 'hi'", "text2speech_setVoiceBlock has no Kitty block"]
        if len(warnings) != len(expected) or not all(any(e in w for w in warnings) for e in expected):
            failures.append(f"decomp native: warnings were {warnings}")
        # A cloud variable stays one: the stage declares it, and so does each sprite that uses it.
        # Text that is a number keeps every digit. Other text starts at 0: Scratch's cloud keeps numbers only.
        declared = [("stage.py", 'high = kitty.variable("high", 7, cloud=True)'),
                    ("stage.py", 'code = kitty.variable("code", "0042", cloud=True)'),
                    ("stage.py", 'odd = kitty.variable("odd", 0, cloud=True)'),
                    ("Helper.py", 'high = kitty.variable("high", 7, cloud=True)')]
        for file_name, line in declared:
            if line not in (folder / file_name).read_text(encoding="utf-8"):
                failures.append(f"decomp native: {file_name} has no {line!r}")
        hero_source = (folder / "Hero.py").read_text(encoding="utf-8")
        for line in ("@kitty.block(warp=False)", 'bag.insert(0, "first")', "elif score == 0:", "log.append(bag[1])",
                     'kitty.join("007", "1.50")', "kitty.costume(\"Assets/hero.svg\", center=(10, 20))",
                     'kitty.play_drum("snare drum", 0.25)'):
            if line not in hero_source:
                failures.append(f"decomp native: Hero.py has no {line!r}")
        rebuilt = _project_json(comp(folder, TMP / "native.sb3"))
        failures.extend(_proccodes_unique(rebuilt))
        targets = {target["name"]: target for target in rebuilt["targets"]}
        checks = [
            ("Hero", "x", -100), ("Hero", "y", 50), ("Hero", "size", 80), ("Hero", "direction", 45),
            ("Hero", "rotationStyle", "left-right"), ("Hero", "draggable", True), ("Hero", "volume", 60),
            ("Hero", "currentCostume", 1), ("Hero", "layerOrder", 2), ("Helper", "visible", False),
            ("Helper", "layerOrder", 1), ("Stage", "currentCostume", 1), ("Stage", "tempo", 90), ("Stage", "volume", 80),
        ]
        for name, key, want in checks:
            if targets.get(name, {}).get(key) != want:
                failures.append(f"decomp native: {name} {key} is {targets.get(name, {}).get(key)!r}, expected {want!r}")
        costumes = [(c["name"], c["bitmapResolution"], c.get("rotationCenterX"), c.get("rotationCenterY"))
                    for c in targets["Hero"]["costumes"]]
        if costumes != [("hero", 1, 10, 20), ("small", 2, 5, 5)]:
            failures.append(f"decomp native: Hero costumes are {costumes}")
        walk = [block["mutation"]["warp"] for block in targets["Hero"]["blocks"].values()
                if isinstance(block, dict) and block.get("opcode") == "procedures_prototype"
                and block["mutation"]["proccode"].startswith("walk steps fast")]
        if not walk or any(str(warp).lower() != "false" for warp in walk):
            failures.append(f"decomp native: walk runs without screen refresh ({walk})")
        clouds = {target["name"]: sorted(item for item in target["variables"].values() if item[0].startswith("☁"))
                  for target in rebuilt["targets"]}
        want = [["☁ code", "0042", True], ["☁ high", 7, True], ["☁ odd", 0, True]]
        if clouds != {"Stage": want, "Helper": [], "Hero": []}:
            failures.append(f"decomp native: the cloud variables were rebuilt as {clouds}, expected {want} on the stage only")
        shown = sorted(monitor["params"].get("VARIABLE") or monitor["params"].get("LIST") for monitor in rebuilt["monitors"])
        if shown != ["bag", "score"]:
            failures.append(f"decomp native: monitors are {shown}")
    except (CompileError, OSError, KeyError, ValueError) as exc:
        failures.append(f"decomp: {type(exc).__name__}: {exc}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


# Each case is a dict of file name to source. A string expect is text that must be in the error.
LANGUAGE_CASES = [
    (
        "shared across files",
        {"stage.py": "import kitty\nscore = 5\n",
         "cat.py": "import kitty\nscore = kitty.variable('score', 5, shared=True)\n\n@kitty.green_flag\ndef go():\n    global score\n    score += 1\n"},
        None,
    ),
    (
        "shared mismatch",
        {"stage.py": "import kitty\nscore = 5\n", "cat.py": "import kitty\nscore = kitty.variable('score', 6, shared=True)\n"},
        "starts at",
    ),
    (
        "inner block name",
        {"cat.py": "import kitty\n\ndef greet(name):\n    kitty.say(name)\n\ndef greet_run(name, other):\n    kitty.say(other)\n\n"
                   "@kitty.green_flag\ndef go():\n    greet('a')\n    greet_run('b', 'c')\n"},
        None,
    ),
    (
        "start_with",
        {"cat.py": "import kitty\nkitty.start_with(x=-10, y=20, visible=False, size=50, layer=1)\n"},
        None,
    ),
    ("start_with key", {"cat.py": "import kitty\nkitty.start_with(speed=3)\n"}, "start_with on a sprite takes"),
    ("start_with stage", {"stage.py": "import kitty\nkitty.start_with(x=3)\n"}, "start_with on the stage takes"),
    ("start_with costume", {"cat.py": "import kitty\nkitty.start_with(costume='nope')\n"}, "is not a costume"),
    (
        "cloud",
        {"stage.py": "import kitty\nscore = 3\nhigh = kitty.variable('high', 0, cloud=True)\nbest = kitty.variable('☁ best', 5, cloud=True)\n"
                     "code = kitty.variable('code', '0042', cloud=True)\n",
         "cat.py": "import kitty\nhigh = kitty.variable('high', 0, cloud=True)\nclicks = kitty.variable('clicks', 0, cloud=True)\n\n"
                   "@kitty.green_flag\ndef go():\n    global high, clicks\n    high += 1\n    clicks += 1\n"},
        None,
    ),
    (
        "cloud mismatch",
        {"stage.py": "import kitty\nhigh = kitty.variable('high', 0, cloud=True)\n",
         "cat.py": "import kitty\nhigh = kitty.variable('high', 0, shared=True)\n"},
        "Give it cloud=True in both files, or in neither",
    ),
    ("cloud text", {"stage.py": "import kitty\nname = kitty.variable('name', 'Ada', cloud=True)\n"}, "Scratch's cloud keeps numbers only"),
]


def _constant_vars(sb3):
    """Every variable and list the script named, with how it starts."""
    found = {}
    for target in _project_json(sb3)["targets"]:
        for name, value, *_cloud in [*target["variables"].values(), *target["lists"].values()]:
            found[name] = value
    return found


def compile_conversions():
    """int, float, str, and chr of a constant start a variable, and chr has the letters it needs."""
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        script = TMP / "cat.py"
        script.write_text(
            "import kitty\na = int('5')\nb = int(-3.7)\nc = int('ff', 16)\nd = float('2.50')\ne = float('-inf')\n"
            "f = str(5)\ng = str(True)\nh = chr(65)\ni = chr(128512)\nj = int(float('3.7'))\nk = int()\nl = str()\n"
            "m = kitty.variable('M', int('8'))\n\n@kitty.green_flag\ndef go():\n    kitty.say(chr(a + 60))\n",
            encoding="utf-8",
        )
        found = _constant_vars(comp(script, TMP / "out.sb3"))
        want = {"a": 5, "b": -3, "c": 255, "d": 2.5, "e": "-Infinity", "f": "5", "g": "True", "h": "A",
                "i": "\U0001f600", "j": 3, "k": 0, "l": "", "M": 8}
        for name, value in want.items():
            if found.get(name) != value:
                failures.append(f"convert: {name} starts at {found.get(name)!r}, expected {value!r}")
        # Scratch deletes character 8 from a project, which would move every later letter down by one.
        letters = found.get(".chr", "")
        if letters != "".join(chr(code) for code in range(9, 256)):
            failures.append(f"convert: the letters of chr are {letters!r}")

        # A function with one of these names is the one that runs, and @ignore code is not looked at.
        script.write_text(
            "import kitty\nn = 0\n\ndef chr(code):\n    return code + 1\n\n@ignore\ndef python_only():\n    return int('abc')\n\n"
            "@kitty.green_flag\ndef go():\n    global n\n    n = chr(4)\n",
            encoding="utf-8",
        )
        if ".chr" in _constant_vars(comp(script, TMP / "own.sb3")):
            failures.append("convert: chr did not call the file's own function")

        # The stage and a sprite can both use them.
        folder = TMP / "both"
        folder.mkdir()
        source = "import kitty\n\n@kitty.green_flag\ndef go():\n    kitty.say(chr(int(kitty.timer() * 2)) + str(kitty.timer() > 3))\n"
        (folder / "stage.py").write_text(source.replace("kitty.say(", "kitty.broadcast('x')\n    kitty.wait_until('a' == "), encoding="utf-8")
        (folder / "cat.py").write_text(source, encoding="utf-8")
        both = {target["name"]: [item[0] for item in target["variables"].values()] for target in _project_json(comp(folder, TMP / "both.sb3"))["targets"]}
        if any(names.count(".chr") != 1 for names in both.values()):
            failures.append(f"convert: the stage and the sprite have {both}")
    except CompileError as exc:
        failures.append(f"convert: {exc}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def compile_language():
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        for number, (name, files, expect) in enumerate(LANGUAGE_CASES):
            folder = TMP / f"case{number}"
            folder.mkdir()
            for file_name, source in files.items():
                (folder / file_name).write_text(source, encoding="utf-8")
            try:
                project = _project_json(comp(folder, folder / "out.sb3"))
            except CompileError as exc:
                if expect is None or expect not in str(exc):
                    failures.append(f"{name}: {exc}")
                continue
            if expect is not None:
                failures.append(f"{name}: compiled, but it must be rejected")
                continue
            failures.extend(f"{name}: {problem}" for problem in _proccodes_unique(project))
            targets = {target["name"]: target for target in project["targets"]}
            if name == "shared across files":
                stage_vars = [item[0] for item in targets["Stage"]["variables"].values()]
                if stage_vars.count("score") != 1 or targets["cat"]["variables"]:
                    failures.append(f"{name}: variables are {stage_vars} and {targets['cat']['variables']}")
            if name == "cloud":
                # Cloud variables live on the stage, named with a cloud, marked by a third item.
                got = sorted(targets["Stage"]["variables"].values())
                want = [["score", 3], ["☁ best", 5, True], ["☁ clicks", 0, True], ["☁ code", "0042", True], ["☁ high", 0, True]]
                if got != want or targets["cat"]["variables"]:
                    failures.append(f"{name}: variables are {got} and {targets['cat']['variables']}")
            if name == "start_with":
                cat = targets["cat"]
                got = (cat["x"], cat["y"], cat["visible"], cat["size"])
                if got != (-10, 20, False, 50):
                    failures.append(f"{name}: cat starts as {got}")

        # warp=False keeps screen refresh; a plain def runs without it, as before.
        folder = TMP / "warp"
        folder.mkdir()
        (folder / "cat.py").write_text(
            "import kitty\n\n@kitty.block(warp=False)\ndef walk():\n    kitty.move(1)\n\n"
            "def dash():\n    kitty.move(1)\n\n@kitty.green_flag\ndef go():\n    walk()\n    dash()\n"
            "    kitty.say(3.14159265358979)\n",
            encoding="utf-8",
        )
        project = _project_json(comp(folder / "cat.py", folder / "out.sb3"))
        blocks = project["targets"][1]["blocks"].values()
        for prefix, want in (("walk", "false"), ("dash", "true")):
            warps = {str(block["mutation"]["warp"]).lower() for block in blocks
                     if isinstance(block, dict) and block.get("opcode") in ("procedures_prototype", "procedures_call")
                     and block["mutation"]["proccode"].startswith(prefix)}
            if warps != {want}:
                failures.append(f"warp: {prefix} blocks have warp {warps}, expected {want}")
        said = [block["inputs"]["MESSAGE"][1][1] for block in blocks
                if isinstance(block, dict) and block.get("opcode") == "looks_say"]
        if said != ["3.14159265358979"]:
            failures.append(f"number text: say got {said}")

        # scratch.mit.edu keeps 10 cloud variables; more still build, with a warning.
        for count, warned in ((10, False), (11, True)):
            folder = TMP / f"clouds{count}"
            folder.mkdir()
            (folder / "stage.py").write_text(
                "import kitty\n" + "".join(f"c{n} = kitty.variable('c{n}', 0, cloud=True)\n" for n in range(count)),
                encoding="utf-8",
            )
            warnings = []
            project = _project_json(comp(folder, folder / "out.sb3", warnings))
            marked = sum(1 for item in project["targets"][0]["variables"].values() if item[2:] == [True])
            if marked != count or any("cloud variables" in warning for warning in warnings) != warned:
                failures.append(f"{count} cloud variables: {marked} marked, warnings {warnings}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def _cloud_listener(port, token, client):
    """A page's cloud connection: it collects what the server sends until the stream ends."""
    import http.client
    import threading

    got = {"status": None, "events": [], "ready": threading.Event()}

    def listen():
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            connection.request("GET", f"/cloud?token={token}&client={client}")
            response = connection.getresponse()
            got["status"] = response.status
            got["ready"].set()
            while line := response.fp.readline():
                if line.startswith(b"data: "):
                    got["events"].append(json.loads(line[6:]))
        except OSError:
            pass
        finally:
            got["ready"].set()
            connection.close()

    got["thread"] = threading.Thread(target=listen, daemon=True)
    got["thread"].start()
    got["ready"].wait(10)
    return got


def _check_cloud(project, port, get):
    """What one page sets in a cloud variable reaches the other pages, and only numbers get in."""
    import time

    failures = []
    a = _cloud_listener(port, project.token, "pageA")
    b = _cloud_listener(port, project.token, "pageB")
    if (a["status"], b["status"]) != (200, 200):
        return [f"player: /cloud returned {a['status']} and {b['status']}"]
    change = {"name": "☁ clicks", "value": "3"}
    status, _body = get(f"/cloud?token={project.token}&client=pageA", json.dumps(change).encode("utf-8"))
    if status != 204:
        failures.append(f"player: a cloud change returned {status}")
    refused = [
        ("text", {"name": "☁ clicks", "value": "abc"}, 400),
        ("too long", {"name": "☁ clicks", "value": "1" * 257}, 400),
        ("not a string", {"name": "☁ clicks", "value": 4}, 400),
        ("no cloud in the name", {"name": "clicks", "value": "4"}, 400),
    ]
    for label, body, want in refused:
        status, _body = get(f"/cloud?token={project.token}&client=pageA", json.dumps(body).encode("utf-8"))
        if status != want:
            failures.append(f"player: a cloud change with {label} returned {status}, expected {want}")
    for path in ("/cloud?token=wrong&client=pageA", "/cloud"):
        status, _body = get(path, json.dumps({"name": "☁ clicks", "value": "5"}).encode("utf-8"))
        if status != 403:
            failures.append(f"player: POST {path} returned {status}, expected 403")
    status, _body = get("/cloud?token=wrong")
    if status != 403:
        failures.append(f"player: GET /cloud with a wrong token returned {status}, expected 403")
    deadline = time.monotonic() + 10
    while not b["events"] and time.monotonic() < deadline:
        time.sleep(0.05)
    late = _cloud_listener(port, project.token, "pageC")
    while not late["events"] and time.monotonic() < deadline:
        time.sleep(0.05)
    project.cloud.close()  # ends every stream
    for listener in (a, b, late):
        listener["thread"].join(10)
    if b["events"] != [change]:
        failures.append(f"player: the other page got {b['events']}, expected {[change]}")
    if a["events"]:
        failures.append(f"player: the page that made the change got it back: {a['events']}")
    if late["events"] != [change]:
        failures.append(f"player: a page that came later got {late['events']}, expected {[change]}")
    if project.cloud.values != {"☁ clicks": "3"}:
        failures.append(f"player: the cloud holds {project.cloud.values}")
    return failures


def compile_player():
    """kitty run serves the player, the project, and the bundled Scratch runtime, and nothing else."""
    import hashlib
    import urllib.error
    import urllib.request

    import kitty_player

    failures = []
    for line in (kitty_player.VENDOR / "SOURCES.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].startswith("https://"):
            path = kitty_player.VENDOR / parts[0]
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != parts[1]:
                failures.append(f"player: vendor/{parts[0]} does not match SOURCES.txt")

    project = kitty_player.Project(SUITE, verbose=True)
    if not project.load():
        return failures + [f"player: suite.sb3 did not load: {project.error}"]
    server = kitty_player.serve(project)
    base = f"http://127.0.0.1:{server.server_port}"

    def get(path, data=None):
        request = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, b""

    try:
        # --verbose: the page reports with the token from /status; anything else is refused.
        lines = json.dumps(["player check"]).encode("utf-8")
        status, _body = get(f"/log?token={project.token}", lines)
        if status != 204:
            failures.append(f"player: /log with the token returned {status}")
        for path in ("/log?token=wrong", "/log"):
            status, _body = get(path, lines)
            if status != 403:
                failures.append(f"player: {path} returned {status}, expected 403")
        status, body = get("/chunks/fetch-worker.cd3a909d7b876aabf94a.js")
        if status != 200 or not body:
            failures.append(f"player: scratch-storage's worker returned {status}")
        status, page = get("/")
        if status != 200 or b"vendor/scratch-vm.js" not in page:
            failures.append(f"player: / returned {status}")
        status, body = get("/status")
        info = json.loads(body) if status == 200 else {}
        if info.get("title") != "suite.sb3" or not info.get("ready") or info.get("error"):
            failures.append(f"player: /status returned {status} {info}")
        status, body = get("/project.sb3")
        if status != 200 or body != SUITE.read_bytes():
            failures.append(f"player: /project.sb3 returned {status}")
        for name in ("scratch-vm.js", "scratch-audio.js", "licenses/scratch-vm.LICENSE"):
            status, body = get(f"/vendor/{name}")
            if status != 200 or body != (kitty_player.VENDOR / name).read_bytes():
                failures.append(f"player: /vendor/{name} returned {status}")
        for path in ("/vendor/../__init__.py", "/vendor/%2e%2e/__init__.py", "/../LICENSE", "/nothing"):
            status, _body = get(path)
            if status != 404:
                failures.append(f"player: {path} returned {status}, expected 404")
        failures.extend(_check_cloud(project, server.server_port, get))
    finally:
        project.cloud.close()
        server.shutdown()
        server.server_close()

    # kitty run plays .sb3 files only, and checks that a file is one before it serves it.
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        (TMP / "cat.py").write_text("import kitty\n", encoding="utf-8")
        (TMP / "fake.sb3").write_text("not a zip", encoding="utf-8")
        for source in (TMP / "cat.py", TMP, TMP / "fake.sb3", TMP / "missing.sb3"):
            if kitty_player.main([str(source), "--no-browser"]) != 1:
                failures.append(f"player: kitty run {source.name} did not refuse it")
        fake = kitty_player.Project(TMP / "fake.sb3")
        if fake.load() or "is not a Scratch .sb3 file" not in (fake.error or ""):
            failures.append(f"player: a file that is not an .sb3 reported {fake.error!r}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def _proccodes(project):
    codes = []
    for target in project["targets"]:
        for block in target["blocks"].values():
            if isinstance(block, dict) and block.get("opcode") == "procedures_prototype":
                codes.append(block["mutation"]["proccode"])
    return codes


def _resource_ids(project):
    found = []
    for target in project["targets"]:
        found.extend(target.get("variables", {}))
        found.extend(target.get("lists", {}))
        found.extend(target.get("broadcasts", {}))
        found.extend(target.get("blocks", {}))
    return [item for item in found if isinstance(item, str)]


def compile_lean():
    """--lean drops the per-call frame, unless --recursion or --pause asks to keep it."""
    import re
    from comp import _short_id

    failures = []
    made = [_short_id(number) for number in range(1, 5000)]
    if len(set(made)) != len(made) or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,2}", item) for item in made):
        failures.append("lean: short ids are not unique 1-3 character ids")
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        script = TMP / "cat.py"
        script.write_text(
            "import kitty\n"
            "def double(n):\n"
            "    total = n * 2\n"
            "    return total\n"
            "def factorial(n):\n"
            "    if n < 2:\n"
            "        return 1\n"
            "    return n * factorial(n - 1)\n"
            "def nap():\n"
            "    kitty.wait(0.1)\n"
            "def poke():\n"
            "    nap()\n"
            "def pure(n):\n"
            "    return n + 1\n"
            "@kitty.block(warp=False)\n"
            "def walk():\n"
            "    kitty.move(1)\n"
            "@kitty.green_flag\ndef start():\n"
            "    kitty.say(double(4))\n",
            encoding="utf-8",
        )
        try:
            comp(script, TMP / "plain.sb3", lean=True)
            failures.append("lean: a recursive function compiled without --recursion")
        except CompileError as exc:
            text = str(exc)
            if "factorial" not in text or "--recursion" not in text:
                failures.append(f"lean recursion: {exc}")
            if "nap" not in text or "--pause" not in text:
                failures.append(f"lean pause: {exc}")
            if "poke" not in text:
                failures.append(f"lean pause caller: {exc}")
        try:
            comp(script, TMP / "flags.sb3", recursion=True)
            failures.append("lean: --recursion compiled without --lean")
        except CompileError as exc:
            if "--lean" not in str(exc):
                failures.append(f"lean flags: {exc}")
        if cli.main(["build", "--recursion", str(script), "-o", str(TMP / "cli.sb3")]) == 0:
            failures.append("lean: kitty build --recursion succeeded without --lean")

        plain = _project_json(comp(script, TMP / "framed.sb3"))
        if not any(re.fullmatch(r"[blvc][0-9]{18}", item) for item in _resource_ids(plain)):
            failures.append("lean: the normal build no longer uses long ids")
        if not any(code.startswith("double run") for code in _proccodes(plain)):
            failures.append("lean: the normal build no longer frames double")

        allowed = _project_json(comp(
            script, TMP / "allowed.sb3", lean=True, recursion=True, pause=True,
        ))
        codes = _proccodes(allowed)
        sprite = next(target for target in allowed["targets"] if target["name"] == "cat")
        names = {item[0] for item in sprite["variables"].values()}
        lists = {item[0] for item in sprite["lists"].values()}
        if "double total" not in names:
            failures.append(f"lean: double's local is not a variable ({names})")
        if any(name.startswith("double ") for name in lists):
            failures.append(f"lean: double still has framed lists ({lists})")
        if any(code.startswith("double run") for code in codes):
            failures.append(f"lean: double still has a runner ({codes})")
        if not any(code.startswith("factorial run") for code in codes):
            failures.append("lean: factorial was not framed with --recursion")
        if not any(code.startswith("nap run") for code in codes) or not any(code.startswith("poke run") for code in codes):
            failures.append(f"lean: a waiting block was not framed ({codes})")
        if any(code.startswith("pure run") for code in codes):
            failures.append("lean: pure was framed even though it never waits")
        if not any(code.startswith("walk run") for code in codes):
            failures.append("lean: warp=False was not framed with --pause")
        ids = _resource_ids(allowed)
        if not ids or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,2}", item) for item in ids):
            failures.append(f"lean: ids are not short ({ids[:8]})")

        try:
            comp(PROJECT, TMP / "suite-lean.sb3", lean=True)
            failures.append("lean: the suite compiled without --recursion and --pause")
        except CompileError as exc:
            text = str(exc)
            if "--recursion" not in text or "--pause" not in text:
                failures.append(f"lean suite: {exc}")
        suite = _project_json(comp(PROJECT, TMP / "suite-lean.sb3", lean=True, recursion=True, pause=True))
        suite_codes = _proccodes(suite)
        if not any(code.startswith("factorial run") for code in suite_codes):
            failures.append("lean suite: factorial was not framed")
        if any(code.startswith("clamp run") for code in suite_codes):
            failures.append("lean suite: clamp was framed")
        suite_ids = _resource_ids(suite)
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,3}", item) for item in suite_ids):
            failures.append("lean suite: an id is longer than 4 characters")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def compile_rejects():
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        for name, needle, source in REJECTS:
            folder = TMP / name.replace(" ", "_")
            folder.mkdir()
            script = folder / "case.py"
            script.write_text(source, encoding="utf-8")
            output = folder / "case.sb3"
            try:
                comp(script, output)
            except CompileError as exc:
                text = str(exc)
                if needle not in text:
                    failures.append(f"{name}: expected {needle!r} in {text}")
            else:
                failures.append(f"{name}: compiled, but it must be rejected")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def _find_browser():
    """A Chromium browser that can run headless: Microsoft Edge, Google Chrome, or Chromium."""
    candidates = []
    if os.name == "nt":
        for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA")):
            if base:
                candidates.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
                candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    elif sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Chromium"):
            candidates.append(Path(f"/Applications/{app}.app/Contents/MacOS/{app}"))
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    return next((path for path in candidates if path.is_file()), None)


def run_on_scratch(sb3, timeout=180):
    """Play sb3 in Scratch's engine in a browser, run the green flag, and return (result, how).

    result is what the page reports: seconds, timedOut, errors, and every sprite's
    variables and lists. It is None when no browser reported back.
    """
    import kitty_player

    project = kitty_player.Project(sb3)
    if not project.load():
        return None, project.error
    server = kitty_player.serve(project)
    url = f"http://127.0.0.1:{server.server_port}/?test={project.token}"
    browser = _find_browser()
    profile = tempfile.mkdtemp(prefix="kitty-scratch-test-")
    process = None
    try:
        if browser is not None:
            how = f"headless {browser.stem}"
            # A fresh profile keeps this browser apart from any you have open. The fake
            # microphone and camera let loudness and video work without asking. With the
            # feature turned off here, the fake camera gives black pictures on some computers.
            process = subprocess.Popen(
                [
                    str(browser), "--headless=new", f"--user-data-dir={profile}", "--no-first-run",
                    "--no-default-browser-check", "--autoplay-policy=no-user-gesture-required",
                    "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                    "--disable-features=MediaFoundationD3D11VideoCapture", url,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            how = "your browser"
            if not webbrowser.open(url):
                return None, "no browser could be opened"
        if not project.finished.wait(timeout):
            return None, f"{how} sent no result within {timeout} seconds"
        return project.result, how
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
        server.shutdown()
        server.server_close()
        shutil.rmtree(profile, ignore_errors=True)


def _depth(blocks, block_id):
    """How many if / else blocks sit inside each other, starting from this stack."""
    deepest, waiting = 0, [(block_id, 0)]
    while waiting:
        block_id, depth = waiting.pop()
        while block_id is not None:
            block = blocks[block_id]
            inside = depth + block["opcode"].startswith("control_if")
            deepest = max(deepest, inside)
            waiting.extend((item[1], inside) for name, item in block["inputs"].items() if name.startswith("SUBSTACK") and item[1])
            block_id = block["next"]
    return deepest


def compile_fast():
    """--fast writes small functions out where they are called, keeps plain lists, and never fails a build."""
    import kitty_fast

    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        script = TMP / "cat.py"
        cases = "".join(f"    {'elif' if op else 'if'} op == {op}:\n        acc = (acc * 3 + {op}) % 256\n" for op in range(200))
        script.write_text(
            "import kitty\nSIZE = 16\nmemory = [0] * SIZE\nacc = 0\npc = 0\n"
            "def fetch():\n    global pc\n    value = memory[pc % SIZE]\n    pc += 1\n    return value\n"
            "def step():\n    global acc\n    op = fetch()\n" + cases +
            "def factorial(n):\n    if n < 2:\n        return 1\n    return n * factorial(n - 1)\n"
            "def nap(n):\n    kitty.wait(0.1)\n    kitty.say(n)\n    kitty.wait(n)\n    kitty.say(n + 1)\n"
            "def climb():\n    n = 0\n    while True:\n        n += 1\n        if n > 3:\n            break\n        kitty.move(n)\n"
            "@kitty.when_key('space')\ndef tired():\n    nap(2)\n    nap(acc)\n"
            "@kitty.green_flag\ndef go():\n    for i in range(40):\n        step()\n    climb()\n    kitty.say(factorial(5))\n",
            encoding="utf-8",
        )
        notes = []
        fast = _project_json(comp(script, TMP / "fast.sb3", notes, fast=True))
        if notes:
            failures.append(f"fast: {notes}")
        cat = next(target for target in fast["targets"] if target["name"] == "cat")
        codes = _proccodes(fast)
        if any(code.startswith(("fetch", "step")) for code in codes):
            failures.append(f"fast: a function called from one place is still a custom block ({codes})")
        if not any(code.startswith("factorial run") for code in codes):
            failures.append(f"fast: factorial lost its frame ({codes})")
        if not any(code.startswith("nap run") for code in codes):
            failures.append(f"fast: a block that waits lost its frame ({codes})")
        lists = {item[0]: item[1] for item in cat["lists"].values()}
        if lists.get("memory") != [0] * 16 or ".objects" in lists:
            failures.append(f"fast: memory is not a plain Scratch list ({list(lists)})")
        if any(item[0].startswith((".br", ".co")) for item in cat["variables"].values()):
            failures.append("fast: while True with a break is not one repeat until")
        deepest = max(_depth(cat["blocks"], key) for key, block in cat["blocks"].items() if isinstance(block, dict) and block["topLevel"])
        if not 7 <= deepest <= 10:
            failures.append(f"fast: 200 cases take {deepest} questions, expected about 8")
        # A chain of 200 is deeper than Python allows by default. Every build must take it.
        limit = sys.getrecursionlimit()
        comp(script, TMP / "normal.sb3")
        if sys.getrecursionlimit() != limit:
            failures.append("fast: a build left Python's recursion limit changed")

        for flag in ("--fast", "-fast"):
            output = TMP / f"cli{flag}.sb3"
            if cli.main(["build", str(script), flag, "-o", str(output)]) != 0 or not output.is_file():
                failures.append(f"fast: kitty build {flag} failed")
            elif any(code.startswith("step") for code in _proccodes(_project_json(output))):
                failures.append(f"fast: kitty build {flag} was not a fast build")

        # A mistake in the rewriting must not cost the user the project, and their own mistake is still reported.
        optimize = kitty_fast.optimize
        kitty_fast.optimize = lambda *args, **options: 1 / 0
        try:
            notes = []
            comp(script, TMP / "fallback.sb3", notes, fast=True)
            if not any("--fast could not speed this project up" in note for note in notes):
                failures.append(f"fast: no note about the lean build it fell back to ({notes})")
        finally:
            kitty_fast.optimize = optimize
        script.write_text("import kitty\n@kitty.green_flag\ndef go():\n    kitty.not_a_block()\n", encoding="utf-8")
        try:
            comp(script, TMP / "wrong.sb3", fast=True)
            failures.append("fast: an unknown block compiled")
        except CompileError as exc:
            if "unknown Scratch block" not in str(exc):
                failures.append(f"fast: {exc}")
    except CompileError as exc:
        failures.append(f"fast: {exc}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def _opcodes(project):
    return Counter(block["opcode"] for target in project["targets"] for block in target["blocks"].values() if isinstance(block, dict))


# Python, and what each build may use for it: (the tables, whether it may call Kitty's helper block).
BIT_COSTS = [
    ("n = x & 15", (set(), False), (set(), False)),
    ("n = x & 0x80", (set(), False), (set(), False)),
    ("n = x | 0x80", (set(), False), (set(), False)),
    ("n = x ^ 0xFF", (set(), False), (set(), False)),
    ("n = ~x", (set(), False), (set(), False)),
    ("n = x >> 4", (set(), False), (set(), False)),
    ("n = (x << 1 | x >> 7) & 0xFF", ({".and"}, True), (set(), False)),
    ("if x & 0x80:\n        n = 1", (set(), False), (set(), False)),
    ("n = 1 << x", ({".powers"}, False), ({".powers"}, False)),
    ("n = x & y", ({".and"}, True), ({".and"}, False)),
    ("n = x | y", ({".and"}, True), ({".or"}, False)),
    ("n = x ^ y", ({".and"}, True), ({".xor"}, False)),
    ("n = x << 8 | y", ({".and"}, True), (set(), False)),
    ("n = x & big", ({".and"}, True), ({".and"}, False)),
    ("n = big & (big - x)", ({".and"}, True), ({".and"}, True)),
]


def compile_bits():
    """Bitwise operators cost what they should, and kitty decomp writes them as operators again."""
    import decomp

    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        script = TMP / "cat.py"
        for line, *wants in BIT_COSTS:
            # x and y are bytes, which --fast can tell. big can be anything.
            script.write_text(
                "import kitty\nx = 1\ny = 2\nn = 0\nbig = 0\n@kitty.green_flag\ndef go():\n    global x, y, n, big\n"
                "    x = (x * 5 + 1) & 0xFF\n    y = (y * 3 + 1) & 0xFF\n    big = kitty.answer()\n"
                f"    {line}\n    kitty.say(n)\n",
                encoding="utf-8",
            )
            for label, want in zip(("normal", "fast"), wants):
                notes = []
                project = _project_json(comp(script, TMP / f"{label}.sb3", notes, fast=label == "fast"))
                stage = next(target for target in project["targets"] if target["isStage"])
                got = {item[0] for item in stage["lists"].values()} & {".and", ".or", ".xor", ".powers"}, "procedures_call" in _opcodes(project)
                if got != want or notes:
                    failures.append(f"bits: {line!r} in a {label} build uses {got}, expected {want} {notes}")

        script.write_text(
            "import kitty\nx = 1\ny = 2\nn = 0\n@kitty.green_flag\ndef go():\n    global x, y, n\n"
            "    x = (x * 5 + 1) & 0xFF\n    y = (y * 3 + 1) & 0xFF\n    n = x & y\n    n += x | y\n    n += x ^ y\n    n += 1 << x\n",
            encoding="utf-8",
        )
        folder = TMP / "back"
        decomp.decomp(comp(script, TMP / "bits.sb3", fast=True), folder)
        source = (folder / "cat.py").read_text(encoding="utf-8")
        for line in ("x & y", "x | y", "x ^ y", "1 << x"):
            if line not in source:
                failures.append(f"bits: decomp has no {line!r}")
        size = sum(file.stat().st_size for file in folder.glob("*.*"))
        if size > 20000:
            failures.append(f"bits: decomp wrote Kitty's tables out ({size} bytes)")
        before, after = _opcodes(_project_json(TMP / "bits.sb3")), _opcodes(_project_json(comp(folder, TMP / "again.sb3", fast=True)))
        if before["data_itemoflist"] != after["data_itemoflist"]:
            failures.append(f"bits: {before['data_itemoflist']} table lookups became {after['data_itemoflist']} after decomp")
    except (CompileError, OSError, KeyError, ValueError) as exc:
        failures.append(f"bits: {type(exc).__name__}: {exc}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


# Video has a project of its own: opening the suite by hand should not turn your camera on.
# Here the camera is the browser's moving test picture.
CAMERA = '''import kitty
passed = 0
failed = 0
failed_tests = kitty.list("failed tests", [], scratch=True)
moved = 0


def expect(name, ok: bool):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        failed_tests.append(name)


@kitty.when_video_motion(1)
def on_motion():
    global moved
    moved += 1


@kitty.green_flag
def go():
    most = 0
    kitty.set_size(300)
    expect("camera starts off", kitty.video("motion", "stage") < 1)
    kitty.turn_video("on")
    kitty.set_video_transparency(0)
    kitty.reset_timer()
    while kitty.timer() < 15 and (most < 1 or moved == 0):
        if kitty.video("motion", "stage") > most:
            most = kitty.video("motion", "stage")
        kitty.wait(0)
    expect("video motion", most > 0)
    expect("video hat", moved > 0)
    kitty.turn_video("off")
'''


def run_suites_on_scratch():
    """Build, decompile, build again, and run each suite on Scratch. Each must end with failed 0."""
    import decomp

    if "--no-scratch" in sys.argv:
        print("running on Scratch: skipped (--no-scratch)")
        return []
    failures = []
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir()
    try:
        folder = TMP / "roundtrip"
        decomp.decomp(SUITE, folder)
        rebuilt = comp(folder, TMP / "roundtrip.sb3")
        lean = comp(PROJECT, TMP / "lean.sb3", lean=True, recursion=True, pause=True)
        notes = []
        fast = comp(PROJECT, TMP / "fast.sb3", notes, fast=True)
        failures.extend(f"fast suite: {note}" for note in notes)
        suites = [("built suite", SUITE), ("build, decomp, recomp", rebuilt), ("lean", lean), ("fast", fast)]
        if _find_browser() is not None:
            camera = TMP / "camera"
            camera.mkdir()
            (camera / "suite.py").write_text(CAMERA, encoding="utf-8")
            (camera / "stage.py").write_text('import kitty\nkitty.start_with(video="off")\n', encoding="utf-8")
            suites.append(("camera", comp(camera, TMP / "camera.sb3")))
        for label, sb3 in suites:
            result, how = run_on_scratch(sb3)
            if result is None:
                failures.append(f"on Scratch, {label}: {how}")
                continue
            suite = result.get("targets", {}).get("suite", {})
            passed = suite.get("vars", {}).get("passed")
            failed = suite.get("vars", {}).get("failed")
            names = suite.get("lists", {}).get("failed tests", [])
            print(f"on Scratch ({how}), {label}: passed {passed}, failed {failed}, {result.get('seconds', 0):.1f} s")
            if result.get("timedOut"):
                failures.append(f"on Scratch, {label}: still running after the time limit")
            if failed != "0" or passed in (None, "0"):
                failures.append(f"on Scratch, {label}: passed {passed}, failed {failed}: {', '.join(names)}")
            for error in result.get("errors") or []:
                failures.append(f"on Scratch, {label}: page error: {error}")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return failures


def main():
    print("compiling", PROJECT, "->", SUITE)
    comp(PROJECT, SUITE)
    vm, flags = green_flags(SUITE)
    print("meta.vm", vm)
    print("green flags", flags)
    problems = []
    if vm != "3.0.0-kitty":
        problems.append(f"meta.vm is {vm!r}")
    if flags.get("suite") != 1:
        problems.append(f"suite sprite has {flags.get('suite')} green-flag scripts, expected 1")
    if PARSER.is_file():
        result = subprocess.run(
            ["node", str(PARSER), str(SUITE)],
            capture_output=True,
            text=True,
        )
        print(result.stdout.strip() or result.stderr.strip())
        if result.returncode != 0:
            problems.append("scratch-parser rejected suite.sb3")
    else:
        print("scratch-parser not found; skipped")
    problems.extend(compile_cli_aliases())
    problems.extend(compile_ignored())
    problems.extend(compile_loop_tests())
    problems.extend(compile_images())
    problems.extend(compile_language())
    problems.extend(compile_conversions())
    problems.extend(compile_lean())
    problems.extend(compile_fast())
    problems.extend(compile_bits())
    problems.extend(compile_decomp())
    problems.extend(compile_hidden())
    problems.extend(compile_player())
    problems.extend(compile_rejects())
    if problems:
        print("FAILED")
        for item in problems:
            print(item)
        return 1
    print("compile gate passed")
    problems.extend(run_suites_on_scratch())
    if problems:
        print("FAILED")
        for item in problems:
            print(item)
        print("A row in 'failed tests' starts with the group in tests/project/suite.py, then the check name.")
        return 1
    print("all tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
