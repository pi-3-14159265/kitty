# Generators: yield and next

A function with `yield` in it is a **generator**. It hands out values one at a time, and it pauses after each one.

```python
import kitty

def count_to(limit):
    n = 1
    while n <= limit:
        yield n
        n += 1

@kitty.green_flag
def start():
    for n in count_to(3):
        kitty.say_for(n, 1)
```

The sprite says 1, 2, and 3. Calling `count_to(3)` runs none of the code inside it. Each pass of the loop runs the function up to its next `yield`, takes that value, and leaves the function paused there. The next pass goes on from that spot, with every variable as it was.

## It can go on forever

Nothing is worked out before you ask for it, so a generator does not need an end:

```python
import kitty

def naturals():
    n = 1
    while True:
        yield n
        n += 1

def evens(source):
    for n in source:
        if n % 2 == 0:
            yield n

@kitty.green_flag
def start():
    for n in evens(naturals()):
        if n > 10:
            break
        kitty.say_for(n, 0.5)
```

The sprite says 2, 4, 6, 8, and 10. A generator can be the input of another function, as `naturals()` is here.

## next

`next` takes one value.

```python
numbers = naturals()
first = next(numbers)
second = next(numbers)
```

`first` is 1 and `second` is 2. `numbers` stays paused between the two lines, for as long as you like. Another call of `naturals()` starts a new generator with its own variables.

A generator that has ended has no more values. Give `next` a second value to get back instead:

```python
value = next(numbers, None)
if value is None:
    kitty.say("no more")
```

Without one, `next` gives `None`. Inside a `try` it raises `StopIteration`, as in Python. There, write `next` on a line of its own, as in `value = next(numbers)`:

```python
try:
    value = next(numbers)
    kitty.say(value)
except StopIteration:
    kitty.say("no more")
```

## More ways to use one

| Python | What it does |
| --- | --- |
| `for i, n in enumerate(count_to(3)):` | counts the values as they come |
| `items = list(count_to(3))` | puts every value in a new list |
| `items.extend(count_to(3))` | adds every value to a list |
| `[n * n for n in count_to(3) if n > 1]` | builds a list from the values |
| `yield x, y` | hands out two values, for `for x, y in ...` |
| `yield from other()` | hands out every value of another generator |
| `return` | ends the generator |

`yield from` works on lists and `range` too.

## Waiting inside a generator

A generator can use any Scratch block. One that waits holds up only the script that asked for the value:

```python
import kitty

def steps(count):
    for n in range(count):
        kitty.wait(0.5)
        yield n

@kitty.green_flag
def walk():
    for n in steps(5):
        kitty.move(10)
```

## Limits

- A value is a number, text, `True`, `False`, or `None`. A generator cannot hand out a list.
- `yield` stands on a line of its own. `x = yield` and `send` are not supported.
- Every `yield` in a function hands out the same number of values.
- A generator cannot have a decorator, be inside another function, or take `*args` or `**kwargs`.
- An input that takes a generator in one call cannot take a list in another. Write two functions.
- If you leave a loop early, the generator is dropped. A `finally` it was paused inside does not run. Python runs it.
- A generator that is still paused takes a place in the project's lists. Kitty frees the place when the generator ends or when its name gets a new value. It keeps the place of a generator you put in a list, and of one that a `finally` can still use after a `return`.
