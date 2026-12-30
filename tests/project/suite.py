"""One green-flag script. Click the flag in Scratch.

The suite sprite says FAIL and the check name when something is wrong.
Each failed name is also added to the Scratch list "failed tests", which
stays on the screen. A row looks like "lists alias0": the first word is
the group in this file, and the rest is the check.
It finishes with passed N, then failed 0.

Keep the calls at the bottom. A statement between defs becomes a second
green-flag script, and the two scripts run at the same time.
"""

import kitty
import math
from math import sin

passed = 0
failed = 0
area = ""
score = 0
failed_tests = kitty.list("failed tests", [], show=True, scratch=True)
pristine = [4, 5, 6]
box = [1, 2]
got_message = 0
clones = kitty.variable("clones", 0, shared=True)
polls = 0
SIZE = 8
WIDE = 4
memory = [0] * SIZE
nickname = ""
field = [[0] * 4 for r in range(3)]
printed = kitty.list("printed", [], scratch=True)
screen = [[0] * WIDE for _ in range(3)]
spot = 0
acc = 0
target = None
landed = ""
noted = ""
lap = 0
rounds = 4
edges = 0


def expect(name, ok: bool):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        failed_tests.append(area + " " + name)
        kitty.say("FAIL " + name)
        kitty.wait(0.7)


def expect_near(name, got, want):
    gap = got - want
    if gap < 0:
        gap = 0 - gap
    expect(name, gap < 0.05)


def run_values():
    global score, area
    area = "values"
    score = 1
    score += 1
    score *= 3
    score //= 4
    expect("add", score == 1)
    score = 7
    score %= 4
    expect("mod aug", score == 3)
    score /= 2
    expect_near("div aug", score, 1.5)
    expect("floor", 7 // 2 == 3)
    expect("mod", 7 % 2 == 1)
    expect_near("div", 7 / 2, 3.5)
    expect("join", "Hello " + "Ada" == "Hello Ada")
    expect("lt", 1 < 2)
    expect("gt", 3 > 2)
    expect("le", 2 <= 2)
    expect("ge", 2 >= 2)
    expect("eq", 2 == 2)
    expect("ne", 2 != 3)
    mark = 0
    if 1 < 2 and 4 > 3:
        mark = 1
    expect("and", mark == 1)
    mark = 0
    if 1 > 2 or 3 > 1:
        mark = 1
    expect("or", mark == 1)
    mark = 0
    if not 1 > 2:
        mark = 1
    expect("not", mark == 1)
    mark = 0
    if 1 > 2:
        mark = 1
    elif 2 > 1:
        mark = 2
    else:
        mark = 3
    expect("elif", mark == 2)
    choice = 4 if 1 < 2 else 5
    expect("if exp", choice == 4)
    expect("abs", abs(-3) == 3)
    expect("round", round(1.6) == 2)
    expect_near("sin0", sin(0), 0)
    expect_near("sin", math.sin(math.pi / 2), 1)
    expect_near("ksin", kitty.sin(90), 1)
    expect_near("cos", math.cos(0), 1)
    expect_near("tan", math.tan(math.pi / 4), 1)
    expect_near("asin", math.asin(1), math.pi / 2)
    expect("sqrt", math.sqrt(9) == 3)
    expect("floorf", math.floor(1.8) == 1)
    expect("ceil", math.ceil(1.2) == 2)
    expect_near("log10", math.log10(100), 2)
    expect_near("log", math.log(math.e), 1)
    expect_near("exp", math.exp(1), math.e)
    expect("pi", math.pi > 3)
    expect("e", math.e > 2)
    expect("fstr", f"n={3}" == "n=3")


def counted(n):
    global polls
    polls += 1
    return n < 3


def ready():
    global polls
    polls += 1
    return polls > 2


def climb(top):
    n = 0
    total = 0
    while True:
        n += 1
        if n == top:
            break
        total += n
    expect("break middle", n == 6)
    expect("break total", total == 15)
    while True:
        if n < 3:
            break
        n -= 2
    expect("break first", n == 2)
    total = 0
    for i in range(10):
        if i % 2 == 0:
            total += 1
            if i == 6:
                break
            continue
        total += 10
    expect("both jumps", total == 34)
    expect("break keeps i", i == 6)


def seek(items, wanted):
    for i in range(len(items)):
        if items[i] == wanted:
            break
    else:
        return -1
    return i


def loop_else():
    found = [4, 8]
    expect("else skipped", seek(found, 8) == 1)
    expect("else runs", seek(found, 9) == -1)
    n = 0
    while n < 3:
        n += 1
    else:
        n += 10
    expect("while else", n == 13)
    for item in found:
        if item == 5:
            break
    else:
        n = 0
    expect("each else", n == 0)
    for i in range(0):
        n = 50
    else:
        n += 1
    expect("empty else", n == 1)
    # The break in the inner else leaves the outer loop.
    total = 0
    for a in range(4):
        for b in range(3):
            if a + b == 3:
                break
            total += 1
        else:
            if a == 0:
                continue
            break
    else:
        total += 100
    expect("else break", total == 106)


def run_loops():
    global area, polls
    area = "loops"
    i = 5
    for i in range(0):
        pass
    expect("empty keep", i == 5)
    for i in range(3, 3):
        pass
    expect("empty same", i == 5)
    for i in range(5, 1):
        pass
    expect("empty down", i == 5)
    for i in range(3):
        pass
    expect("range end", i == 2)
    for i in range(1, 4):
        pass
    expect("range from", i == 3)
    for i in range(10, 0, -2):
        pass
    expect("range step", i == 2)
    total = 0
    for _ in range(4):
        total += 1
    expect("underscore", total == 4)
    total = 0
    for n in range(10):
        if n == 2:
            continue
        if n == 5:
            break
        total += n
    expect("break", total == 8)
    n = 0
    while n < 3:
        n += 1
    expect("while", n == 3)
    n = 0
    with kitty.repeat(4):
        n += 1
    expect("repeat", n == 4)
    n = 0
    with kitty.repeat_until(n == 3):
        n += 1
    expect("until", n == 3)
    n = 0
    with kitty.if_(1 < 2):
        n = 1
    expect("with if", n == 1)
    # A loop test that runs blocks first (in, a custom block call) is worked
    # out again on every pass. The n bound stops a regression from hanging.
    found = ["a"]
    n = 0
    while "z" not in found and n < 5:
        found.append("z")
        n += 1
    expect("while in", n == 1)
    n = 8
    while not big(n) and n < 20:
        n += 1
    expect("while call", n == 11)
    found = ["a"]
    n = 0
    with kitty.repeat_until("z" in found or n > 4):
        found.append("z")
        n += 1
    expect("until in", n == 1)
    polls = 0
    n = 0
    while counted(n):
        n += 1
        if n == 2:
            break
    expect("break skips test", polls == 2)
    polls = 0
    start = kitty.timer()
    # The time limit stops a regression from hanging; a slow build may need several seconds.
    kitty.wait_until(ready() or kitty.timer() > start + 10)
    expect("wait call", polls == 3)
    climb(6)
    loop_else()


def run_text():
    global area
    area = "text"
    word = "Hello"
    expect("letter", word[0] == "H")
    expect("letter end", word[-1] == "o")
    expect("text slice", word[1:4] == "ell")
    expect("text len", len(word) == 5)
    expect("upper", word.upper() == "HELLO")
    expect("lower", word.lower() == "hello")
    expect("strip", "  hi ".strip() == "hi")
    expect("lstrip", "  hi".lstrip() == "hi")
    expect("rstrip", "hi  ".rstrip() == "hi")
    expect("split", "a-b".split("-")[0] == "a")
    words = "  go   north\tnow\n".split()
    expect("split words", words[0] == "go" and words[2] == "now")
    expect("split count", len(words) == 3)
    expect("split none", len("   ".split()) == 0)
    words = (words[1] + " " + words[0]).split()
    expect("split joined", words[0] == "north" and words[1] == "go")
    expect("join", "-".join(["a", "b"]) == "a-b")
    expect("replace", "cater".replace("cat", "dog") == "doger")
    expect("find", "cater".find("at") == 1)
    expect("find miss", "zzz".find("at") == -1)
    expect("count", "banana".count("a") == 3)
    mark = 0
    if word.startswith("He") and word.endswith("o"):
        mark = 1
    expect("starts", mark == 1)
    mark = 0
    if "12".isdigit() and "ab".isalpha():
        mark = 1
    expect("digit", mark == 1)
    expect("kitty letter", kitty.letter(2, word) == "e")


def digits(n):
    text = ""
    for i in range(n):
        text += str(i)
    return text


def spell(n):
    if n < 1:
        return ""
    letter = chr(64 + n)
    rest = spell(n - 1)
    return str(rest) + letter


def run_conversions():
    global area
    area = "convert"
    n = 7
    expect("int down", int(n / 2) == 3)
    expect("int toward zero", int(0 - n / 2) == -3)
    expect("int small", int(0 - n / 10) == 0)
    expect("int whole", int(0 - n) == -7)
    typed = " 42 "
    expect("int text", int(typed) + 1 == 43)
    expect("int adds", int("4") + int(typed) == 46)
    expect("int bool", int(n > 3) + int(n > 9) == 1)
    price = "2.50"
    expect("float text", float(price) + 1 == 3.5)
    expect("float adds", float(price) + float(price) == 5)
    best = float("inf")
    expect("float inf", n < best and 0 - best < n)
    expect("str joins", str(n) + str(n) == "77")
    expect("str number", "n" + str(n + 1) == "n8")
    expect("str len", len(str(12345)) == 5)
    expect("str letter", str(n * 6)[1] == "2")
    expect("str reverse", str(n * 60)[::-1] == "024")
    expect("str true", str(n > 3) == "True")
    expect("str false", str(n > 9) == "False")
    expect("chr", chr(n + 58) + chr(n + 59) == "AB")
    expect("chr space", len(chr(n + 25)) == 1)
    expect("chr accent", chr(n + 226) == "\u00e9")
    expect("chr outside", len(chr(n + 400)) == 0)
    expect("chr emoji", len(chr(128512)) == 2)
    text = ""
    text += str(n)
    text += "-"
    text += chr(n + 41)
    expect("text aug", text == "7-0")
    row = ["a", "b"]
    row[0] += str(n)
    expect("item aug", row[0] == "a7")
    ages = {"ada": "1"}
    ages["ada"] += str(n)
    expect("key aug", ages["ada"] == "17")
    expect("aug in block", digits(4) == "0123")
    expect("recursion", spell(4) == "ABCD")
    steps = 0
    while int(steps / 4) < 2:
        steps += 1
    expect("loop test", steps == 8)
    wrong = 0
    for i in range(50):
        pick = int(kitty.random(-1.5, 1.5))
        if pick < -1 or pick > 1 or pick % 1 != 0:
            wrong += 1
    expect("one random", wrong == 0)


def run_lists():
    global area
    area = "lists"
    expect("seed0", pristine[0] == 4)
    expect("seed len", len(pristine) == 3)
    items = [1, 2]
    same = items
    same.append(3)
    expect("alias0", items[0] == 1)
    expect("alias2", items[2] == 3)
    expect("neg", items[-1] == 3)
    expect("last", items["last"] == 3)
    expect("index", items.index(2) == 1)
    expect("index miss", items.index(9) == -1)
    items += [4]
    expect("iadd", items[3] == 4)
    more = [6]
    items.extend(more)
    expect("extend", items[4] == 6)
    items.insert(0, 0)
    expect("insert", items[0] == 0)
    items.remove(2)
    expect("remove", items[2] == 3)
    gone = items.pop(0)
    expect("pop0", gone == 0)
    gone = items.pop()
    expect("pop", gone == 6)
    mark = 0
    if 3 in items and 2 not in items:
        mark = 1
    expect("in list", mark == 1)
    expect("length", kitty.length(items) == len(items))
    mark = 0
    if kitty.contains(items, 3):
        mark = 1
    expect("contains", mark == 1)
    copy = items[:]
    copy.append(7)
    expect("copy old", items[-1] != 7)
    expect("copy new", copy[-1] == 7)
    part = items[0:2]
    expect("part", part[0] == items[0])
    back = [1, 2, 3, 4]
    rev = back[::-1]
    expect("rev", rev[0] == 4)
    stepped = back[0:4:2]
    expect("step0", stepped[0] == 1)
    expect("step1", stepped[1] == 3)
    fresh = list(back)
    fresh.append(9)
    expect("list()", back[3] == 4)
    expect("list new", fresh[4] == 9)
    items = [9]
    expect("rebind", items[0] == 9)
    expect("old same", same[0] == 1 and same[-1] == 4)
    empty = []
    empty.append(1)
    expect("empty add", empty[0] == 1)
    counts = [1, 2, 3]
    doubled = [n * 2 for n in counts if n != 2]
    expect("comp0", doubled[0] == 2)
    expect("comp1", doubled[1] == 6)
    expect("comp len", len(doubled) == 2)
    total_i = 0
    total_v = 0
    for i, item in enumerate(counts):
        total_i += i
        total_v += item
    expect("enum i", total_i == 3)
    expect("enum v", total_v == 6)
    left = [1, 2, 3]
    right = [10, 20]
    pairs = 0
    total = 0
    for a, b in zip(left, right):
        pairs += 1
        total += a + b
    expect("zip n", pairs == 2)
    expect("zip sum", total == 33)
    items.clear()
    expect("clear", len(items) == 0)


def run_module_list():
    global box, area
    area = "module"
    box = [1, 2]
    alias = box
    alias.append(3)
    expect("mod alias", box[2] == 3)
    box = [9]
    expect("mod new", box[0] == 9)
    expect("mod old", alias[2] == 3)


def grow(items):
    items.append(4)


def make_list():
    items = []
    items.append(1)
    return items


def build(n):
    if n == 0:
        items = []
        return items
    items = build(n - 1)
    items.append(n)
    return items


def two_items(n):
    return [n, n + 1]


def longer(n):
    if n > 3:
        return [n, 1, 2]
    made = [n]
    return made


def later_pair(n):
    return two_items(n + 1)


def either(n):
    return [n, 1] if n > 3 else [0, 1, n]


def rows(n):
    return [[n, 2], [3, 4], [5, 6]]


def swapped(items):
    return [items[1], items[0]]


def three_values(n):
    return n, n + 1, n + 2


def run_list_answers():
    global area
    area = "answers"
    got = two_items(12)
    other = two_items(20)
    expect("item 0", got[0] == 12)
    expect("item 1", got[1] == 13)
    expect("len", len(got) == 2)
    got.append(9)
    expect("append", len(got) == 3)
    expect("own list", other[0] == 20 and len(other) == 2)
    a, b = two_items(30)
    expect("two names", a == 30 and b == 31)
    expect("read at once", two_items(40)[1] == 41)
    more = longer(12)
    less = longer(2)
    expect("longer", more[0] == 12 and len(more) == 3)
    expect("shorter", less[0] == 2 and len(less) == 1)
    sent = later_pair(12)
    expect("passed on", sent[0] == 13 and len(sent) == 2)
    big = either(12)
    small = either(2)
    expect("if else", big[0] == 12 and len(big) == 2)
    expect("if else 2", small[2] == 2 and len(small) == 3)
    table = rows(12)
    expect("grid", table[0][0] == 12 and table[2][1] == 6 and len(table) == 3)
    turned = swapped(swapped(two_items(50)))
    expect("list in", turned[0] == 50 and turned[1] == 51)
    values = three_values(12)
    expect("values", values[0] == 12 and values[2] == 14)
    expect("values len", len(values) == 3)
    first, second, third = three_values(5)
    expect("values names", first == 5 and second == 6 and third == 7)


def add_first(items):
    items.append(items[0])
    return items[0]


def turned(items):
    items = [items[1], items[0]]
    return items


def run_rebuilt():
    global area
    area = "rebuilt"
    pair = [12, 2]
    same = pair
    pair = [pair[1], pair[0]]
    expect("swap", pair[0] == 2 and pair[1] == 12)
    expect("swap old", same[0] == 12)
    pair = [len(pair), pair[-1] + 1, pair[0]]
    expect("own items", pair[0] == 2 and pair[1] == 13 and pair[2] == 2)
    pair = [n * 2 for n in pair]
    expect("own loop", pair[1] == 26 and len(pair) == 3)
    pair = [n for n in pair if n != 26]
    expect("own filter", pair[1] == 4 and len(pair) == 2)
    pair = [7, 8, 9]
    pair = pair[1:]
    expect("own slice", pair[0] == 8 and len(pair) == 2)
    pair = pair[::-1]
    expect("own reverse", pair[0] == 9 and pair[1] == 8)
    pair = [pair[1]] * len(pair)
    expect("own repeat", pair[1] == 8 and len(pair) == 2)
    kept = [1, 2]
    expect("input", turned(kept)[0] == 2 and kept[0] == 1)
    board = [[1, 2], [3, 4]]
    board = [[board[1][0], board[0][0]], [board[1][1], board[0][1]]]
    expect("own grid", board[0][0] == 3 and board[0][1] == 1 and board[1][1] == 2)
    ages = {"a": 1, "b": 2}
    ages = {"a": ages["b"], "b": ages["a"]}
    expect("own dict", ages["a"] == 2 and ages["b"] == 1)


def run_choices():
    global area
    area = "choices"
    n = 5
    pick = [n, 1] if n > 3 else [0, 1, 2]
    expect("written", pick[0] == 5 and len(pick) == 2)
    pick = [n, 1] if n > 9 else [0, 1, 2]
    expect("written else", pick[2] == 2 and len(pick) == 3)
    left = [1]
    right = [2, 3]
    side = left if n > 9 else right
    side.append(4)
    expect("same list", len(right) == 3 and len(left) == 1)
    add_first(left if n > 3 else right)
    expect("as input", len(left) == 2 and len(right) == 3)
    expect("read", (left if n > 9 else right)[0] == 2)
    expect("len", len(left if n > 3 else right) == 2)
    low, high = (1, n) if n > 3 else (n, 1)
    expect("two names", low == 1 and high == 5)
    ages = {"a": n} if n > 3 else {"a": 0, "b": 1}
    expect("dict", ages["a"] == 5 and len(ages) == 1)


def run_order():
    global area
    area = "order"
    a = [7, 8]
    seen = [len(a), add_first(a), len(a)]
    expect("len first", seen[0] == 2)
    expect("len last", seen[1] == 7 and seen[2] == 3)
    expect("sum", len(a) * 10 + add_first(a) == 37)
    expect("in", int(9 in a) * 10 + add_first(a) == 7)
    expect("text", str(len(a)) + "-" + str(add_first(a)) == "5-7")


def rename(number):
    global nickname
    nickname = "n" + str(number)
    return nickname


def run_joins():
    global area, nickname
    area = "joins"
    nickname = "cat"
    a = [7, 8]
    expect("name first", nickname + str(a[1]) + " " + str(add_first(a)) == "cat8 7")
    expect("item first", str(a[0]) + nickname + rename(5) == "7catn5")
    expect("letter first", nickname + chr(a[0] + 60) + rename(6) == "n5Cn6")
    line = "x"
    line += str(a[1]) + rename(2)
    expect("added on", line == "x8n2")
    n = 2
    expect("either text", nickname + ("yes" if n > 1 else "no") == "n2yes")
    expect("text or name", (nickname if n > 1 else "none") + nickname == "n2n2")
    expect("known side", (nickname if SIZE > 1 else "none") + nickname == "n2n2")
    expect("either number", n + (5 if n > 1 else 6) == 7)


def run_list_calls():
    global area
    area = "calls"
    a = [1]
    grow(a)
    expect("grow0", a[0] == 1)
    expect("grow1", a[1] == 4)
    first = make_list()
    second = make_list()
    first.append(2)
    expect("made len", len(first) == 2)
    expect("made item", first[1] == 2)
    expect("other len", len(second) == 1)
    expect("other item", second[0] == 1)
    built = build(3)
    expect("build len", len(built) == 3)
    expect("build0", built[0] == 1)
    expect("build2", built[2] == 3)


def paint(grid):
    grid[0][1] = 8


def times_table(rows, columns):
    return [[r * c for c in range(columns)] for r in range(rows)]


def stairs(count):
    made = []
    for r in range(count):
        row = []
        for c in range(3):
            row.append(r + c)
        made.append(row)
    return made


def add_row(grid, first):
    grid.append([first, first + 1, first + 2])


def grid_total(grid):
    total = 0
    for r in range(len(grid)):
        for c in range(len(grid[0])):
            total += grid[r][c]
    return total


def run_made_grids():
    global area, field
    area = "made grids"
    zeros = [[0] * 3 for r in range(2)]
    zeros[1][2] = 5
    expect("zeros", zeros[0][2] == 0 and zeros[1][2] == 5)
    expect("zeros len", len(zeros) == 2 and len(zeros[0]) == 3)
    size = 4
    count = [[r * size + c for c in range(size)] for r in range(size + 1)]
    expect("count", count[0][3] == 3 and count[4][1] == 17)
    expect("count len", len(count) == 5 and len(count[0]) == 4)
    size = 2
    count = [[r + c for c in range(size)] for r in range(size)]
    expect("smaller", len(count) == 2 and len(count[0]) == 2 and count[1][1] == 2)
    pairs = [[r, r * 2] for r in range(3)]
    expect("pairs", pairs[2][0] == 2 and pairs[2][1] == 4)
    even = [[r, 1] for r in range(6) if r % 2 == 0]
    expect("some rows", len(even) == 3 and even[2][0] == 4)
    space = [[[x + y + z for x in range(2)] for y in range(3)] for z in range(4)]
    expect("space", space[3][2][1] == 6 and len(space) == 4 and len(space[0]) == 3 and len(space[0][0]) == 2)
    mixed = [[7] * 2, [c + 1 for c in range(2)], [8, 9]]
    expect("mixed", mixed[0][1] == 7 and mixed[1][1] == 2 and mixed[2][0] == 8)
    first = [1, 2]
    second = [3, 4]
    rows = [first, second]
    expect("rows", rows[0][0] == 1 and rows[1][1] == 4 and len(rows) == 2)
    table = times_table(3, 5)
    expect("table", table[2][4] == 8 and len(table) == 3 and len(table[0]) == 5)
    expect("table len", len(times_table(7, 2)) == 7)
    turned = [[table[r][c] for r in range(len(table))] for c in range(len(table[0]))]
    expect("turned", turned[4][2] == 8 and len(turned) == 5 and len(turned[0]) == 3)
    table = [[table[r][c] + 1 for c in range(5)] for r in range(3)]
    expect("from itself", table[2][4] == 9 and grid_total(table) == 45)
    chosen = zeros if len(table) > 5 else times_table(2, 2)
    expect("chosen", len(chosen) == 2 and len(chosen[0]) == 2 and chosen[1][1] == 1)
    grown = stairs(4)
    expect("grown", len(grown) == 4 and grown[3][2] == 5)
    add_row(grown, 10)
    expect("one more", len(grown) == 5 and grown[4][1] == 11 and len(grown[0]) == 3)
    grown = []
    expect("no rows", len(grown) == 0)
    grown.append([6, 7])
    expect("new width", len(grown) == 1 and len(grown[0]) == 2 and grown[0][1] == 7)
    field = [[0] * 4 for r in range(3)]
    field[2][3] = 6
    expect("field", grid_total(field) == 6)
    field = [[r * c for c in range(4)] for r in range(3)]
    expect("field again", field[2][3] == 6 and field[1][2] == 2 and field[0][3] == 0)
    total = 0
    for n in range(5):
        part = [[n + c for c in range(3)] for r in range(2)]
        total += part[1][2]
    expect("each time", total == 20)
    printed.clear()
    printed.append([11, 12])
    expect("row as text", printed[0] == "11 12")


def run_grids():
    global area
    area = "grids"
    grid = [
        [1, 2],
        [3, 4],
    ]
    other = grid
    other[0][1] = 9
    expect("grid share", grid[0][1] == 9)
    expect("grid len", len(grid) == 2)
    expect("row len", len(grid[0]) == 2)
    expect("grid neg", grid[-1][-1] == 4)
    grid = [[0, 0], [0, 0]]
    expect("grid old", other[0][1] == 9)
    expect("grid new", grid[0][0] == 0)
    board = [[1, 2], [3, 4]]
    paint(board)
    expect("paint", board[0][1] == 8)
    wide = [
        [1, 2, 3],
        [4, 5, 6],
    ]
    other = [[1, 2], [3, 4]]
    other = wide
    expect("wide", other[1][2] == 6)
    expect("wide len", len(other[0]) == 3)
    space = [
        [[1, 2], [3, 4]],
        [[5, 6], [7, 8]],
    ]
    expect("space", space[1][0][1] == 6)
    expect("space comma", space[1, 0, 1] == 6)
    expect("space len", len(space[0][0]) == 2)


def fetch():
    global spot
    value = memory[spot % SIZE]
    spot += 1
    return value


def push(value):
    global spot
    spot -= 1
    memory[spot] = value
    return spot


def step(op):
    global acc
    if op == 1:
        acc += fetch()
    elif op == 2:
        acc -= fetch()
    elif op == 5:
        acc = acc * 2
    elif op == 9:
        acc = acc % 7
    elif op == 16:
        memory[fetch() % SIZE] = acc
    elif op == 17:
        acc = memory[-1]
    elif op == 40:
        acc = 0
    elif op == 41:
        acc += 100
    elif op == -3:
        acc = 0 - acc
    else:
        return False
    return True


def inside(x, y):
    return 0 <= x < WIDE and 0 <= y < 3


def fill(x, y):
    if not inside(x, y):
        return 0
    if screen[y][x] != 0:
        return 0
    screen[y][x] = 5
    return 1 + fill(x + 1, y) + fill(x, y + 1)


def find(items, wanted):
    for i in range(len(items)):
        if items[i] == wanted:
            return i
    return -1


def sink(items):
    for i in range(1, len(items)):
        value = items[i]
        j = i - 1
        while j >= 0 and items[j] > value:
            items[j + 1] = items[j]
            j -= 1
        items[j + 1] = value


def run_machine():
    global area, spot, acc
    area = "machine"
    expect("repeat len", len(memory) == 8)
    expect("repeat rows", len(screen) == 3)
    expect("repeat row", len(screen[0]) == 4)
    for i in range(SIZE):
        memory[i] = i * 3
    spot = 0
    acc = 0
    known = 0
    program = [1, 1, 1, 5, 2, 16, 41, 9, -3, 3, 17]
    for op in program:
        known += int(step(op))
    expect("ops", known == 10)
    expect("op store", memory[4] == 9)
    expect("op last", acc == 21)
    step(40)
    step(40 - 43)
    expect("op zero", acc == 0)
    # Python reads spot before push changes it.
    spot = 5
    total = spot * 10 + push(7)
    expect("order", total == 54)
    # and it runs the right side before it looks at the place on the left.
    spot = 5
    memory[spot] = push(1)
    expect("order store", memory[4] == 4)
    expect("order place", memory[5] == 15)
    screen[1][2] = 1
    expect("fill", fill(0, 0) == 11)
    expect("fill wall", screen[1][2] == 1)
    expect("fill last", screen[-1][-1] == 5)
    items = [5, -2, 9, 0, 5, 3]
    sink(items)
    expect("sort0", items[0] == -2)
    expect("sort5", items[5] == 9)
    expect("sort2", items[2] == 3)
    expect("find", find(items, 9) == 5)
    expect("find none", find(items, 77) == -1)
    count = 3
    blank = [7] * count
    expect("times len", len(blank) == 3)
    expect("times", blank[-1] == 7)
    expect("in fixed", 3 in (1, 2, 3))
    expect("not in fixed", count + 1 not in (1, 2, 3))
    j = 2
    for i in range(3):
        j -= 1
    expect("below zero", items[j] == 9)
    left = 0
    for i in range(4, 0, -1):
        left = left * 10 + i
    expect("count down", left == 4321)


def bits_set(n):
    count = 0
    while n != 0:
        count += n & 1
        n >>= 1
    return count


def flip(mask):
    global acc
    acc ^= mask
    return acc


def has(flags, mask):
    return flags & mask != 0


def shared_bits(a, b):
    """Calls itself, so each call keeps its own a and b."""
    if a & b == 0:
        return 0
    return (a & b & 1) + shared_bits(a >> 1, b >> 1)


def places(n):
    for place in range(8):
        yield n >> place & 1


def run_bits():
    global area, acc
    area = "bits"
    # Every pair takes each path: bytes, 16 bits, more than 16, and below zero.
    numbers = [0, 1, 90, 255, 256, 40000, 65535, 74565, 3735928559, -1, -2, -200, -70000]
    both = 0
    either = 0
    one = 0
    for a in numbers:
        for b in numbers:
            both = (both * 3 + (a & b)) % 1000003
            either = (either * 3 + (a | b)) % 1000003
            one = (one * 3 + (a ^ b)) % 1000003
    expect("and", both == 189297)
    expect("or", either == 537204)
    expect("xor", one == 347907)
    masks = 0
    shifts = 0
    for a in numbers:
        masks = (masks * 3 + (a & 15) + (a & 165) + (a & -8) + (a | 128) + (a ^ 90) + ~a) % 1000003
        shifts = (shifts * 3 + (a >> 4) + (a << 3)) % 1000003
        for n in range(0, 20, 6):
            shifts = (shifts * 3 + (a >> n) + (a << n)) % 1000003
    expect("masks", masks == 523380)
    expect("shifts", shifts == 451015)
    expect("literal", 0b1100 & 0b1010 | 1 == 9)
    expect("literal shift", 1 << 10 == 1024)
    n = 200
    n &= 0xF0
    n |= 5
    n ^= 0xFF
    n <<= 2
    n >>= 1
    expect("assign", n == 116)
    n = 183
    expect("rotate", (n << 1 | n >> 7) & 0xFF == 111)
    high = 18
    low = 52
    expect("word", high << 8 | low == 4660)
    expect("not byte", ~n & 0xFF == 72)
    expect("lowest", n + 1 & -(n + 1) == 8)
    expect("count", bits_set(n) == 6)
    expect("own values", shared_bits(0b110111, 0b111101) == 4)
    for i in range(1, 4):
        n = n * 4 + bits_set(numbers[i])
    expect("count loop", n == 11752)
    acc = 12
    n = acc & flip(6)
    expect("order", n * 100 + acc == 810)
    n = flip(3) | acc
    expect("order call", n == 9)
    seen = 0
    if n & 8:
        seen += 1
    if n & 4:
        seen += 10
    if not n & 2:
        seen += 100
    if has(n, 1) and not has(n, 6):
        seen += 1000
    seen += 10000 if n & 1 else 20000
    expect("tests", seen == 11101)
    kitty.wait_until(n & 1)
    with kitty.while_(n & 3):
        n += 1
    expect("while_", n == 12)
    over = n > 10
    seen = 0
    if over & (n < 20) and not over ^ True:
        seen = 1
    expect("bools", seen == 1)
    expect("two conditions", (n > 3) & (n < 20))
    expect("bool numbers", (n > 3) + (over & True) == 2)
    memory[n & 7] = 0x1F3 & 0xFF
    memory[n & 7] |= 4
    memory[(n & 7) + 1] = 1
    expect("item", memory[4] == 247)
    expect("two items", memory[5] << 8 | memory[4] == 503)
    screen[n & 1][n >> 2] = 6
    screen[0][3] ^= 5
    expect("grid", screen[0][3] == 3)
    flags = {"ada": 12, "bea": 3}
    flags["ada"] &= flags["bea"] | 8
    flags["bea"] <<= n & 7
    expect("dict", flags["ada"] * 100 + flags["bea"] == 848)
    odd = [v for v in numbers if v & 1]
    expect("comprehension", len(odd) == 6)
    seen = 0
    for bit in places(0b10110010):
        seen = seen << 1 | bit
    expect("generator", seen == 77)


def run_dicts():
    global area
    area = "dicts"
    scores = {"ada": 3}
    other = scores
    other["ada"] = 9
    expect("dict share", scores["ada"] == 9)
    scores = {}
    expect("dict new", other["ada"] == 9)
    scores["ada"] = 3
    scores["bea"] = 5
    scores["ada"] = 9
    expect("dict set", scores["ada"] == 9)
    expect("get", scores.get("nope", 0) == 0)
    expect("get hit", scores.get("bea") == 5)
    scores.update({"bea": 4, "cy": 1})
    expect("update", scores["bea"] == 4)
    expect("update keep", scores["ada"] == 9)
    gone = scores.pop("ada")
    expect("dict pop", gone == 9)
    mark = 0
    if "bea" in scores and "ada" not in scores:
        mark = 1
    expect("dict in", mark == 1)
    total = 0
    count = 0
    for name in scores:
        total += scores[name]
        count += 1
    expect("dict n", count == 2)
    expect("dict sum", total == 5)
    expect("dict len", len(scores) == 2)
    scores.clear()
    expect("dict clear", len(scores) == 0)


def give_back(n):
    global noted
    try:
        if n > 1:
            return n
        noted = noted + "body "
    finally:
        noted = noted + "end "
    return 0


def value_first():
    x = 1
    try:
        return x
    finally:
        x = 5


def out_of_loops(n):
    global noted
    for i in range(4):
        try:
            for j in range(4):
                try:
                    if i + j == n:
                        return i * 10 + j
                finally:
                    noted = noted + "i"
        finally:
            noted = noted + "o"
    return 99


def replaced(n):
    for _ in range(3):
        try:
            return 1
        finally:
            if n == 2:
                break
    return 9


def listed(n):
    made = [n]
    try:
        return made
    finally:
        made.append(7)
        if n > 0:
            listed(n - 1)


def skipping():
    global noted
    for i in range(5):
        try:
            if i == 1:
                continue
            if i == 3:
                break
            noted = noted + "t"
        except Exception:
            noted = noted + "x"
        else:
            noted = noted + "e"
        finally:
            noted = noted + "f"
        noted = noted + "a "


def passed_on():
    global noted
    try:
        try:
            raise Exception("in")
        finally:
            noted = noted + "f"
        noted = noted + "x"
    except Exception as problem:
        noted = noted + str(problem)


@kitty.when_receive("leave early")
def leave_script():
    global noted
    try:
        for i in range(5):
            if i == 2:
                return
            noted = noted + str(i)
    finally:
        noted = noted + "f"
    noted = noted + "x"


def run_finally():
    global area, noted
    area = "finally"
    noted = ""
    expect("return", give_back(5) == 5)
    expect("runs", noted == "end ")
    expect("no return", give_back(1) == 0)
    expect("runs too", noted == "end body end ")
    expect("value first", value_first() == 1)
    noted = ""
    expect("loops", out_of_loops(5) == 23)
    expect("each loop", noted == "iiiioiiiioiiiio")
    expect("waits", replaced(1) == 1)
    expect("break wins", replaced(2) == 9)
    kept = listed(2)
    expect("list", kept[0] == 2)
    expect("list after", len(kept) == 2)
    noted = ""
    skipping()
    expect("break continue", noted == "tefa ftefa f")
    noted = ""
    passed_on()
    expect("raise", noted == "fin")
    noted = ""
    kitty.broadcast_and_wait("leave early")
    expect("script", noted == "01f")


def run_try():
    global area
    area = "try"
    seen = ""
    try:
        raise Exception("missing")
    except Exception as problem:
        seen = problem
    else:
        seen = "else"
    finally:
        seen = seen + "!"
    expect("raise", seen == "missing!")
    seen = ""
    try:
        seen = "ok"
    except Exception:
        seen = "bad"
    else:
        seen = seen + "else"
    finally:
        seen = seen + "!"
    expect("try else", seen == "okelse!")


def run_tuples_sets():
    global area
    area = "tuples"
    point = (3, 4)
    x, y = point
    expect("tuple", x == 3)
    expect("tuple y", y == 4)
    x, y = y, x
    expect("swap", x == 4)
    expect("swap y", y == 3)
    point = (0, 1)
    expect("tuple re", point[0] == 0)
    made = tuple([8, 9])
    expect("tuple()", made[1] == 9)
    seen = {1, 2}
    seen.add(2)
    seen.add(3)
    seen.discard(1)
    expect("set len", len(seen) == 2)
    mark = 0
    if 3 in seen and 1 not in seen:
        mark = 1
    expect("set in", mark == 1)
    seen.remove(2)
    expect("set remove", len(seen) == 1)
    seen.add(4)
    seen.pop()
    expect("set pop", len(seen) == 1)
    seen.clear()
    expect("set clear", len(seen) == 0)
    raw = [1, 1, 2]
    bag = set(raw)
    expect("set()", len(bag) == 2)
    folded = {n for n in raw}
    expect("set comp", len(folded) == 2)


def find_even(numbers):
    for n in numbers:
        if n % 2 == 0:
            return n


def price_named(cost):
    prices = {"a": 1, "b": 2}
    for name in prices:
        if prices[name] == cost:
            return name


def leave_early(n):
    global spot
    if n > 2:
        return
    spot += 1


def first_of(items=None, other=7):
    if items is None:
        return other
    return items[0]


def run_none():
    global area, spot, target
    area = "none"
    target = None
    mark = 0
    if target is None:
        mark = 1
    expect("is None", mark == 1)
    target = 3
    expect("is not None", target is not None)
    expect("no return", find_even([1, 3]) is None)
    expect("return", find_even([1, 4]) == 4)
    expect("again", find_even([5]) is None)
    expect("return key", price_named(2) == "b")
    expect("return no key", price_named(3) is None)
    spot = 0
    leave_early(1)
    leave_early(5)
    expect("bare return", spot == 1)
    expect("list None", first_of() == 7)
    expect("list given", first_of([4, 5]) == 4)
    items = [1, 2, 3, 4, 5, 6, 7]
    same = items
    twin = [1, 2, 3, 4, 5, 6, 7]
    expect("is", same is items)
    expect("is not", twin is not items)
    del items[0]
    del items[-1]
    expect("del first", items[0] == 2)
    expect("del last", items[-1] == 6)
    del items[1:3]
    expect("del slice", len(items) == 3)
    expect("del slice rest", items[1] == 5)
    del items[2], items[0]
    expect("del two", items[0] == 5)
    expect("del shared", len(same) == 1)
    del same
    ages = {"ada": 3, "bo": 5, "cy": 9}
    del ages["bo"]
    names = ""
    for name in ages:
        if name == "zed":
            break
        names = names + str(name)
    expect("del key", names == "adacy")


def count_to(limit):
    n = 1
    while n <= limit:
        yield n
        n += 1


def naturals(start=1):
    global spot
    n = start
    while True:
        spot = n
        yield n
        n += 1


def evens(source):
    for n in source:
        if n % 2 == 0:
            yield n


def take(count, source):
    if count <= 0:
        return
    for x in source:
        yield x
        count -= 1
        if count == 0:
            return


def walk(n):
    if n > 7:
        return
    yield from walk(n * 2)
    yield n
    yield from walk(n * 2 + 1)


def with_index(items):
    i = 0
    for item in items:
        yield i, item
        i += 1


def careful():
    for n in range(4):
        try:
            if n == 1:
                continue
            if n == 2:
                raise Exception("two")
            yield n
        except Exception as problem:
            yield problem
        finally:
            yield "f"
    yield "end"


def add_two(source):
    try:
        a = next(source)
        b = next(source)
        return a + b
    except StopIteration:
        return "ran out"


def run_generators():
    global area, spot
    area = "yield"
    total = 0
    for n in count_to(4):
        total += n
    expect("for", total == 10)
    spot = 0
    numbers = naturals()
    expect("lazy", spot == 0)
    expect("next", next(numbers) == 1)
    expect("next 2", next(numbers) == 2)
    expect("one at a time", spot == 2)
    for n in numbers:
        if n == 6:
            break
    expect("goes on", next(numbers) == 7)
    other = naturals(50)
    expect("own values", next(other) + next(numbers) == 58)
    text = ""
    for n in take(3, evens(naturals())):
        text = text + str(n) + " "
    expect("chain", text == "2 4 6 ")
    text = ""
    for n in walk(1):
        text = text + str(n)
    expect("recursion", text == "4251637")
    total = 0
    for i, item in with_index([5, 6, 7]):
        total += i * item
    expect("two values", total == 20)
    text = ""
    for part in careful():
        text = text + str(part) + " "
    expect("try", text == "0 f f two f 3 f end ")
    expect("stop", add_two(count_to(1)) == "ran out")
    expect("no stop", add_two(count_to(2)) == 3)
    short = count_to(1)
    expect("default", next(short, 9) + next(short, 9) == 10)
    expect("ended", next(short, None) is None)
    made = list(count_to(5))
    expect("list", len(made) == 5)
    made.extend(count_to(2))
    expect("extend", made[-1] == 2)
    squares = [n * n for n in count_to(6) if n > 3]
    expect("comp", squares[0] == 16)
    expect("comp len", len(squares) == 3)


async def leap(height=9, name="cat", high=False):
    global landed
    landed = landed + str(name) + str(height) + " "
    if high:
        landed = landed + "high "
        return
    landed = landed + "low "


async def leap_twice():
    await leap(1)
    await leap(2, "dog", high=True)


def run_async():
    global area, landed
    area = "async"
    landed = ""
    kitty.broadcast_and_wait("leap")
    expect("defaults", landed == "cat9 low ")
    landed = ""
    kitty.broadcast_and_wait("leap_twice")
    expect("await", landed == "cat1 low dog2 high ")
    leap(name="bee", height=3)
    expect("does not wait", landed == "cat1 low dog2 high ")
    kitty.wait(0.1)
    expect("runs", landed == "cat1 low dog2 high bee3 low ")
    felix.crawl()
    before = felix.x_position()
    felix.slide(5, twice=True)
    kitty.wait(0.1)
    expect("sprite async", felix.x_position() == before + 10)
    expect("sprite yield", before == 18)


def clamp(n):
    if n < 0:
        return 0
    if n > 10:
        return 10
    return n


def factorial(n):
    if n < 2:
        return 1
    return n * factorial(n - 1)


def pair(n):
    return n, n + 1


def nest(n):
    local = n
    if n == 0:
        return local
    return nest(n - 1) + local


def greet(name="ada", times=2):
    return name


def greet_times(name="ada", times=2):
    return times


def total(first, *args):
    result = first
    for item in args:
        result += item
    return result


last_note = ""


def show_extra(n=1, **kwargs):
    global last_note
    last_note = kwargs["note"]
    return n


def missing_kw(**kwargs):
    return kwargs["nope"]


def greet_loud(name, *args, loud=False):
    if loud:
        return 1
    return 0


def outer(n):
    def inner(x):
        return x + n
    return inner(n)


def remember(n):
    def inner(x):
        nonlocal n
        n = n + x
        return n
    return inner(1)


def run_functions():
    global last_note, area
    area = "functions"
    expect("double", double(4) == 8)
    expect("lam now", (lambda n: n + 1)(10) == 11)
    expect("clamp lo", clamp(-3) == 0)
    expect("clamp hi", clamp(12) == 10)
    expect("clamp", clamp(4) == 4)
    expect("fact", factorial(3) == 6)
    expect("nest", nest(3) == 6)
    left, right = pair(3)
    expect("pair l", left == 3)
    expect("pair r", right == 4)
    expect("def name", greet() == "ada")
    expect("def times", greet_times() == 2)
    expect("def arg", greet("bea") == "bea")
    expect("def both", greet_times("bea", 1) == 1)
    expect("def kw", greet_times(times=1) == 1)
    expect("args", total(1, 2, 3) == 6)
    expect("args8", total(0, 1, 2, 3, 4, 5, 6, 7, 8) == 36)
    expect("kw n", show_extra(note="hi") == 1)
    expect("kw text", last_note == "hi")
    expect("kw both", show_extra(4, note="yo") == 4)
    expect("kw miss", missing_kw() == "")
    expect("kw only", greet_loud("hi", 1, 2, loud=True) == 1)
    expect("kw off", greet_loud("hi") == 0)
    expect("nested", outer(5) == 10)
    expect("nonlocal", remember(4) == 5)
    mark = 0
    if big(11) and not big(3):
        mark = 1
    expect("bool fn", mark == 1)


def big(n):
    return n > 10


def run_motion():
    global area
    area = "motion"
    kitty.go_to_xy(30, -20)
    expect("x", kitty.x_position() == 30)
    expect("y", kitty.y_position() == -20)
    kitty.set_x(5)
    kitty.change_x(2)
    expect("change x", kitty.x_position() == 7)
    kitty.set_y(0)
    kitty.change_y(6)
    expect("change y", kitty.y_position() == 6)
    kitty.point_in_direction(90)
    kitty.turn_right(15)
    expect("turn r", kitty.direction() == 105)
    kitty.turn_left(15)
    expect("turn l", kitty.direction() == 90)
    kitty.set_rotation_style("left-right")
    kitty.set_rotation_style("all around")
    kitty.point_towards("mouse-pointer")
    kitty.if_on_edge_bounce()
    kitty.glide_to_xy(0, 1, 2)
    expect("glide x", kitty.x_position() == 1)
    expect("glide y", kitty.y_position() == 2)
    kitty.go_to("random position")


def run_looks():
    global area
    area = "looks"
    kitty.set_size(50)
    expect("size", kitty.size() == 50)
    kitty.change_size(5)
    expect("size ch", kitty.size() == 55)
    kitty.set_effect("ghost", 0)
    kitty.change_effect("color", 1)
    kitty.clear_graphic_effects()
    kitty.go_to_layer("front")
    kitty.go_layers("forward", 1)
    kitty.next_costume()
    kitty.switch_costume("costume1")
    expect("costume", kitty.costume_name() == "costume1")
    kitty.show()
    kitty.hide()
    kitty.show()
    kitty.think("tick")
    kitty.set_volume(40)
    expect("volume", kitty.volume() == 40)
    kitty.change_volume(5)
    expect("vol ch", kitty.volume() == 45)
    kitty.pen_down()
    kitty.set_pen_color("#ff0000")
    kitty.stamp()
    kitty.pen_up()
    kitty.erase_all()


def run_sensing():
    global area
    area = "sensing"
    mark = 1
    if kitty.touching("edge") or kitty.mouse_down() or kitty.key_pressed("space"):
        mark = 1
    expect("sensors", mark == 1)
    # Loudness is -1 until a microphone is connected and allowed, then 0 to 100.
    loud = kitty.loudness()
    expect("loud", loud >= -1 and loud <= 100)
    expect("year", kitty.current("year") > 2020)
    expect("days", kitty.days_since_2000() > 9000)
    kitty.reset_timer()
    expect("timer", kitty.timer() >= 0)
    name = kitty.username()
    expect("user", name == name)


def lap_text(skip, stop):
    lane = 0
    seen = ""
    with kitty.for_each(lane, 9):
        if lane == skip:
            continue
        if lane == stop:
            break
        seen = kitty.join(seen, lane)
    return seen


def lap_find(wanted):
    lane = 0
    with kitty.for_each(lane, 5):
        with kitty.all_at_once():
            if lane == wanted:
                return lane * 10
    return -1


def limit_of():
    return 3


@kitty.block(warp=False)
def run_hidden():
    """Blocks that Scratch 3.0 runs and does not show, and values its menus do not offer.

    The screen refreshes, so the touching hat gets its turn during a wait.
    """
    global area, lap, rounds
    area = "hidden"
    seen = ""
    with kitty.for_each(lap, rounds):
        seen = kitty.join(seen, lap)
        if lap == 2:
            rounds = 5
    expect("for each", seen == "12345")
    expect("for each after", lap == 5)
    expect("for each local", lap_text(2, 5) == "134")
    expect("for each return", lap_find(3) == 30 and lap_find(8) == -1)
    n = 0
    for _ in range(1000000000000000000000000000000):
        n += 1
        if n == 3:
            break
    expect("repeat huge", n == 3)
    n = 0
    with kitty.while_(n < 4):
        n += 1
    expect("while", n == 4)
    with kitty.while_(n > limit_of()):
        n -= 1
    expect("while call", n == 3)
    with kitty.while_(True):
        n += 1
        if n < 6:
            continue
        break
    expect("while break", n == 6)
    kitty.clear_counter()
    with kitty.repeat(3):
        kitty.increment_counter()
    expect("counter", kitty.counter() == 3)
    expect("counter add", kitty.counter() + 1 == 4)
    kitty.clear_counter()
    expect("counter clear", kitty.counter() == 0)
    # Scratch can read the microphone again between two blocks, so one try is not enough.
    agree = 0
    for _ in range(5):
        if kitty.loud() == (kitty.loudness() > 10):
            agree += 1
    expect("loud", agree > 0)
    expect("stage name", kitty.stage_name() == "Stage")
    n = 1
    if kitty.is_turbowarp() or kitty.is_compiled():
        n = 2
    expect("not turbowarp", n == 1)
    expect("keys", not (kitty.key_pressed("/") or kitty.key_pressed(65) or kitty.key_pressed(" ")))
    kitty.switch_costume("previous costume")
    kitty.switch_costume("next costume")
    kitty.switch_costume(1)
    expect("costume 1", kitty.costume_number() == 1)
    kitty.switch_backdrop("next backdrop")
    kitty.switch_backdrop("previous backdrop")
    expect("backdrop 1", kitty.property_of("background #", "stage") == 1)
    kitty.set_size(float("inf"))
    expect("size inf", kitty.size() > 100)
    kitty.set_size(50)
    kitty.point_in_direction(90)
    n = 0
    while kitty.direction() == 90 and n < 50:
        kitty.point_towards("random direction")
        n += 1
    expect("random direction", kitty.direction() != 90)
    kitty.point_in_direction(90)
    printed.clear()
    printed.append("a")
    kitty.insert("b", "any", printed)
    kitty.delete("any", printed)
    expect("any", len(printed) == 1)
    printed.clear()
    kitty.go_to_xy(0, 0)
    kitty.wait(0.1)
    before = edges
    kitty.go_to_xy(240, 0)
    kitty.wait(0.1)
    expect("when touching", edges == before + 1)
    kitty.go_to_xy(0, 0)


@kitty.block(warp=False)
def run_pen_shades():
    global area
    area = "shades"
    # Away from the other sprites, which would cover the dots.
    kitty.go_to_xy(-150, 100)
    kitty.erase_all()
    kitty.set_pen_size(60)
    kitty.set_pen_hue(0)
    kitty.set_pen_shade(50)
    kitty.pen_down()
    kitty.pen_up()
    kitty.wait(0)
    expect("hue 0", kitty.touching_color("#ff0000"))
    kitty.change_pen_shade(40)
    kitty.pen_down()
    kitty.pen_up()
    kitty.wait(0)
    expect("shade 90", not kitty.touching_color("#ff0000"))
    kitty.set_pen_shade(50)
    kitty.set_pen_hue(120)
    kitty.change_pen_color(80)
    kitty.pen_down()
    kitty.pen_up()
    kitty.wait(0)
    expect("hue 200", kitty.touching_color("#ff0000"))
    kitty.erase_all()
    kitty.go_to_xy(0, 0)


def run_music():
    global area
    area = "music"
    kitty.set_tempo(9999)
    expect("tempo most", kitty.tempo() == 500)
    kitty.change_tempo(-9999)
    expect("tempo least", kitty.tempo() == 20)
    kitty.set_tempo(300)
    expect("tempo", kitty.tempo() == 300)
    kitty.set_instrument("flute")
    kitty.reset_timer()
    kitty.play_drum("snare drum", 0.5)
    kitty.play_drum(3, 0.5)
    kitty.play_note(60, 0.5)
    kitty.rest(0.5)
    kitty.set_midi_instrument(1)
    kitty.play_midi_drum(38, 0.5)
    # Two and a half beats at 300 a minute are half a second.
    expect("beats", kitty.timer() > 0.45 and kitty.timer() < 3)
    kitty.set_tempo(60)


@kitty.when_touching("edge")
def edge_hat():
    global edges
    edges += 1


def run_sprites():
    global area
    area = "sprites"
    felix.speak()
    expect("felix x", felix.x_position() == 9)
    expect("felix y", felix.y_position() == 4)
    felix.nudge(3)
    expect("nudge", felix.x_position() == 12)
    felix.wounded()
    expect("lambda", felix.size() == 8)
    game.stamp()
    expect("backdrop", kitty.backdrop_name() == "plain")


@kitty.when_receive("ping")
def on_ping():
    global got_message
    got_message = 1


@kitty.when_cloned
def on_clone():
    global clones
    clones += 1


@kitty.when_key("q")
def ask_hat():
    kitty.ask("name")
    kitty.say(kitty.answer())


@kitty.when_key("space")
def hop():
    kitty.move(0)


@kitty.when_clicked
def poked():
    kitty.change_effect("color", 0)


@kitty.when_stage_clicked
def stage_click():
    kitty.change_effect("color", 0)


@kitty.when_backdrop("plain")
def arrived():
    kitty.change_effect("color", 0)


@kitty.when_loudness(100)
def loud_hat():
    kitty.change_effect("color", 0)


@kitty.when_timer(100000)
def late_hat():
    kitty.change_effect("color", 0)


def run_events():
    global got_message, clones, area
    area = "events"
    got_message = 0
    kitty.broadcast_and_wait("ping")
    expect("message", got_message == 1)
    before = clones
    kitty.create_clone("myself")
    kitty.wait(0.3)
    expect("clone", clones == before + 1)


passed = 0
failed = 0
failed_tests.clear()
run_values()
run_loops()
run_text()
run_conversions()
run_lists()
run_module_list()
run_list_calls()
run_list_answers()
run_rebuilt()
run_choices()
run_order()
run_joins()
run_grids()
run_made_grids()
run_machine()
run_bits()
run_dicts()
run_try()
run_finally()
run_tuples_sets()
run_none()
run_generators()
double = lambda n: n * 2
big_check = lambda n: n > 3
run_functions()
area = "lambda"
shown = 0
if big_check(4):
    shown = 1
expect("lam bool", shown == 1)
run_motion()
run_looks()
run_sensing()
run_hidden()
run_pen_shades()
run_music()
run_sprites()
run_events()
run_async()
kitty.say(f"passed {passed}")
kitty.wait(1.2)
kitty.say(f"failed {failed}")
 