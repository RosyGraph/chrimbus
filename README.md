# Chrimbus

Welcome to the Chrimbus Workshop!

This year, the North Pole Electrical and Computational Illumination Society has commissioned an experimental window display of 250 individually programmable pixels.

Unfortunately, the elves typically responsible for programming this display are currently busy fixing bugs in the sleigh's confuddling retromatrix. The official NPECIS is therefore seeking assistance from programmers, artists, mathematicians, experts in VISUAL BASIC, microwave technology, meteorology, and merrimentology.

Write patterns. Run them on the Pi (or the visualizer). Enjoy blinking lights.

## Author your first pattern

To enhance the merriment of yourself and others, you must feed the Chrimbus display **JSON**. Here is the format:

```jsonc
{
  "version": 1, // don't change this
  "fps": 4, // frames per second
  "frames": [], // add your frames here
}
```

- `version` is always `1` (in the name of FUTURE PROGRESS).
- `fps` is an integer from 1 to 60. Bigger numbers make for "faster" animations.
- `frames` are where the interesting stuff happens! See the [animation format](spec/FORMAT.md) for all the details.

### A Chrimbus frame

Each _frame_ tells the display what lights (also called LEDs, pixels, pine needles, wise men, etc.) to show. A frame contains exactly 250 pixels.

Let's NOT look at a complete frame because it would take too much space to write here. Instead, let's look at an individual _pixel_ (or light or LED).

### A Chrimbus light

An individual pixel (light) has three _channels_ (just like your old TV).

```
[RED, GREEN, BLUE]
```

The _largest_ value a channel can hold is 255 and the _smallest_ value a channel can hold is 0.

<details>
<summary>Consider a pixel of `[255, 0, 0]`. What color does it show?</summary>

RED.
</details>

<details>
<summary>How about `[255, 255, 0]`?</summary>

YELLOW (light is additive)
</details>

<details>
<summary>How about `[255, 0, 255]`?</summary>

MAGENTA (light is additive)
</details>

<details>
<summary>How about `[200, 16, 46]`?</summary>

[Pantone 186 C](https://www.pantone.com/na/en-us/color-finder/186-c) or "santa's trousers"
</details>

### Okay, now actually a Chrimbus frame

There are 250 lights in my window. Look at the [basic example pattern](web/src/examples/basic.json)!

Each frame is the same: it has 250 lights.

```jsonc
{
  "version": 1, // don't change this
  "fps": 4, // frames per second
  "frames": [
    [
      [255, 0, 0],
      [0, 255, 0],
      [255, 0, 0],
      [0, 255, 0],
      [255, 0, 0],
      // Add 245 more pixels to complete the frame.
    ],
  ],
}
```

This would produce a VERY SHORT animation of alternating red and green lights. How festive!

### Too short though!

If the animation goes on a bit longer, then it will be more festive. Back to our previous example.

```jsonc
{
  "version": 1, // don't change this
  "fps": 4, // frames per second
  "frames": [
    [
      [255, 0, 0],
      [0, 255, 0],
      [255, 0, 0],
      [0, 255, 0],
      [255, 0, 0],
      // Add 245 more pixels to complete the frame.
    ],
    [
      // now start with green instead
      [0, 255, 0],
      [255, 0, 0],
      [0, 255, 0],
      [255, 0, 0],
      [0, 255, 0],
      // Add 245 more pixels to complete the frame.
    ],
  ],
}
```

Go on, copy and paste these pixels and make sure you put 250 pixels in each frame. You can put up to 18,000 frames in a Chrimbus pattern, and you need at least one.

### Using the visualizer

Visit the [Chrimbus visualizer](https://chrimbus.rosygraph.com) and upload the example you just created (or use the [basic example from the repo](web/src/examples/basic.json)). Congratulations, you have hand-wrought some festive merriment.

### The geometry map

The [geometry file](geometry/geometry.json) is the secret explorers' map.

You may have noticed that the first pixel is near the bottom right of the display, and the last pixel is near the bottom left. But where are the top left and top right? The coordinates are approximate, so let's find the LEDs nearest those corners:

```python
import json
from pathlib import Path

geometry = json.loads(Path("geometry/geometry.json").read_text())
pixels = geometry["pixels"]
ratio = geometry["ratio"]

top_left = min(
    pixels,
    key=lambda i: (pixels[i][0] * ratio) ** 2 + pixels[i][1] ** 2,
)
top_right = min(
    pixels,
    key=lambda i: ((1 - pixels[i][0]) * ratio) ** 2 + pixels[i][1] ** 2,
)
```

That gives LED 235 at the top left and LED 13 at the top right. Illuminating these two pixels is not actually that impressive by itself.

One easy way to leverage `geometry.json` is by using inequalities. Try to figure out what this snippet does.

```python
frame = [
    [255, 255, 255] if geometry["pixels"][str(i)][0] < 0.5 else [200, 16, 46]
    for i in range(250)
]
```

<details>
<summary>Click to reveal the answer</summary>

For each LED, it checks the x coordinate in the geometry map: LEDs left of the halfway point (`x < 0.5`) glow white, and LEDs on the right glow Santa's trousers red (`[200, 16, 46]`).

</details>

Now you have everything you need to write your own patterns in whatever language you choose. Try experimenting with different coordinate systems (polar coordinates are especially good for chilly winter patterns).

The [LEDMatrix helper](examples/python/v0_support/led_matrix.py) provides convenience methods to this end.

---

[(Original implementation)](https://github.com/RosyGraph/chrimbus/tree/v0)
