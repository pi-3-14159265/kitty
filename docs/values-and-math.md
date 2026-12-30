## Values and math

A name at the top of a sprite, holding a number, text, list, or dictionary, declares that value. A later assignment compiles to `set`.

```python
score = 0
name = "Ada"
score = score + 1
score += 1
score -= 1
score *= 2
score /= 2
score //= 2
score %= 2
```

`+=` and `-=` are Scratch's change block. `*=`, `/=`, `//=`, `%=`, and the [bitwise ones](#bitwise-math) set the variable to that result. `//` is floor of the division.

`+`, `-`, `*`, `/`, `//`, and `%` are the operator blocks. `+` on text joins text, when Kitty can see that it is text: see [Add or join](#add-or-join). There is no number block named `kitty.add`. `kitty.add` adds an item to a list.

```python
kitty.say(score // 2)
kitty.say("Hello " + name)
```

Comparisons are `>`, `<`, `>=`, `<=`, `==`, and `!=`. `and`, `or`, and `not` are the boolean blocks.

```python
if score > 10 and kitty.touching("edge"):
    kitty.hide()
```

### Bitwise math

`&`, `|`, `^`, `~`, `<<`, and `>>` work on whole numbers and give the same answers as Python, below zero too. So do `&=`, `|=`, `^=`, `<<=`, and `>>=`.

```python
flags = 0

def set_carry(total):
    global flags
    if total & 0x100:
        flags |= 1
    else:
        flags &= ~1
```

| Python | What it does |
| --- | --- |
| `a & b` | Keeps the bits that both have |
| `a \| b` | Keeps the bits that either has |
| `a ^ b` | Keeps the bits that only one has |
| `~a` | Turns every bit over, which is `-a - 1` |
| `a << n` | Moves the bits up: `a * 2 ** n` |
| `a >> n` | Moves the bits down: `a // 2 ** n` |

`if`, `while`, `not`, and `kitty.wait_until` take bits as a test, as in `if flags & 1:`. The test is true when the answer is not 0.

`&`, `|`, and `^` also join two conditions, as in `(a > 1) & (b > 1)`. Put each condition in parentheses. `and` and `or` are easier to read and make the same blocks.

Numbers can be written as `0xFF`, `0b1010`, or `0o17`.

Limits:

- Both sides must be whole numbers. A fraction, or text that is not a number, gives a wrong answer with no error when it comes up while the project runs. Use `int(x) & 3`.
- Answers are exact up to 9007199254740991, which is `2 ** 53 - 1`. Python has no limit. Use `(a << 8) & 0xFFFF` to keep a number small.
- A shift is from 0 to 1023 places.
- `&`, `|`, and `^` do not work on [sets](tuples-and-sets.md) or dictionaries.

Scratch has no bitwise blocks, so Kitty builds these from math and lists. See [Bitwise math in fast builds](fast.md#bitwise-math) for what each one costs.

### None

`None` means "no value yet". Test for it with `is None` and `is not None`.

```python
best = None

def finish(time):
    global best
    if best is None or time < best:
        best = time
```

A function whose `return` never runs gives `None`:

```python
def find_even(numbers):
    for n in numbers:
        if n % 2 == 0:
            return n

if find_even([1, 3, 5]) is None:
    kitty.say("no even number")
```

Scratch has no empty value, so Kitty keeps the text `None`. A variable that holds the text `"None"`, or `"none"`, is therefore `None` too. An input can have `None` as its default, also one that takes a list, as in `def show(items=None):`. A list variable of its own cannot be `None`. Use an empty list.

`is` and `is not` also compare two lists or dictionaries. `a is b` is true when both names point at the same one. For numbers and text, `is` does the same as `==`.

### Math functions

`import math` and `from math import sin` both work. Sine, cosine, tangent, and their inverses take radians, the same as Python. A full turn is `2 * math.pi` radians, about 6.28, which is the same turn as 360 degrees. A quarter turn is `math.pi / 2`, the same as 90 degrees. `math.pi` and `math.e` are the usual constants. `kitty.sin` stays in degrees, because that is the Scratch block.

```python
import math

kitty.say(math.sin(math.pi / 2))
kitty.say(math.sqrt(9))
kitty.say(math.floor(1.8))
kitty.say(math.ceil(1.2))
kitty.say(math.log(8))
kitty.say(math.log10(100))
kitty.say(math.exp(1))
kitty.say(abs(-3))
kitty.say(round(1.6))
```

| Python | Scratch block |
| --- | --- |
| `math.sin`, `math.cos`, `math.tan` | sin, cos, tan, after converting radians to degrees |
| `math.asin`, `math.acos`, `math.atan` | asin, acos, atan, then converted back to radians |
| `math.floor` | floor |
| `math.ceil` | ceiling |
| `math.sqrt` | sqrt |
| `math.log` | natural log |
| `math.log10` | log base 10 |
| `math.exp` | e raised to a power |
| `math.fabs`, `abs` | abs |
| `round` | round |

`kitty.sin(90)` is sine of 90 degrees. `math.sin(math.pi / 2)` is the same result, measured in radians. `len` reads the length of a list, a dictionary, or text.

### Convert values: int, float, str, and chr

These are Python's own functions. There is nothing to import, and no `kitty.` in front.

```python
import kitty


@kitty.green_flag
def birthday():
    kitty.ask("How old are you?")
    age = int(kitty.answer())
    kitty.say("Next year you will be " + str(age + 1))
```

| Python | What it gives | Example |
| --- | --- | --- |
| `int(value)` | A whole number. The part after the decimal point is cut off, toward zero | `int(3.7)` is `3`, `int(-3.7)` is `-3` |
| `float(value)` | A number, with its decimals | `float("2.50")` is `2.5` |
| `str(value)` | Text | `str(5) + str(6)` is `"56"` |
| `chr(code)` | The character with that Unicode number | `chr(65)` is `"A"` |

`round(n)` goes to the nearest whole number, and `math.floor(n)` always goes down. `int(n)` does neither: it goes toward zero.

`int("ff", 16)` reads text in another base. Both values must be written in the code.

`float("inf")` is bigger than every number, and `float("-inf")` is smaller, which is a good start for a best score:

```python
best = float("inf")
```

#### Letters from numbers

`chr` counts through the alphabet from 65 for `A`, 97 for `a`, and 48 for `0`:

```python
@kitty.green_flag
def alphabet():
    for i in range(26):
        kitty.say(chr(65 + i))
        kitty.wait(0.2)
```

With a number written in the code, as in `chr(9731)` or `chr(128512)`, every character works. With a number worked out while the project runs, `chr` knows 9 to 255: English letters, digits, punctuation, and most accented letters of Western Europe. Any other number gives empty text. Scratch has no block for this, so Kitty keeps those letters in a variable named `.chr` on the sprite.

#### Add or join

Scratch does not mark a value as a number or as text, so Kitty decides from your code whether `+` adds or joins. It joins when either side is text in quotes, an f-string, `str(...)`, `chr(...)`, another join, or a conditional with one of those in it, such as `("s" if n > 1 else "")`. Everything else is added, and that includes a variable that holds text:

```python
first = "Ada"
last = "Lovelace"
kitty.say(first + last)            # 0: Kitty sees two variables, and adds them
kitty.say(str(first) + last)       # AdaLovelace
kitty.say(first + " " + last)      # Ada Lovelace
```

`+=` follows the same rule, so `text += str(n)` and `text += "!"` add to the end of the text.

`-`, `*`, and `/` do not work on `str(...)` or `chr(...)`. Kitty stops with an error, also for `str(n) * 3`, which repeats text in Python.

#### What differs from Python

- Text that is not a number gives `0` while the project runs, as everywhere in Scratch. Python would stop with an error. `int("abc")` written in the code is a compile error.
- `int` of text with a decimal point works while the project runs: `int(kitty.answer())` is `3` for the answer `3.7`.
- Scratch has one kind of number, so `str(5.0)` is `5`, not `5.0`.
- `str` of a condition is `True` or `False`, as in Python. Saying the condition itself shows `true` or `false`.
- `float("nan")` is a compile error, because Scratch reads it as 0.
- A list or dictionary cannot be converted. Use `", ".join(items)` for a list.
