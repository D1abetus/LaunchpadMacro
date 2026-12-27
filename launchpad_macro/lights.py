"""Works out what colour a pad has at a given moment."""
import colorsys
import math

FRAMES = 20             # colour changes per second
PULSE_TIME = 1.6        # seconds for one round of each light mode
BLINK_TIME = 1.0
RAINBOW_TIME = 4.0


def light(color, effect, x, y, now):
    """The (red, green, blue) of a pad whose colour is like #3b82f6."""
    now = int(now * FRAMES) / FRAMES
    if effect == "rainbow":     # the colours move across the pads
        hue = (now / RAINBOW_TIME - (x + y) / 18) % 1
        return tuple(round(255 * part) for part in colorsys.hsv_to_rgb(hue, 1, 1))
    level = 0 if effect == "off" else 1
    if effect == "pulse":
        level = 0.55 + 0.45 * math.cos(2 * math.pi * now / PULSE_TIME)
    elif effect == "blink":
        level = 1 if now % BLINK_TIME < BLINK_TIME / 2 else 0
    return tuple(round(int(color[i:i + 2], 16) * level) for i in (1, 3, 5))
