"""MIDI protocol for each Launchpad family. Pure functions, no I/O.

Pads use (x, y) with (0, 0) at the top left. Row 0 is the round button row
above the grid and column 8 is the round button column to its right.
"""
from dataclasses import dataclass

NOVATION = (0xF0, 0x00, 0x20, 0x29, 0x02)


@dataclass(frozen=True)
class Model:
    key: str
    name: str
    port_names: tuple      # lower-case fragments of the MIDI port name
    sysex_id: int = 0
    second_port: bool = False   # pads are on the device's second interface
    mk3: bool = False

    def _sysex(self, *data):
        return bytes((*NOVATION, self.sysex_id, *data, 0xF7))

    def enter(self):
        """Messages that make the pads and LEDs ours."""
        if self.mk3:
            return [self._sysex(0x0E, 1)]       # programmer mode
        if self.key == "pro":
            return [self._sysex(0x21, 0)]       # Live mode
        if self.key == "mk2":
            return [self._sysex(0x22, 0)]       # session layout
        return [bytes((0xB0, 0, 0))]            # reset

    def leave(self):
        """Messages that hand the device back to its normal state."""
        if self.mk3:
            return [self._sysex(0x0E, 0)]
        if self.key == "pro":
            return [self._sysex(0x21, 1)]
        if self.key == "mk2":
            return [self._sysex(0x0E, 0)]       # all LEDs off
        return [bytes((0xB0, 0, 0))]

    def decode(self, status, number, value):
        """Return (x, y, pressed), or None if this is not a pad event."""
        kind = status & 0xF0
        if kind == 0x80:
            kind, value = 0x90, 0
        if kind not in (0x90, 0xB0):
            return None
        if self.key in ("mk1", "mk2") and kind == 0xB0:
            x, y = number - 104, 0
        elif self.key == "mk1":
            x, y = number % 16, number // 16 + 1
        else:
            x, y = number % 10 - 1, 9 - number // 10
        if not (0 <= x <= 8 and 0 <= y <= 8) or (x, y) == (8, 0):
            return None
        return x, y, value > 0

    def led(self, x, y, rgb):
        """Message that sets one LED to an (r, g, b) colour, 0-255 each."""
        r, g, b = rgb
        if self.key == "mk1":
            # Red and green LEDs only, so blue is shown as green.
            red, green = _level(r), _level(max(g, b))
            velocity = green << 4 | 0x0C | red
            if y == 0:
                return bytes((0xB0, 104 + x, velocity))
            return bytes((0x90, (y - 1) * 16 + x, velocity))
        if self.key == "mk2" and y == 0:
            number = 104 + x
        else:
            number = (9 - y) * 10 + x + 1
        if self.mk3:
            return self._sysex(0x03, 3, number, r >> 1, g >> 1, b >> 1)
        return self._sysex(0x0B, number, r >> 2, g >> 2, b >> 2)


def _level(value):
    return (value + 42) // 85


# The first match wins, so the generic "launchpad" entry must stay last.
MODELS = (
    Model("minimk3", "Launchpad Mini MK3", ("lpminimk3", "launchpad mini mk3"),
          0x0D, second_port=True, mk3=True),
    Model("x", "Launchpad X", ("lpx", "launchpad x"),
          0x0C, second_port=True, mk3=True),
    Model("promk3", "Launchpad Pro MK3", ("lppromk3", "launchpad pro mk3"),
          0x0E, mk3=True),
    Model("mk2", "Launchpad MK2", ("launchpad mk2",), 0x18),
    Model("pro", "Launchpad Pro", ("launchpad pro",), 0x10),
    Model("mk1", "Launchpad / Mini / S", ("launchpad",)),
)


def identify(port_name):
    name = port_name.lower()
    return next((m for m in MODELS if any(p in name for p in m.port_names)), None)


def choose_port(model, names):
    """Pick the index of the interface that carries pad events.

    Windows calls the second interface "MIDIIN2 (LPX MIDI)", macOS calls it
    "Launchpad X LPX MIDI Out" and Linux "Launchpad X MIDI 2".
    """
    matches = [i for i, name in enumerate(names) if identify(name) == model]
    if not matches:
        return None

    def rank(i):
        name = names[i].lower()
        second = any(t in name for t in ("midiin2", "midiout2", "midi 2"))
        third = any(t in name for t in ("midiin3", "midiout3", "midi 3"))
        side = "daw" in name or "din" in name or third
        return side, second != model.second_port, i

    return min(matches, key=rank)
