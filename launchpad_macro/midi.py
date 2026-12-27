"""Keeps the connection to the Launchpad on a thread of its own."""
import threading
import time
from collections import deque

from . import devices

RETRY = 2.0
MAX_LEDS = 8        # colours sent between two reads, so moving lights never delay a press
PADS = [(x, y) for y in range(9) for x in range(9) if (x, y) != (8, 0)]


class PygameMidi:
    """The few MIDI calls we need, through pygame's PortMidi."""

    def __init__(self):
        import pygame.midi
        self.m = pygame.midi
        self.input = self.output = None

    def scan(self):
        """Look for devices again. Returns (input names, output names)."""
        self.m.quit()
        self.m.init()
        self.ids = ([], [])
        names = ([], [])
        for i in range(self.m.get_count()):
            _, name, is_input, _, _ = self.m.get_device_info(i)
            side = 0 if is_input else 1
            self.ids[side].append(i)
            names[side].append(name.decode("utf-8", "replace"))
        return names

    def open(self, input_index, output_index):
        self.input = self.m.Input(self.ids[0][input_index])
        self.output = self.m.Output(self.ids[1][output_index])

    def read(self):
        return [e[0][:3] for e in self.input.read(64)] if self.input.poll() else []

    def send(self, message):
        if message[0] == 0xF0:
            self.output.write_sys_ex(0, message)
        else:
            self.output.write_short(*message)

    def close(self):
        for port in (self.input, self.output):
            try:
                if port:
                    port.close()
            except Exception:
                pass
        self.input = self.output = None


class Controller(threading.Thread):
    def __init__(self, engine, backend_factory=PygameMidi):
        super().__init__(daemon=True)
        self.engine, self.backend_factory = engine, backend_factory
        self.model = None
        self.ports = []
        self.error = ""
        self._quit = threading.Event()
        self._reconnect = threading.Event()

    def reconnect(self):
        self._reconnect.set()

    def close(self):
        self._quit.set()
        if self.is_alive():
            self.join(2)

    def run(self):
        try:
            midi = self.backend_factory()
        except Exception as error:
            self.error = f"MIDI is not available: {error}"
            return
        while not self._quit.is_set():
            self._reconnect.clear()
            try:
                model = self._connect(midi)
                if model:
                    self._serve(midi, model)
            except Exception as error:
                self.error = f"Launchpad connection failed: {error}"
            finally:
                self.model = None
                self.engine.release_pads()
                midi.close()
            if not self._quit.is_set() and not self._reconnect.is_set():
                self._reconnect.wait(RETRY)

    def _connect(self, midi):
        inputs, outputs = midi.scan()
        self.ports = inputs
        model = next((m for m in devices.MODELS
                      if any(devices.identify(n) == m for n in inputs)), None)
        if not model:
            self.error = ""
            return None
        output = devices.choose_port(model, outputs)
        if output is None:
            raise OSError("the MIDI output was not found")
        midi.open(devices.choose_port(model, inputs), output)
        return model

    def _serve(self, midi, model):
        for message in model.enter():
            midi.send(message)
        time.sleep(0.05)
        self.model, self.error = model, ""
        shown, order = {}, deque(PADS)
        while not self._quit.is_set() and not self._reconnect.is_set():
            for status, number, value in midi.read():
                event = model.decode(status, number, value)
                if event:
                    x, y, pressed = event
                    (self.engine.press if pressed else self.engine.release)(x, y)
            colors = self.engine.colors()
            sent = 0
            for _ in PADS:
                pad = order[0]
                order.rotate(-1)        # so every pad gets its turn
                color = colors.get(pad, (0, 0, 0))
                if shown.get(pad) != color:
                    midi.send(model.led(*pad, color))
                    shown[pad] = color
                    sent += 1
                    if sent == MAX_LEDS:
                        break
            time.sleep(0.003)
        for pad in PADS:
            midi.send(model.led(*pad, (0, 0, 0)))
        for message in model.leave():
            midi.send(message)
