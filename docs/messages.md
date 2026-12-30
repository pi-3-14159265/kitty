## Messages

### kitty.broadcast

Send a message and keep going. Every `@kitty.when_receive` for that message starts, and this script does not wait for them.

**message:** the message name. The sender and the receiver have to use the same text.

```python
kitty.broadcast("go")
```

### kitty.broadcast_and_wait

Send a message and wait until every script that received it has finished. Use this when the next block should happen after the other sprites are done.

**message:** the message name.

```python
kitty.broadcast_and_wait("go")
```

### async and await

These are another way to write the same two blocks. You never need them.

`async def` makes a script that starts when it receives a message with the function's name. Calling the function sends the message, like `kitty.broadcast`. `await` sends it and waits for the script to finish, like `kitty.broadcast_and_wait`.

```python
import kitty

async def jump(height):
    for _ in range(height):
        kitty.change_y(1)
        kitty.wait(0.01)

@kitty.green_flag
async def start():
    jump(20)
    kitty.say("jumping")
    kitty.wait(1)
    await jump(10)
    kitty.say("landed")
```

| Python | Scratch |
| --- | --- |
| `async def jump():` | when I receive [jump] |
| `jump()` | broadcast [jump] |
| `await jump()` | broadcast [jump] and wait |
| `await kitty.broadcast("go")` | broadcast [go] and wait |

This is not quite Python's `await`. In Python `jump()` without `await` does nothing.

- The name is a normal message. `kitty.broadcast("jump")` in any sprite starts `jump`, and `@kitty.when_receive("jump")` hears `jump()`. Calling `jump` again while it is still running starts it over, because Scratch runs one copy of a script at a time.
- Inputs travel in shared variables, so they can be numbers, text, `True`, `False`, or `None`, not lists. `kitty.broadcast("jump")` sends no inputs: `jump` gets the ones sent last, or the defaults if there are none yet.
- An `async` function gives no answer back. `return` on its own ends it.
- In a sprite class, the message has the sprite's name in it. `dog.jump()` sends `dog.jump`, and only `dog` jumps.
- `await` works in every function, with or without `async`. `await kitty.wait(1)` is the same as `kitty.wait(1)`.
