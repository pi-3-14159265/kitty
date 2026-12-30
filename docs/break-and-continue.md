## break and continue

`break` leaves the loop. `continue` skips the rest of this pass and goes on to the next one. A `for` loop still steps forward after `continue`.

```python
for i in range(10):
    if i == 2:
        continue
    if i == 5:
        break
    kitty.say(i)
```

### else on a loop

`else` after a `for` or `while` loop runs when the loop ends on its own. It does not run when `break` ends the loop. Use it to say what happens when a search finds nothing:

```python
for i in range(len(names)):
    if names[i] == "ada":
        kitty.say(i)
        break
else:
    kitty.say("not here")
```
