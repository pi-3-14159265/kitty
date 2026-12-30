## LEGO WeDo 2.0

These blocks turn on the WeDo 2.0 extension, which drives a real LEGO hub with motors and sensors. The hub connects in the Scratch editor, with Scratch Link. `kitty run` cannot connect one: there the motors, the light, and the notes do nothing, and the sensors read `0`.

Each block that sends something to the hub waits a moment for it.

### kitty.when_wedo_distance

Run this function when the distance sensor passes a number.

**compare:** `<` or `>`.

**value:** the distance to compare with.

```python
@kitty.when_wedo_distance("<", 5)
def something_close():
    kitty.wedo_motor_off()
```

### kitty.when_wedo_tilted

Run this function when the tilt sensor is tilted.

**direction:** `any`, `up`, `down`, `left`, or `right`. The default is `any`.

```python
@kitty.when_wedo_tilted("up")
def lifted():
    kitty.say("whee")
```

### kitty.wedo_motor_on_for

Turn a motor on, and wait until it stops.

**motor:** `motor`, `motor a`, `motor b`, or `all motors`. `motor` is every motor too.

**seconds:** how long to run it, up to `15`.

```python
kitty.wedo_motor_on_for("motor", 1)
```

### kitty.wedo_motor_on

Turn a motor on.

**motor:** as in `kitty.wedo_motor_on_for`. The default is `motor`.

```python
kitty.wedo_motor_on()
```

### kitty.wedo_motor_off

Turn a motor off.

**motor:** as in `kitty.wedo_motor_on_for`. The default is `motor`.

```python
kitty.wedo_motor_off("motor a")
```

### kitty.wedo_motor_power

Set a motor's power, and turn it on.

**motor:** as in `kitty.wedo_motor_on_for`.

**power:** `0` to `100`.

```python
kitty.wedo_motor_power("motor", 50)
```

### kitty.wedo_motor_direction

Set which way a motor turns.

**motor:** as in `kitty.wedo_motor_on_for`.

**direction:** `this way`, `that way`, or `reverse`, which turns it around.

```python
kitty.wedo_motor_direction("motor", "reverse")
```

### kitty.wedo_light

Set the color of the hub's light.

**color:** `0` to `100`. `0` is red, `33` is green, and `67` is blue.

```python
kitty.wedo_light(50)
```

### kitty.wedo_note

Play a note on the hub, and wait.

**note:** `25` to `125`. `60` is middle C.

**seconds:** how long to play it, up to `3`.

```python
kitty.wedo_note(60, 0.5)
```

### kitty.wedo_distance

What the distance sensor reads.

```python
kitty.say(kitty.wedo_distance())
```

### kitty.wedo_tilted

True while the tilt sensor is tilted 15 degrees or more.

**direction:** `any`, `up`, `down`, `left`, or `right`. The default is `any`.

```python
if kitty.wedo_tilted():
    kitty.say("tilted")
```

### kitty.wedo_tilt_angle

How far the tilt sensor is tilted, in degrees.

**direction:** `up`, `down`, `left`, or `right`.

```python
kitty.say(kitty.wedo_tilt_angle("up"))
```
