"""Runs macros when pads are pressed and decides what colour each pad is."""
import os
import subprocess
import sys
import threading
import time
import webbrowser

from .keys import parse_hotkey

RUNNING_COLOR = (255, 255, 255)
KEY_TIME = 0.02         # seconds a hotkey stays down
LOOP_PAUSE = 0.05       # smallest gap between rounds of a repeating macro
FIRST_REPEAT = 0.35     # wait before "repeat while held" starts repeating


def open_target(target):
    if "://" in target:
        webbrowser.open(target)
    elif sys.platform == "win32":
        os.startfile(os.path.expandvars(target.strip('"')))
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, os.path.expanduser(target)])


class Run:
    def __init__(self, pad):
        self.pad = pad
        self.stop = threading.Event()       # end as soon as possible
        self.released = threading.Event()   # the pad was let go


class Engine:
    def __init__(self, store, keys, sounds, desktop, opener=open_target):
        self.store, self.keys = store, keys
        self.sounds, self.desktop, self.opener = sounds, desktop, opener
        self.page = 0
        self.error = ""
        self.lock = threading.RLock()
        self.runs = {}      # (page, x, y) -> Run
        self.held = {}      # (x, y) -> Run started by that press, or None
        self._down = {}     # key name -> number of macros holding it

    # --- pads -------------------------------------------------------------
    def press(self, x, y):
        with self.lock:
            self.held[x, y] = None
            slot = (self.page, x, y)
            pad = self.store.pads(self.page).get(f"{x},{y}")
            if not pad or not pad["steps"]:
                return
            if slot in self.runs:
                self.runs[slot].stop.set()      # a second press stops it
                return
            run = self.runs[slot] = self.held[x, y] = Run(pad)
        threading.Thread(target=self._run, args=(slot, run), daemon=True).start()

    def release(self, x, y):
        with self.lock:
            run = self.held.pop((x, y), None)
        if run:
            run.released.set()

    def release_pads(self):
        """Let go of every pad, for example when the device disappears."""
        for x, y in list(self.held):
            self.release(x, y)

    def set_page(self, index):
        with self.lock:
            if not 0 <= index < len(self.store.data["pages"]):
                raise ValueError("That page does not exist")
            self.page = index

    def clamp_page(self):
        with self.lock:
            self.page = min(self.page, len(self.store.data["pages"]) - 1)

    def stop_all(self):
        with self.lock:
            runs = list(self.runs.values())
        for run in runs:
            run.stop.set()
        self.sounds.stop()

    def shutdown(self):
        self.stop_all()
        deadline = time.monotonic() + 1
        while self.runs and time.monotonic() < deadline:
            time.sleep(0.01)
        with self.lock:
            stuck, self._down = list(self._down), {}
        for name in stuck:
            self.keys.release(name)
        self.sounds.close()

    def colors(self):
        """Colour of every lit pad on the current page."""
        with self.lock:
            colors = {}
            for key, pad in self.store.pads(self.page).items():
                x, y = map(int, key.split(","))
                running = (self.page, x, y) in self.runs
                value = pad["color"]
                colors[x, y] = RUNNING_COLOR if running else tuple(
                    int(value[i:i + 2], 16) for i in (1, 3, 5))
            return colors

    # --- running ----------------------------------------------------------
    def _run(self, slot, run):
        mode, steps = run.pad["mode"], run.pad["steps"]
        try:
            if mode == "hold":
                self._hold(run, steps)
                return
            first = True
            while True:
                for step in steps:
                    if run.stop.is_set():
                        return
                    self._step(run, step)
                if mode == "once" or (mode == "repeat" and run.released.is_set()):
                    return
                if mode == "repeat" and first:
                    if run.released.wait(FIRST_REPEAT):
                        return
                elif run.stop.wait(LOOP_PAUSE):
                    return
                first = False
        except Exception as error:
            self.error = f"{run.pad['label'] or 'Pad'}: {error}"
            print("Macro failed:", self.error)
        finally:
            with self.lock:
                self.runs.pop(slot, None)

    def _hold(self, run, steps):
        names = [k for s in steps if s["value"] for k in parse_hotkey(s["value"])]
        pressed = []
        try:
            for name in names:
                self._key_down(name)
                pressed.append(name)
            while not run.stop.is_set() and not run.released.wait(0.02):
                pass
        finally:
            for name in reversed(pressed):
                self._key_up(name)

    def _step(self, run, step):
        kind, value = step["type"], step.get("value")
        if value == "":
            return
        if kind == "hotkey":
            pressed = []
            try:
                for name in parse_hotkey(value):
                    self._key_down(name)
                    pressed.append(name)
                time.sleep(KEY_TIME)
            finally:
                for name in reversed(pressed):
                    self._key_up(name)
        elif kind == "text":
            self.keys.type(value)
        elif kind == "open":
            self.opener(value)
        elif kind == "window":
            # If this fails the macro ends, so later keys can't land in the wrong window.
            self.desktop.activate(value, step["title"])
        elif kind == "sound":
            self.sounds.play(value, step["volume"])
        elif kind == "stop_sounds":
            self.sounds.stop()
        elif kind == "mouse":
            self.keys.mouse(value)
        elif kind == "delay":
            run.stop.wait(value)
        elif kind == "page":
            self.set_page(value)

    # Two macros may hold the same key, so it goes up only with the last one.
    def _key_down(self, name):
        with self.lock:
            self._down[name] = self._down.get(name, 0) + 1
            self.keys.press(name)

    def _key_up(self, name):
        with self.lock:
            count = self._down.get(name, 0) - 1
            if count > 0:
                self._down[name] = count
            elif count == 0:
                del self._down[name]
                self.keys.release(name)
