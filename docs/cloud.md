# Cloud variables

A cloud variable is shared by everyone playing the project at the same time.
When one player changes it, every other player sees the new value a moment
later. On scratch.mit.edu, Scratch's servers share it. With `kitty run`, every
page playing the project on your computer shares it, so two browser tabs are
two players.

## Declare one

```python
import kitty

clicks = kitty.variable("clicks", 0, cloud=True)
```

A cloud variable lives on the stage, like one with `shared=True`. Every file
that uses it declares it the same way: `cloud=True` and the same starting
value. A file that leaves out `cloud=True` names a different variable, so
Kitty stops with an error.

Scratch names it `☁ clicks`. In Python it is still `clicks`. Writing
`kitty.variable("☁ clicks", 0, cloud=True)` gives the same variable.

`show=True` works as it does for any variable.

## Scratch's rules

- **Numbers only.** A cloud variable starts at a number, so Kitty refuses
  `kitty.variable("name", "Ada", cloud=True)`. Text that is a number, such as
  `"0042"`, is allowed, and keeps every digit. When a script sets one to
  text, it changes on that player's screen only: Scratch does not send it to
  the others, and neither does `kitty run`. The browser's console says why.
- **Up to 256 characters.** A longer number is not sent either. To share text,
  turn each letter into digits, such as two digits for each letter, and back.
- **10 per project on scratch.mit.edu.** Kitty builds a project with more and
  warns you: Scratch's website makes the ones after the tenth into ordinary
  variables, which stop being shared. `kitty run` shares all of them.

On scratch.mit.edu, cloud variables are shared only in a shared project, and
only for players who are signed in.

## Play with two players

```bash
kitty build game/
kitty run game.sb3
```

Open the address `kitty run` prints in a second tab or window. Each page is
one player. Press keys in one, and the other follows. A page that opens later
starts with the values the others left.

`kitty.username()` gives each page a name such as `player4821`. Add `?user=`
to the address to choose one:

```text
http://127.0.0.1:52133/?user=Ada
http://127.0.0.1:52133/?user=Bea
```

The line under the stage says `Cloud on, playing as Ada` when the project has
cloud variables.

The values last while `kitty run` does. A reload with `--watch` keeps them.
Press **Ctrl+C**, and the next run starts from the values saved in the `.sb3`.
The address works only on your computer, so every player is on your computer.
To play with people on other computers, share the project on scratch.mit.edu.

With `--verbose`, each change is printed:

```text
[cloud] ☁ clicks = 3 (from Ada)
```

## Example

`stage.py` shows the count:

```python
import kitty

clicks = kitty.variable("clicks", 0, cloud=True, show=True)
```

`cat.py` counts the space bar presses of every player:

```python
import kitty

clicks = kitty.variable("clicks", 0, cloud=True)


@kitty.when_key("space")
def add():
    global clicks
    clicks += 1


@kitty.green_flag
def show():
    while True:
        kitty.say(kitty.join(kitty.join(kitty.username(), " sees "), clicks))
        kitty.wait(0.1)
```

Build the folder, run it, and open the address twice, once with `?user=Ada`
and once with `?user=Bea`. Press space in Ada's tab three times, and Bea's cat
says `Bea sees 3`.

## Decompiling

`kitty decomp` keeps cloud variables. See
[Turn a Scratch project into Python](decompile.md#a-sprite-file).
