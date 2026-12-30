## Music

These blocks turn on the Music extension. A drum, a rest, or a note waits until its beats are over, so the next line starts on time. `kitty run` plays them.

```python
notes = [60, 62, 64, 65, 67]

@kitty.green_flag
def tune():
    kitty.set_tempo(120)
    kitty.set_instrument("flute")
    for note in notes:
        kitty.play_note(note, 0.5)
    kitty.play_drum("crash cymbal", 1)
```

### kitty.play_drum

Play a drum and wait.

**drum:** a name from the list, or its number.

**beats:** how many beats to wait. At the usual tempo of 60, a beat is one second.

```python
kitty.play_drum("snare drum", 0.25)
kitty.play_drum(1, 0.25)
```

| Number | Drum | Number | Drum | Number | Drum |
| --- | --- | --- | --- | --- | --- |
| 1 | `snare drum` | 7 | `tambourine` | 13 | `bongo` |
| 2 | `bass drum` | 8 | `hand clap` | 14 | `conga` |
| 3 | `side stick` | 9 | `claves` | 15 | `cabasa` |
| 4 | `crash cymbal` | 10 | `wood block` | 16 | `guiro` |
| 5 | `open hi-hat` | 11 | `cowbell` | 17 | `vibraslap` |
| 6 | `closed hi-hat` | 12 | `triangle` | 18 | `cuica` |

A variable that picks the drum holds the number.

### kitty.rest

Wait for a number of beats, playing nothing.

**beats:** how many beats.

```python
kitty.rest(0.25)
```

### kitty.play_note

Play a note with this sprite's instrument, and wait.

**note:** `0` to `130`. `60` is middle C, and each step is one key on a piano.

**beats:** how many beats.

```python
kitty.play_note(60, 0.25)
```

### kitty.set_instrument

Set the instrument that this sprite's notes use. Each sprite has its own.

**instrument:** a name from the list, or its number.

```python
kitty.set_instrument("electric guitar")
kitty.set_instrument(5)
```

| Number | Instrument | Number | Instrument | Number | Instrument |
| --- | --- | --- | --- | --- | --- |
| 1 | `piano` | 8 | `cello` | 15 | `choir` |
| 2 | `electric piano` | 9 | `trombone` | 16 | `vibraphone` |
| 3 | `organ` | 10 | `clarinet` | 17 | `music box` |
| 4 | `guitar` | 11 | `saxophone` | 18 | `steel drum` |
| 5 | `electric guitar` | 12 | `flute` | 19 | `marimba` |
| 6 | `bass` | 13 | `wooden flute` | 20 | `synth lead` |
| 7 | `pizzicato` | 14 | `bassoon` | 21 | `synth pad` |

### kitty.set_tempo

Set the tempo. Every sprite uses the same one. `kitty.start_with(tempo=90)` in `stage.py` sets the tempo a project opens with.

**tempo:** beats per minute, from `20` to `500`.

```python
kitty.set_tempo(120)
```

### kitty.change_tempo

Change the tempo.

**amount:** how many beats per minute to add.

```python
kitty.change_tempo(20)
```

### kitty.tempo

The tempo, in beats per minute.

```python
kitty.say(kitty.tempo())
```

Scratch also has two hidden blocks for MIDI numbers. See [Hidden and hacked blocks](hidden-blocks.md#kittyplay_midi_drum).
