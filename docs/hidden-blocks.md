## Hidden and hacked blocks

Scratch 3.0 still runs blocks that its palette no longer shows. Some come from Scratch 1.4 and 2.0, and some were never finished. "Hacked blocks" are these blocks, and normal blocks with a value that the menus do not offer. Kitty has every one that does something.

They run in Scratch, in TurboWarp, and in `kitty run`. The Scratch editor shows them in a script like any other block, but you cannot drag a new one from the palette.

`kitty decomp` turns them back into the same Python.

### kitty.when_touching

Run this function when this sprite starts touching something.

**target:** `edge`, `mouse-pointer`, or a sprite name.

```python
@kitty.when_touching("edge")
def bump():
    kitty.turn_right(180)
```

### kitty.while_

Repeat a `with` block while a condition is true. `while condition:` does the same with a `repeat until` block, and you can use either. The name ends in `_` because `while` is a Python word.

**condition:** a comparison, `touching`, or another boolean.

```python
with kitty.while_(kitty.mouse_down()):
    kitty.move(10)
```

### kitty.for_each

Run a `with` block once for each number from 1, counting in a variable.

**variable:** the variable that counts. Create it first.

**times:** how many times. Scratch reads it again before each pass.

```python
i = 0
with kitty.for_each(i, 10):
    kitty.say_for(i, 0.5)
```

`break`, `continue`, and `return` work inside `kitty.while_` and `kitty.for_each`. With them, Kitty builds the loop from other blocks.

### kitty.all_at_once

Run a `with` block once. In Scratch 2.0 this ran the blocks without a screen refresh. In Scratch 3.0 it changes nothing. For a script without screen refresh, use a custom block.

```python
with kitty.all_at_once():
    kitty.move(10)
```

### kitty.counter

Scratch's hidden counter. The whole project shares one. It starts at 0 when the project opens, and the green flag does not reset it.

```python
kitty.say(kitty.counter())
```

### kitty.increment_counter

Add 1 to the counter.

```python
kitty.increment_counter()
```

### kitty.clear_counter

Set the counter to 0.

```python
kitty.clear_counter()
```

### kitty.loud

True while the loudness is over 10.

```python
if kitty.loud():
    kitty.say("shh")
```

### kitty.set_pen_hue

Set the pen color by a number, as in Scratch 2.0.

**hue:** `0` to `200`. `0` is red, `67` is green, and `133` is blue.

```python
kitty.set_pen_hue(133)
```

`kitty.change_pen_color` is the block that changes it.

### kitty.set_pen_shade

Set how light the pen color is, as in Scratch 2.0.

**shade:** `0` is nearly black, `50` is the full color, and `100` is nearly white.

```python
kitty.set_pen_shade(80)
```

### kitty.change_pen_shade

Change how light the pen color is.

**amount:** how much to add to the shade.

```python
kitty.change_pen_shade(-10)
```

### kitty.play_midi_drum

Play a drum by its MIDI number, as Scratch 1.4 did, and wait.

**drum:** `35` to `81`.

**beats:** how many beats to wait.

```python
kitty.play_midi_drum(38, 0.25)
```

### kitty.set_midi_instrument

Set the instrument by its MIDI number, as Scratch 1.4 did.

**instrument:** `1` to `128`.

```python
kitty.set_midi_instrument(74)
```

### kitty.stage_name

The stage's name, which is always `Stage`. This is an example block that Scratch's makers left in.

```python
kitty.say(kitty.stage_name())
```

### kitty.is_turbowarp

True when the project runs in [TurboWarp](https://turbowarp.org). In Scratch it is always false.

```python
if kitty.is_turbowarp():
    kitty.say("fast lane")
```

### kitty.is_compiled

True in TurboWarp while its compiler is on. In Scratch it is always false.

```python
if kitty.is_compiled():
    kitty.say("compiled")
```

## Values the menus do not offer

| Python | What Scratch does |
| --- | --- |
| `kitty.key_pressed("/")`, `@kitty.when_key("=")` | Checks a key that the menu does not have. |
| `kitty.key_pressed(65)` | Checks a key by its code: 32 for space, 37 to 40 for the arrows, and 48 to 90 for digits, letters, and some symbols. |
| `kitty.switch_costume("previous costume")` | Goes back one costume. `"next costume"` works too. |
| `kitty.switch_costume(2)`, `kitty.switch_backdrop(2)`, `kitty.start_sound(2)` | Uses the one with that name. With no such name, it counts from 1. |
| `kitty.point_towards("random direction")` | Points any way. |
| `kitty.delete("any", items)` | Picks a random item, the same as `"random"`. |
| `kitty.stop("other scripts in stage")` | Stops the other scripts of this sprite, the same as `"other scripts"`. |
| `kitty.property_of("background #", "stage")` | The backdrop's number, by its Scratch 1.4 name. |
| `with kitty.repeat(float("inf")):` | Repeats until `break`, `return`, or a stop. |
| `kitty.set_size(float("inf"))` | Makes the sprite as big as Scratch lets it be. |

Scratch reads only the first letter of a key name it does not know, so `"shift"` checks the S key.

## What Kitty leaves out

These load in Scratch 3.0 and do nothing, so Kitty has no block for them:

- scroll right, scroll up, align scene, x scroll, and y scroll
- hide all sprites, set stretch, and change stretch
- user id
- the second example block, with a picture in it

Blocks that Scratch 3.0 cannot load are left out too, such as the PicoBoard and WeDo 1.0 blocks.
