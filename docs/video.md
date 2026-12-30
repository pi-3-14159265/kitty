## Video

These blocks turn on the Video Sensing extension. The camera's picture shows behind the sprites, and the blocks tell how it moves.

A project with these blocks opens with the camera on, as in Scratch, so the browser asks to use it. To start with it off, write this in `stage.py`:

```python
kitty.start_with(video="off")
```

`kitty.start_with` also takes `video_transparency`. The default is `50`. `kitty run` uses your camera too, and the picture stays on your computer.

### kitty.when_video_motion

Run this function when the camera sees more motion under this sprite than a number.

**value:** the amount of motion to pass, from `0` to `100`.

```python
@kitty.when_video_motion(10)
def waved_at():
    kitty.say("hi!")
```

### kitty.turn_video

Turn the camera on or off.

**state:** `on`, `off`, or `on flipped`. `on` works like a mirror.

```python
kitty.turn_video("on")
```

### kitty.set_video_transparency

Set how see-through the picture is.

**percent:** `0` shows the picture fully, and `100` hides it.

```python
kitty.set_video_transparency(50)
```

### kitty.video

How the picture moves.

**what:** `motion` for how much, from `0` to `100`. `direction` for which way, as in `kitty.direction`.

**where:** `sprite` for the part under this sprite, or `stage` for the whole picture. The default is `sprite`.

```python
if kitty.video("motion") > 20:
    kitty.point_in_direction(kitty.video("direction"))
```

`motion` is `-1` until the camera gives its first pictures.
