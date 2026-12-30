## try and except

`try` / `except` catches `raise` only. Scratch does not turn its own problems into exceptions. A bad index, a missing dictionary key, division by zero, and an unknown name do not jump into `except`. Write `raise` when you want the `except` block to run. `except` and `except Exception` both catch that `raise`. `except Exception as problem` stores the message in `problem`. `else` runs when nothing was raised. `finally` always runs, also when the code above it leaves early. See [finally](#finally).

```python
try:
    raise Exception("missing")
except Exception as problem:
    kitty.say(problem)
else:
    kitty.say("ok")
finally:
    kitty.say("done")
```

`except StopIteration` catches the end of a [generator](generators.md#next).

A `raise` needs an `except` around it. A `try` with only a `finally` passes the `raise` on to the `try` around that one.

### finally

`finally` runs before `return`, `break`, `continue`, or `raise` leaves the `try`:

```python
def open_door(key):
    kitty.show()
    try:
        if key != 7:
            return "locked"
        kitty.wait(1)
        return "open"
    finally:
        kitty.hide()
```

The sprite hides both times. The answer is worked out first, so changing a variable in `finally` does not change the answer.

A `return` or `break` inside the `finally` itself replaces the one that was waiting. Python does the same, and newer versions warn about it. `kitty.stop` stops the script at once, so `finally` does not run.
