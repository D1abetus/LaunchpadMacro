"""The saved layout: pages of pads, each pad holding a list of steps."""
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from .keys import parse_hotkey

MODES = ("once", "hold", "repeat", "toggle")
EFFECTS = ("steady", "pulse", "blink", "rainbow", "off")
MOUSE = ("left", "right", "middle", "double", "scroll_up", "scroll_down")
STEP_TYPES = ("hotkey", "text", "open", "sound", "stop_sounds", "mouse", "delay", "page",
              "window", "color", "stealth")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MAX_PAGES = 16
MAX_PROFILES = 16
MAX_UNDO = 100
MERGE_TIME = 1.5    # seconds; quick edits of one pad are undone together


def data_dir():
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "LaunchpadMacro"


def _text(value, what, limit=10_000):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{what} must be text of at most {limit} characters")
    return value


def _effect(value):
    if value not in EFFECTS:
        raise ValueError(f"Unknown light mode: {value!r}")
    return value


def clean_step(step):
    kind = step.get("type") if isinstance(step, dict) else None
    if kind not in STEP_TYPES:
        raise ValueError(f"Unknown step: {kind!r}")
    value = step.get("value", "")
    if kind in ("stop_sounds", "stealth"):
        return {"type": kind}
    if kind == "delay":
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError("Delay must be a number of seconds") from None
        if not 0 <= value <= 3600:
            raise ValueError("Delay must be between 0 and 3600 seconds")
    elif kind == "page":
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise ValueError("Choose a page") from None
        if not 0 <= value < MAX_PAGES:
            raise ValueError("That page does not exist")
    elif kind == "mouse":
        if value not in MOUSE:
            raise ValueError(f"Unknown mouse action: {value!r}")
    else:
        value = _text(value, "Step")
        if kind == "hotkey" and value:
            parse_hotkey(value)
    if kind == "color":
        if value != "normal" and not COLOR.fullmatch(value):
            raise ValueError("Choose a colour")
        return {"type": kind, "value": value, "effect": _effect(step.get("effect", "steady"))}
    if kind == "window":
        return {"type": kind, "value": value, "title": _text(step.get("title", ""), "Title", 200)}
    if kind == "sound":
        volume = step.get("volume", 100)
        if type(volume) is not int or not 0 <= volume <= 100:
            raise ValueError("Volume must be between 0 and 100")
        return {"type": kind, "value": value, "volume": volume}
    return {"type": kind, "value": value}


def clean_pad(pad):
    if not isinstance(pad, dict):
        raise ValueError("A pad must be an object")
    color = pad.get("color", "#3b82f6")
    if not isinstance(color, str) or not COLOR.fullmatch(color):
        raise ValueError("Colour must look like #3b82f6")
    mode = pad.get("mode", "once")
    if mode not in MODES:
        raise ValueError(f"Unknown mode: {mode!r}")
    steps = pad.get("steps", [])
    if not isinstance(steps, list) or len(steps) > 500:
        raise ValueError("A pad can have at most 500 steps")
    steps = [clean_step(s) for s in steps]
    if mode == "hold" and any(s["type"] != "hotkey" for s in steps):
        raise ValueError("Hold mode can only contain hotkey steps")
    return {"label": _text(pad.get("label", ""), "Label", 40),
            "color": color, "effect": _effect(pad.get("effect", "steady")),
            "mode": mode, "steps": steps}


def pad_key(x, y):
    if type(x) is not int or type(y) is not int or not (0 <= x <= 8 and 0 <= y <= 8) \
            or (x, y) == (8, 0):
        raise ValueError("No such pad")
    return f"{x},{y}"


def clean_pages(pages):
    if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError(f"A profile needs 1 to {MAX_PAGES} pages")
    out = []
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("pads", {}), dict):
            raise ValueError("A page is damaged")
        pads = {}
        for key, pad in page.get("pads", {}).items():
            if not re.fullmatch(r"\d,\d", key):
                raise ValueError(f"No such pad: {key}")
            pads[pad_key(*map(int, key.split(",")))] = clean_pad(pad)
        out.append({"name": _text(page.get("name", "Page"), "Page name", 40), "pads": pads})
    return out


def clean_layout(data):
    if not isinstance(data, dict):
        raise ValueError("A layout must be an object")
    # Files from before 0.9.0 have only pages, which become the first profile.
    profiles = data.get("profiles", [{"name": "Default", "pages": data.get("pages")}])
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES:
        raise ValueError(f"A layout needs 1 to {MAX_PROFILES} profiles")
    out = []
    for profile in profiles:
        if not isinstance(profile, dict):
            raise ValueError("A profile is damaged")
        out.append({"name": _text(profile.get("name", "Profile"), "Profile name", 40),
                    "pages": clean_pages(profile.get("pages"))})
    index = data.get("profile", 0)
    if type(index) is not int or not 0 <= index < len(out):
        index = 0
    return {"version": 2, "profile": index, "profiles": out}


def open_pages(data):
    """The pages of the open profile."""
    return data["profiles"][data["profile"]]["pages"]


def starter_layout():
    def pad(label, color, *steps, mode="once"):
        return {"label": label, "color": color, "mode": mode,
                "steps": [{"type": t, "value": v} for t, v in steps]}

    return clean_layout({"pages": [{"name": "Main", "pads": {
        "0,1": pad("Previous", "#8b5cf6", ("hotkey", "previous_track")),
        "1,1": pad("Play / pause", "#22c55e", ("hotkey", "play_pause")),
        "2,1": pad("Next", "#8b5cf6", ("hotkey", "next_track")),
        "4,1": pad("Volume -", "#f59e0b", ("hotkey", "volume_down"), mode="repeat"),
        "5,1": pad("Volume +", "#f59e0b", ("hotkey", "volume_up"), mode="repeat"),
        "6,1": pad("Mute", "#ef4444", ("hotkey", "mute")),
        "0,2": pad("Copy", "#0ea5e9", ("hotkey", "ctrl+c")),
        "1,2": pad("Paste", "#0ea5e9", ("hotkey", "ctrl+v")),
        "2,2": pad("Undo", "#0ea5e9", ("hotkey", "ctrl+z")),
        "0,3": pad("YouTube", "#ef4444", ("open", "https://www.youtube.com")),
    }}]})


class Store:
    """Thread-safe layout that is written to disk after every change."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.warning = ""
        self.history = []       # (layout before a change, where the change was made)
        self.last_edit = 0
        self.data = self._load()

    def _load(self):
        try:
            return clean_layout(json.loads(self.path.read_text("utf-8")))
        except FileNotFoundError:
            return starter_layout()
        except (ValueError, OSError) as error:
            backup = self.path.with_suffix(".broken.json")
            try:
                os.replace(self.path, backup)
                kept = f" The old file was kept as {backup}."
            except OSError:
                kept = ""
            self.warning = f"The saved layout could not be read ({error}).{kept}"
            return starter_layout()

    def _commit(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
        os.replace(temp, self.path)
        self.data = data

    def edit(self, change, where=None, merge=False):
        """Apply change(copy), validate the result, save it, then use it.

        where is the (page, x, y) that undo should show. With merge, an edit that
        soon follows another one in the same place is undone together with it.
        """
        with self.lock:
            before = self.data
            draft = json.loads(json.dumps(before))
            draft = clean_layout(change(draft) or draft)
            if draft == before:
                return
            self._commit(draft)
            now = time.monotonic()
            if not (merge and self.history and self.history[-1][1] == where
                    and now - self.last_edit < MERGE_TIME):
                self.history = [*self.history, (before, where)][-MAX_UNDO:]
            self.last_edit = now if merge else 0

    def undo(self):
        """Take back the last change. Returns where it was made, or None."""
        with self.lock:
            before, where = self.history[-1]
            self._commit(before)
            self.history.pop()
            self.last_edit = 0
            return where

    @property
    def pages(self):
        """The pages of the open profile."""
        return open_pages(self.data)

    def open_profile(self, index):
        """Switching isn't a change that undo takes back."""
        with self.lock:
            if not 0 <= index < len(self.data["profiles"]):
                raise ValueError("That profile does not exist")
            self._commit({**self.data, "profile": index})
            self.last_edit = 0

    def add_profile(self, name, duplicate=False):
        """Add a profile and open it. It is empty or a copy of the open one."""
        def change(data):
            pages = open_pages(data) if duplicate else [{"name": "Main", "pads": {}}]
            data["profiles"].append({"name": name, "pages": pages})
            data["profile"] = len(data["profiles"]) - 1
        self.edit(change)

    def rename_profile(self, name):
        self.edit(lambda d: d["profiles"][d["profile"]].update(name=name))

    def delete_profile(self):
        """Delete the open profile and open the one before it."""
        def change(data):
            del data["profiles"][data["profile"]]
            data["profile"] = max(0, data["profile"] - 1)
        self.edit(change)

    def set_pad(self, page, x, y, pad, merge=False):
        """Save one pad. None clears it."""
        key = pad_key(x, y)

        def change(data):
            pads = open_pages(data)[page]["pads"]
            if pad is None:
                pads.pop(key, None)
            else:
                pads[key] = pad
        self.edit(change, (page, x, y), merge)

    def swap(self, page, a, b):
        where = (page, *b)
        a, b = pad_key(*a), pad_key(*b)

        def change(data):
            pads = open_pages(data)[page]["pads"]
            first, second = pads.pop(a, None), pads.pop(b, None)
            if first:
                pads[b] = first
            if second:
                pads[a] = second
        self.edit(change, where)

    def add_page(self, name):
        self.edit(lambda d: open_pages(d).append({"name": name, "pads": {}}))

    def rename_page(self, page, name):
        self.edit(lambda d: open_pages(d)[page].update(name=name))

    def delete_page(self, gone):
        def change(data):
            pages = open_pages(data)
            del pages[gone]
            # Keep "go to page" steps pointing at the same pages as before.
            for page in pages:
                for pad in page["pads"].values():
                    pad["steps"] = [s for s in pad["steps"]
                                    if s["type"] != "page" or s["value"] != gone]
                    for step in pad["steps"]:
                        if step["type"] == "page" and step["value"] > gone:
                            step["value"] -= 1
        self.edit(change)

    def pads(self, page):
        with self.lock:
            pages = self.pages
            return pages[page]["pads"] if page < len(pages) else {}
