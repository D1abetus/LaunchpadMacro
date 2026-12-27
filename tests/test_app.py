import json
import tempfile
import time
import unittest
from pathlib import Path

from launchpad_macro import devices
from launchpad_macro.engine import Engine
from launchpad_macro.keys import LogInput, parse_hotkey
from launchpad_macro.layout import Store, clean_layout, open_pages
from launchpad_macro.lights import light
from launchpad_macro.midi import PADS, Controller
from launchpad_macro.windows import OpenWindow, find

BY_KEY = {m.key: m for m in devices.MODELS}


def until(check, timeout=2):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.005)
    return False


class FakeSounds:
    def __init__(self):
        self.log = []

    def play(self, path, volume=100):
        self.log.append((path, volume))

    def stop(self):
        self.log.append("stop")

    def set_devices(self, *names):
        self.log.append(("devices", *names))

    def close(self):
        pass

    def devices(self):
        return ["Headset", "Speakers"]


class FakeDesktop:
    def __init__(self):
        self.open = [OpenWindow(1, "Discord.exe", "#general - Discord"),
                     OpenWindow(2, "chrome.exe", "News - Google Chrome"),
                     OpenWindow(3, "chrome.exe", "YouTube - Google Chrome"),
                     OpenWindow(4, "ApplicationFrameHost.exe", "Calculator")]
        self.active = []

    def windows(self):
        return self.open

    def activate(self, program, title=""):
        self.active.append(find(self.open, program, title).handle)


class FakeLaunchpad:
    """Acts like the MIDI side of a Launchpad with Windows port names."""

    def __init__(self, inputs, outputs):
        self.names = inputs, outputs
        self.sent, self.queue, self.opened = [], [], None
        self.broken = False

    def scan(self):
        return ([], []) if self.broken else self.names

    def open(self, i, o):
        self.opened = i, o

    def read(self):
        if self.broken:
            raise OSError("unplugged")
        events, self.queue = self.queue, []
        return events

    def send(self, message):
        self.sent.append(bytes(message))

    def close(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "layout.json"
        self.store, self.keys, self.opened = Store(self.path), LogInput(), []
        self.sounds = FakeSounds()
        self.desktop = FakeDesktop()
        self.engine = Engine(self.store, self.keys, self.sounds, self.desktop, self.opened.append)

    def pad(self, mode, *steps, x=0, y=1, page=0):
        pad = {"label": "t", "color": "#ff8000", "mode": mode,
               "steps": [{"type": t, "value": v} for t, v in steps]}
        self.store.edit(lambda d: open_pages(d)[page]["pads"].update({f"{x},{y}": pad}))

    def color(self, x=0, y=1):
        return "#%02x%02x%02x" % self.engine.colors()[x, y]

    def idle(self):
        self.assertTrue(until(lambda: not self.engine.runs))


class Devices(unittest.TestCase):
    def test_ports(self):
        cases = {
            "x": (["LPX MIDI", "MIDIIN2 (LPX MIDI)"], 1),
            "minimk3": (["Other", "LPMiniMK3 MIDI", "MIDIIN2 (LPMiniMK3 MIDI)"], 2),
            "promk3": (["LPProMK3 MIDI", "MIDIIN2 (LPProMK3 MIDI)", "MIDIIN3 (LPProMK3 MIDI)"], 0),
            "mk2": (["Launchpad MK2"], 0),
            "pro": (["Launchpad Pro", "MIDIIN2 (Launchpad Pro)"], 0),
            "mk1": (["Launchpad Mini"], 0),
        }
        for key, (names, index) in cases.items():
            with self.subTest(key):
                self.assertEqual(devices.identify(names[-1]).key, key)
                self.assertEqual(devices.choose_port(BY_KEY[key], names), index)
        mac = ["Launchpad X LPX DAW Out", "Launchpad X LPX MIDI Out"]
        self.assertEqual(devices.choose_port(BY_KEY["x"], mac), 1)
        linux = ["Launchpad X MIDI 1", "Launchpad X MIDI 2"]
        self.assertEqual(devices.choose_port(BY_KEY["x"], linux), 1)
        self.assertIsNone(devices.identify("Launchkey Mini MK3"))

    def test_led_messages(self):
        self.assertEqual(BY_KEY["minimk3"].led(0, 1, (255, 0, 0)).hex(" "),
                         "f0 00 20 29 02 0d 03 03 51 7f 00 00 f7")
        self.assertEqual(BY_KEY["x"].enter()[0].hex(" "), "f0 00 20 29 02 0c 0e 01 f7")
        self.assertEqual(BY_KEY["mk2"].led(3, 0, (0, 255, 0)).hex(" "),
                         "f0 00 20 29 02 18 0b 6b 00 3f 00 f7")
        self.assertEqual(BY_KEY["mk1"].led(8, 8, (255, 0, 0)), bytes((0x90, 120, 0x0F)))

    def test_led_and_press_use_the_same_pad(self):
        for model in devices.MODELS:
            seen = set()
            for x, y in PADS:
                message = model.led(x, y, (255, 255, 255))
                if message[0] == 0xF0:
                    number = message[8 if model.mk3 else 7]
                    status = 0xB0 if y == 0 or (x == 8 and model.key != "mk2") else 0x90
                else:
                    status, number = message[:2]
                seen.add((status, number))
                self.assertEqual(model.decode(status, number, 127), (x, y, True), model.key)
                self.assertEqual(model.decode(status, number, 0), (x, y, False))
            self.assertEqual(len(seen), 80)

    def test_ignores_pressure_and_logo(self):
        self.assertIsNone(BY_KEY["x"].decode(0xA0, 11, 50))
        self.assertIsNone(BY_KEY["x"].decode(0xD0, 50, 0))
        self.assertIsNone(BY_KEY["x"].decode(0xB0, 99, 127))


class Macros(Base):
    def test_parse(self):
        self.assertEqual(parse_hotkey("Ctrl + Shift+S"), ["ctrl", "shift", "s"])
        self.assertEqual(parse_hotkey("ctrl++"), ["ctrl", "+"])
        self.assertEqual(parse_hotkey("+"), ["+"])
        for bad in ("", "ctrl+", "ctrl+banana"):
            with self.assertRaises(ValueError):
                parse_hotkey(bad)

    def test_once_runs_steps_in_order(self):
        self.pad("once", ("hotkey", "ctrl+a"), ("text", "hello ä"), ("open", "https://x.test"),
                 ("sound", "a.wav"), ("mouse", "left"))
        self.engine.press(0, 1)
        self.idle()
        self.assertEqual(self.keys.log, [("press", "ctrl"), ("press", "a"), ("release", "a"),
                                         ("release", "ctrl"), ("type", "hello ä"), ("mouse", "left")])
        self.assertEqual((self.opened, self.sounds.log), (["https://x.test"], [("a.wav", 100)]))

    def test_second_press_stops(self):
        self.pad("once", ("delay", 30), ("text", "never"))
        self.engine.press(0, 1)
        self.engine.release(0, 1)
        self.engine.press(0, 1)
        self.idle()
        self.assertEqual(self.keys.log, [])

    def test_hold(self):
        self.pad("hold", ("hotkey", "shift+w"))
        self.engine.press(0, 1)
        self.assertTrue(until(lambda: len(self.keys.log) == 2))
        time.sleep(0.05)
        self.assertEqual(len(self.keys.log), 2)
        self.engine.release(0, 1)
        self.idle()
        self.assertEqual(self.keys.log[2:], [("release", "w"), ("release", "shift")])

    def test_shared_key_goes_up_with_the_last_pad(self):
        self.pad("hold", ("hotkey", "shift"))
        self.pad("hold", ("hotkey", "shift"), x=1)
        self.engine.press(0, 1)
        self.engine.press(1, 1)
        self.assertTrue(until(lambda: len(self.keys.log) == 2))
        self.engine.release(0, 1)
        self.assertTrue(until(lambda: len(self.engine.runs) == 1))
        self.assertNotIn(("release", "shift"), self.keys.log)
        self.engine.release(1, 1)
        self.idle()
        self.assertEqual(self.keys.log.count(("release", "shift")), 1)

    def test_repeat_and_toggle(self):
        self.pad("repeat", ("text", "r"))
        self.engine.press(0, 1)
        self.assertTrue(until(lambda: len(self.keys.log) >= 3))
        self.engine.release(0, 1)
        self.idle()
        self.pad("toggle", ("text", "t"), x=1)
        self.engine.press(1, 1)
        self.engine.release(1, 1)
        self.assertTrue(until(lambda: self.keys.log.count(("type", "t")) >= 3))
        self.engine.press(1, 1)
        self.idle()

    def test_page_change_while_held(self):
        self.store.edit(lambda d: open_pages(d).append({"name": "2", "pads": {}}))
        self.pad("hold", ("hotkey", "w"))
        self.engine.press(0, 1)
        self.engine.set_page(1)
        self.engine.release(0, 1)
        self.idle()
        self.assertEqual(self.keys.log[-1], ("release", "w"))

    def test_error_is_reported_and_keys_released(self):
        def fail(path, volume):
            raise FileNotFoundError("no such sound")
        self.sounds.play = fail
        self.pad("once", ("sound", "x.wav"))
        self.engine.press(0, 1)
        self.idle()
        self.assertIn("no such sound", self.engine.error)

    def test_activate_window(self):
        self.pad("once", ("window", "CHROME.exe"), ("text", "hi"))
        self.engine.press(0, 1)
        self.idle()
        self.assertEqual((self.desktop.active, self.keys.log), ([2], [("type", "hi")]))
        step = {"type": "window", "value": "chrome.exe", "title": "youtube"}
        self.store.set_pad(0, 1, 1, {"steps": [step]})
        self.engine.press(1, 1)
        self.idle()
        self.assertEqual(self.desktop.active, [2, 3])

    def tap(self, x=0, y=1):
        self.engine.press(x, y)
        self.engine.release(x, y)
        self.idle()

    def test_change_colour_and_back(self):
        self.pad("once", ("text", "m"), ("color", "#FF0000"))
        self.tap()
        self.assertEqual(self.color(), "#ff0000")
        self.tap()
        self.assertEqual(self.color(), "#ff8000")
        self.tap()
        self.store.edit(lambda d: open_pages(d)[0]["pads"]["0,1"].update(color="#00ff00"))
        self.assertEqual(self.color(), "#00ff00")       # editing the pad resets it
        self.assertEqual(self.store.pads(0)["0,1"]["steps"][1]["value"], "#FF0000")

    def test_light_modes(self):
        self.assertEqual(light("#ff8000", "steady", 0, 1, 5), (255, 128, 0))
        self.assertEqual(light("#ff8000", "blink", 0, 1, 0.2), (255, 128, 0))
        self.assertEqual(light("#ff8000", "blink", 0, 1, 0.7), (0, 0, 0))
        levels = [light("#ff0000", "pulse", 0, 1, i / 20)[0] for i in range(32)]
        self.assertEqual((max(levels), min(levels)), (255, round(255 * 0.1)))
        rainbow = [light("#ff0000", "rainbow", 0, 1, i / 20) for i in range(80)]
        self.assertEqual(len(set(rainbow)), 80)
        for part in zip(*rainbow):
            self.assertEqual((min(part), max(part)), (0, 255))

    def test_change_light_mode_and_back(self):
        self.pad("once", ("text", "m"))
        self.store.edit(lambda d: open_pages(d)[0]["pads"]["0,1"]["steps"].append(
            {"type": "color", "value": "#ff8000", "effect": "pulse"}))
        slot, pad = (0, 0, 1), self.store.pads(0)["0,1"]
        self.tap()
        self.assertEqual(self.engine.look(slot, pad), ("#ff8000", "pulse"))
        self.assertTrue(until(lambda: self.color() != "#ff8000"))
        self.tap()
        self.assertEqual(self.engine.look(slot, pad), ("#ff8000", "steady"))

    def test_stop_all_resets_the_lights(self):
        self.pad("once", ("color", "#ff0000"))
        self.tap()
        self.pad("toggle", ("color", "#0000ff"), ("delay", 5), x=1)
        self.engine.press(1, 1)
        self.assertTrue(until(lambda: self.color(1, 1) == "#0000ff"))
        self.engine.stop_all()
        self.idle()
        self.assertEqual((self.color(), self.color(1, 1)), ("#ff8000", "#ff8000"))

    def test_stealth_step(self):
        self.pad("once", ("text", "a"))
        self.store.edit(lambda d: open_pages(d)[0]["pads"]["0,1"]["steps"].append(
            {"type": "stealth"}))
        self.tap()
        self.assertEqual(self.engine.colors(), {})
        self.tap()                                      # the pad works in the dark
        self.assertEqual(self.color(), "#ff8000")
        self.assertEqual(self.keys.log, [("type", "a")] * 2)

    def test_light_off_stays_dark_while_running(self):
        self.pad("toggle", ("delay", 5))
        self.store.edit(lambda d: open_pages(d)[0]["pads"]["0,1"].update(effect="off"))
        self.engine.press(0, 1)
        self.assertTrue(self.engine.runs)
        self.assertEqual(self.color(), "#000000")
        self.engine.stop_all()
        self.idle()

    def test_colours_show_while_the_macro_runs(self):
        self.pad("once", ("delay", 0.1), ("color", "#ff0000"), ("delay", 0.1),
                 ("color", "#0000ff"), ("delay", 0.1), ("color", "normal"))
        self.engine.press(0, 1)
        self.assertEqual(self.color(), "#ffffff")
        for color in ("#ff0000", "#0000ff", "#ff8000"):
            self.assertTrue(until(lambda: self.color() == color), color)
        self.idle()

    def test_missing_window_stops_the_macro(self):
        self.pad("once", ("window", "obs64.exe"), ("text", "secret"))
        self.engine.press(0, 1)
        self.idle()
        self.assertEqual(self.keys.log, [])
        self.assertIn("No open obs64 window", self.engine.error)

    def test_shutdown_releases_keys(self):
        self.pad("hold", ("hotkey", "w"))
        self.engine.press(0, 1)
        self.assertTrue(until(lambda: self.keys.log))
        self.engine.shutdown()
        self.assertEqual(self.keys.log[-1], ("release", "w"))


class Storage(Base):
    def test_round_trip(self):
        self.pad("once", ("text", "ä"))
        self.assertEqual(Store(self.path).data, self.store.data)

    def test_sounds_saved_before_volumes_play_at_full(self):
        data = clean_layout({"pages": [{"pads": {"0,1": {"steps": [
            {"type": "sound", "value": "a.wav"}]}}}]})
        self.assertEqual(open_pages(data)[0]["pads"]["0,1"]["steps"][0]["volume"], 100)

    def test_damaged_file_is_kept(self):
        self.path.write_text("{oops", "utf-8")
        store = Store(self.path)
        self.assertIn("could not be read", store.warning)
        self.assertEqual(self.path.with_suffix(".broken.json").read_text("utf-8"), "{oops")

    def test_rejects_bad_layouts(self):
        for pads in ({"9,9": {}}, {"8,0": {}}, {"0,1": {"color": "red"}},
                     {"0,1": {"steps": [{"type": "rm"}]}},
                     {"0,1": {"steps": [{"type": "color", "value": "red"}]}},
                     {"0,1": {"effect": "disco"}},
                     {"0,1": {"steps": [{"type": "color", "value": "#ff0000", "effect": 1}]}},
                     {"0,1": {"steps": [{"type": "sound", "value": "a.wav", "volume": 101}]}},
                     {"0,1": {"mode": "hold", "steps": [{"type": "text", "value": "x"}]}}):
            with self.assertRaises(ValueError):
                clean_layout({"pages": [{"pads": pads}]})


class Connection(Base):
    def test_press_leds_unplug_and_replug(self):
        fake = FakeLaunchpad(["LPX MIDI", "MIDIIN2 (LPX MIDI)"], ["LPX MIDI", "MIDIOUT2 (LPX MIDI)"])
        controller = Controller(self.engine, lambda: fake)
        self.pad("hold", ("hotkey", "w"))
        controller.start()
        self.addCleanup(controller.close)
        self.assertTrue(until(lambda: len(fake.sent) >= 81))
        self.assertEqual(fake.opened, (1, 1))
        model = BY_KEY["x"]
        self.assertEqual(fake.sent[0], model.enter()[0])
        self.assertIn(model.led(0, 1, (255, 128, 0)), fake.sent)
        fake.queue.append([0x90, 81, 100])
        self.assertTrue(until(lambda: ("press", "w") in self.keys.log))
        self.assertTrue(until(lambda: fake.sent[-1] == model.led(0, 1, (255, 255, 255))))
        fake.broken = True
        self.assertTrue(until(lambda: ("release", "w") in self.keys.log))
        self.assertTrue(until(lambda: controller.model is None))
        fake.broken = False
        controller.reconnect()
        self.assertTrue(until(lambda: controller.model, 4))
        controller.close()
        self.assertEqual(fake.sent[-1], model.leave()[0])


class Pages(Base):
    def test_swap_and_clear(self):
        self.pad("once", ("text", "a"), x=7, y=8)
        self.store.swap(0, (7, 8), (6, 8))
        self.assertNotIn("7,8", self.store.pads(0))
        self.assertIn("6,8", self.store.pads(0))
        self.store.set_pad(0, 6, 8, None)
        self.assertNotIn("6,8", self.store.pads(0))

    def test_failed_edit_changes_nothing(self):
        before = self.store.data
        with self.assertRaises(ValueError):
            self.store.delete_page(0)       # the last page has to stay
        self.assertEqual(self.store.data, before)

    def test_old_layout_becomes_the_first_profile(self):
        pages = self.store.pages
        self.path.write_text(json.dumps({"version": 1, "pages": pages}), "utf-8")
        store = Store(self.path)
        self.assertEqual((store.warning, store.pages), ("", pages))
        self.assertEqual([p["name"] for p in store.data["profiles"]], ["Default"])

    def test_profiles_are_separate(self):
        first = self.store.pages
        self.store.add_page("B")
        self.engine.set_page(1)
        self.engine.change_profile(self.store.add_profile, "Games")
        self.assertEqual((self.engine.page, self.store.pads(0)), (0, {}))
        self.pad("toggle", ("color", "#0000ff"), ("delay", 5))
        self.engine.press(0, 1)
        self.assertTrue(until(lambda: self.color() == "#0000ff"))
        self.engine.change_profile(self.store.open_profile, 0)
        self.idle()                                     # its macro was stopped
        self.assertEqual(self.store.pages[0], first[0])
        self.assertEqual(Store(self.path).data, self.store.data)
        self.engine.change_profile(self.store.open_profile, 1)
        self.assertEqual(self.color(), "#ff8000")
        with self.assertRaises(ValueError):
            self.store.open_profile(2)
        self.store.delete_profile()
        with self.assertRaises(ValueError):
            self.store.delete_profile()                 # the last profile has to stay

    def test_delete_page_keeps_links(self):
        self.store.add_page("B")
        self.store.add_page("C")
        self.pad("once", ("page", 1), ("page", 2))
        self.engine.set_page(2)
        self.store.delete_page(1)
        self.engine.clamp_page()
        self.assertEqual(self.store.pads(0)["0,1"]["steps"], [{"type": "page", "value": 1}])
        self.assertEqual(self.engine.page, 1)


if __name__ == "__main__":
    unittest.main()
