"""Hotkey names and the code that sends real key presses and clicks."""
import sys
import threading

# our name -> pynput Key attribute
SPECIAL = {
    "ctrl": "ctrl", "shift": "shift", "alt": "alt", "alt_gr": "alt_gr", "win": "cmd",
    "enter": "enter", "esc": "esc", "tab": "tab", "space": "space",
    "backspace": "backspace", "delete": "delete", "insert": "insert",
    "home": "home", "end": "end", "page_up": "page_up", "page_down": "page_down",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "caps_lock": "caps_lock", "num_lock": "num_lock", "scroll_lock": "scroll_lock",
    "print_screen": "print_screen", "pause": "pause", "menu": "menu",
    "play_pause": "media_play_pause", "next_track": "media_next",
    "previous_track": "media_previous", "volume_up": "media_volume_up",
    "volume_down": "media_volume_down", "mute": "media_volume_mute",
    **{f"f{n}": f"f{n}" for n in range(1, 21)},
}
ALIASES = {"control": "ctrl", "cmd": "win", "windows": "win", "escape": "esc",
           "return": "enter", "del": "delete", "plus": "+"}


def parse_hotkey(text):
    """'Ctrl+Shift+S' -> ['ctrl', 'shift', 's']. Raises ValueError if invalid."""
    text = text.strip().lower()
    if text == "+":
        return ["+"]
    if text.endswith("++"):
        text = text[:-1] + "plus"
    keys = []
    for part in text.split("+"):
        part = part.strip().replace(" ", "_")
        part = ALIASES.get(part, part)
        if part not in SPECIAL and len(part) != 1:
            raise ValueError(f"Unknown key: {part or '(empty)'}")
        keys.append(part)
    return keys


class SystemInput:
    """Sends input to the operating system through pynput."""

    def __init__(self):
        from pynput import keyboard, mouse
        self._kb, self._mouse = keyboard, mouse
        self._keys, self._pointer = keyboard.Controller(), mouse.Controller()
        self._lock = threading.Lock()

    def _key(self, name):
        if name in SPECIAL:
            return getattr(self._kb.Key, SPECIAL[name])
        if sys.platform == "win32" and name.isascii() and name.isalnum():
            # The virtual key code works whatever the keyboard layout is.
            return self._kb.KeyCode.from_vk(ord(name.upper()))
        return self._kb.KeyCode.from_char(name)

    def press(self, name):
        with self._lock:
            self._keys.press(self._key(name))

    def release(self, name):
        with self._lock:
            self._keys.release(self._key(name))

    def type(self, text):
        with self._lock:
            self._keys.type(text)

    def mouse(self, action):
        with self._lock:
            if action.startswith("scroll"):
                self._pointer.scroll(0, 1 if action == "scroll_up" else -1)
            elif action == "double":
                self._pointer.click(self._mouse.Button.left, 2)
            else:
                self._pointer.click(getattr(self._mouse.Button, action), 1)


class LogInput:
    """Records input instead of sending it. Used by --simulate and the tests."""

    def __init__(self):
        self.log = []

    def press(self, name):
        self.log.append(("press", name))

    def release(self, name):
        self.log.append(("release", name))

    def type(self, text):
        self.log.append(("type", text))

    def mouse(self, action):
        self.log.append(("mouse", action))
