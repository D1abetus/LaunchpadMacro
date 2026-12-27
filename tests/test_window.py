import os
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSlider,
)

from launchpad_macro.layout import Store, open_pages
from launchpad_macro.widgets import Combo
from launchpad_macro.midi import Controller
from launchpad_macro.settings import Settings, SettingsDialog
from launchpad_macro.updates import Updater
from launchpad_macro.window import RecordButton, Window, WindowPicker

from .test_app import Base, FakeLaunchpad, until

MINI = ["LPMiniMK3 MIDI", "MIDIIN2 (LPMiniMK3 MIDI)"], ["LPMiniMK3 MIDI", "MIDIOUT2 (LPMiniMK3 MIDI)"]


class WindowTest(Base):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        super().setUp()
        self.midi = FakeLaunchpad(*MINI)
        self.controller = Controller(self.engine, lambda: self.midi)
        self.settings = Settings(self.path.with_name("settings.json"))
        self.updater = Updater(enabled=False)
        self.window = Window(self.store, self.engine, self.controller, self.settings,
                             self.updater)
        self.window.show()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.timer.stop)

    def click_pad(self, x, y):
        QTest.mouseClick(self.window.board.pads[x, y], Qt.MouseButton.LeftButton)

    def tabs(self):
        """Which page buttons are checked."""
        return [b.isChecked() for b in self.window.tabs.buttons]

    def test_build_a_macro_and_press_it_on_the_launchpad(self):
        w = self.window
        self.controller.start()
        self.addCleanup(self.controller.close)
        self.click_pad(4, 3)
        QTest.keyClicks(w.label, "Save all")
        w.add_step("hotkey")
        record = w.scroll.widget().findChild(RecordButton)
        record.click()
        QTest.keyClick(record, Qt.Key.Key_S,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertFalse(record.isChecked())
        w.add_step("delay")
        w.add_step("text")
        w.scroll.widget().findChild(QPlainTextEdit).setPlainText("hello ä")
        w.set_color("#22c55e")
        QTest.qWait(400)
        saved = self.store.pads(0)["4,3"]
        self.assertEqual((saved["label"], saved["color"]), ("Save all", "#22c55e"))
        self.assertEqual([s["value"] for s in saved["steps"]], ["ctrl+shift+s", 0.5, "hello ä"])
        self.assertTrue(until(lambda: self.controller.model))
        self.midi.queue.append([0x90, 65, 90])
        self.assertTrue(until(lambda: self.keys.log))
        QTest.qWait(80)
        self.assertTrue(w.board.pads[4, 3].live)
        self.assertIn("Mini MK3", w.device.text())
        if os.environ.get("SCREENSHOT"):
            w.grab().save(os.environ["SCREENSHOT"])
        self.assertTrue(until(lambda: ("type", "hello ä") in self.keys.log))

    def test_bad_hotkey_is_not_lost_or_saved(self):
        w = self.window
        self.click_pad(0, 8)
        w.add_step("hotkey")
        QTest.keyClicks(w.scroll.widget().findChild(QLineEdit), "banana")
        self.click_pad(1, 8)
        self.assertEqual(w.selected, (0, 8))
        self.assertIn("Unknown key: banana", w.status.text())
        self.assertNotIn("0,8", self.store.pads(0))
        w.clear()
        self.click_pad(1, 8)
        self.assertEqual(w.selected, (1, 8))

    def test_pages_swap_copy_and_steps(self):
        w = self.window
        w.swap((0, 1), (7, 7))
        self.assertEqual(self.store.pads(0)["7,7"]["label"], "Previous")
        w.copy()
        w.add_page()
        self.assertEqual((self.engine.page, self.tabs()), (1, [False, True]))
        self.click_pad(0, 1)
        w.paste()
        w.tabs.buttons[0].click()
        self.assertEqual(self.engine.page, 0)
        self.assertEqual(self.store.pads(1)["0,1"]["label"], "Previous")
        self.assertNotIn("0,1", self.store.pads(0))
        self.click_pad(0, 5)
        for kind in ("open", "sound", "stop_sounds", "mouse", "delay", "page", "text"):
            w.add_step(kind)
        self.assertTrue(w.save())
        w.set_mode("hold")
        self.assertIn("Hold works only", w.status.text())
        self.assertEqual(w.pad["mode"], "once")
        self.engine.set_page(1)     # as when a macro switches page
        QTest.qWait(120)
        self.assertEqual(self.tabs(), [False, True])

    def test_page_switch_from_a_pad_saves_the_edit_to_the_old_page(self):
        self.store.add_page("B")
        self.window.show_pages()
        self.click_pad(0, 6)
        QTest.keyClicks(self.window.label, "Old")
        self.engine.set_page(1)
        QTest.qWait(120)
        self.assertEqual(self.store.pads(0)["0,6"]["label"], "Old")
        self.assertNotIn("0,6", self.store.pads(1))

    def test_sound_outputs(self):
        dialog = SettingsDialog(self.window, self.settings, self.sounds)
        self.assertEqual((dialog.first.currentText(), dialog.second.currentText()),
                         ("Windows default", "None"))
        for box, name in ((dialog.first, "Speakers"), (dialog.second, "Headset")):
            box.setCurrentIndex(box.findText(name))
            box.activated.emit(box.currentIndex())
        self.assertEqual(self.sounds.log, [("devices", "Speakers", None),
                                           ("devices", "Speakers", "Headset")])
        saved = Settings(self.settings.path)
        self.assertEqual((saved.sound_device, saved.second_device), ("Speakers", "Headset"))
        if os.environ.get("SCREENSHOT"):
            dialog.show()
            dialog.grab().save(os.environ["SCREENSHOT"] + ".settings.png")

    def test_missing_sound_device_stays_chosen(self):
        self.settings.sound_device = "Old DAC"
        dialog = SettingsDialog(self.window, self.settings, self.sounds)
        self.assertEqual(dialog.first.currentText(), "Old DAC (not connected)")
        self.assertEqual(dialog.second.currentText(), "None")

    def test_volume_slider(self):
        w = self.window
        self.click_pad(2, 5)
        w.add_step("sound")
        w.fields[-1].setFocus()
        QTest.keyClicks(w.fields[-1], "a.wav")
        w.scroll.widget().findChild(QSlider).setValue(40)
        self.assertTrue(w.save())
        if os.environ.get("SCREENSHOT"):
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".volume.png")
        self.engine.press(2, 5)
        self.idle()
        self.assertEqual(self.sounds.log, [("a.wav", 40)])

    def test_copy_and_paste_keys(self):
        w, ctrl = self.window, Qt.KeyboardModifier.ControlModifier
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(w))
        self.click_pad(0, 5)
        QTest.keyClick(w.board.pads[0, 5], Qt.Key.Key_V, ctrl)      # nothing copied yet
        self.assertFalse(w.unsaved)
        self.click_pad(0, 1)
        QTest.keyClick(w.board.pads[0, 1], Qt.Key.Key_C, ctrl)
        for x in (3, 7):
            self.click_pad(x, 1)
            QTest.keyClick(w.board.pads[x, 1], Qt.Key.Key_V, ctrl)
            self.assertTrue(w.save())
            self.assertEqual(self.store.pads(0)[f"{x},1"], self.store.pads(0)["0,1"])
        # In a text field the same keys copy and paste text.
        self.click_pad(0, 6)
        w.label.setFocus()
        QTest.keyClicks(w.label, "Hi")
        w.label.selectAll()
        QTest.keyClick(w.label, Qt.Key.Key_C, ctrl)
        w.label.end(False)
        QTest.keyClick(w.label, Qt.Key.Key_V, ctrl)
        self.assertEqual((w.label.text(), w.pad["steps"]), ("HiHi", []))
        self.assertEqual(w.clip["label"], "Previous")

    def test_window_step(self):
        w = self.window
        self.click_pad(5, 5)
        w.add_step("window")
        w.add_step("text")
        self.assertTrue(w.save())       # an unfinished step is fine, it does nothing
        pick = w.scroll.widget().findChild(WindowPicker)
        self.assertEqual(pick.currentText(), "Choose a window…")
        pick.showPopup()
        names = [pick.itemText(i) for i in range(pick.count())]
        self.assertEqual(names[1:], ["Discord  –  #general - Discord",
                                     "chrome  –  News - Google Chrome", "Calculator"])
        pick.hidePopup()
        for row, value, title in ((1, "Discord.exe", ""),
                                  (3, "ApplicationFrameHost.exe", "Calculator")):
            pick.setCurrentIndex(row)
            pick.activated.emit(row)
            self.assertTrue(w.save())
            self.assertEqual(self.store.pads(0)["5,5"]["steps"][0],
                             {"type": "window", "value": value, "title": title})
        pick.setCurrentIndex(1)
        pick.activated.emit(1)
        w.show_steps()
        self.assertEqual(w.scroll.widget().findChild(WindowPicker).currentText(), "Discord")
        if os.environ.get("SCREENSHOT"):
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".window.png")

    def key(self, xy, key):
        QTest.keyClick(self.window.board.pads[xy], key, Qt.KeyboardModifier.ControlModifier)

    def test_cut_and_undo_keys(self):
        w = self.window
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(w))
        start = self.store.data
        self.click_pad(0, 5)
        self.key((0, 5), Qt.Key.Key_Z)
        self.assertEqual(w.status.text(), "Nothing to undo")
        self.key((0, 5), Qt.Key.Key_X)              # an empty pad: nothing to cut
        self.assertIsNone(w.clip)
        self.click_pad(0, 1)
        self.key((0, 1), Qt.Key.Key_X)
        self.assertNotIn("0,1", self.store.pads(0))
        self.click_pad(6, 1)                        # paste over another pad
        self.key((6, 1), Qt.Key.Key_V)
        self.assertEqual(self.store.pads(0)["6,1"]["label"], "Previous")
        self.click_pad(3, 3)
        self.key((3, 3), Qt.Key.Key_Z)
        self.assertEqual(self.store.pads(0)["6,1"]["label"], "Mute")
        self.assertEqual((w.selected, w.pad["label"]), ((6, 1), "Mute"))
        self.key((6, 1), Qt.Key.Key_Z)
        self.assertEqual(self.store.data, start)
        self.assertEqual(w.selected, (0, 1))

    def test_undo_typing_pages_and_bad_edits(self):
        w = self.window
        start = self.store.data
        self.click_pad(0, 1)
        for letter in "abc":                        # saved in between, undone in one go
            QTest.keyClicks(w.label, letter)
            w.save()
        w.undo()
        self.assertEqual(self.store.data, start)
        w.swap((0, 1), (7, 7))
        w.add_page()
        w.undo()
        self.assertEqual((self.tabs(), self.engine.page), ([True], 0))
        w.undo()
        self.assertEqual(self.store.data, start)
        self.click_pad(0, 1)
        w.pad["steps"][0]["value"] = "banana"
        w.touch()
        w.undo()
        self.assertEqual((w.pad["steps"][0]["value"], w.unsaved), ("previous_track", False))
        self.assertEqual(self.store.data, start)
        self.assertEqual(Store(self.path).data, start)

    def test_colour_step(self):
        w = self.window
        self.click_pad(1, 6)
        w.add_step("color")
        self.assertTrue(w.save())
        pick = w.fields[-1]
        self.assertEqual(pick.currentText(), "Red")
        self.engine.press(1, 6)
        self.engine.release(1, 6)
        self.idle()
        w.tick()
        self.assertEqual(w.board.pads[1, 6].color, "#ef4444")
        self.assertEqual(w.pad["color"], "#2563eb")     # the pad's own colour is kept
        if os.environ.get("SCREENSHOT"):
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".color.png")
        for data in ("#22c55e", "normal"):
            pick = w.fields[-1]
            pick.setCurrentIndex(pick.findData(data))
            pick.activated.emit(pick.currentIndex())
            QTest.qWait(20)
            self.assertTrue(w.save())
            self.assertEqual(self.store.pads(0)["1,6"]["steps"][0]["value"], data)
        with mock.patch("launchpad_macro.window.QColorDialog.getColor",
                        return_value=QColor("#123456")):
            pick = w.fields[-1]
            pick.setCurrentIndex(pick.findData("other"))
            pick.activated.emit(pick.currentIndex())
            QTest.qWait(20)
        self.assertEqual(w.fields[-1].currentText(), "#123456")

    def test_light_mode_menus(self):
        w = self.window

        def choose(box, data):
            box.setCurrentIndex(box.findData(data))
            box.activated.emit(box.currentIndex())
            self.assertTrue(w.save())
        self.click_pad(0, 1)
        choose(w.effect, "rainbow")
        self.assertEqual(self.store.pads(0)["0,1"]["effect"], "rainbow")
        seen = set()
        for _ in range(4):
            QTest.qWait(60)
            w.tick()
            seen.add(w.board.pads[0, 1].color)
        self.assertGreater(len(seen), 2)
        w.add_step("color")
        menu = next(b for b in w.scroll.widget().findChildren(Combo)
                    if b.accessibleName() == "Light mode")
        choose(menu, "pulse")
        self.assertEqual(self.store.pads(0)["0,1"]["steps"][-1],
                         {"type": "color", "value": "#ef4444", "effect": "pulse"})
        if os.environ.get("SCREENSHOT"):
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".light.png")
        self.click_pad(1, 1)
        self.assertEqual(w.effect.currentData(), "steady")

    def test_profiles(self):
        w, start = self.window, self.store.pages

        def names():
            w.fill_profile_menu()
            return [a.text() for a in w.profile_menu.actions() if a.isCheckable()]

        def pick(text):
            w.fill_profile_menu()
            next(a for a in w.profile_menu.actions() if a.text() == text).trigger()

        def ask(answer, action, *args):
            with mock.patch("launchpad_macro.window.QInputDialog.getText",
                            return_value=(answer, True)):
                action(*args)
        self.assertEqual(names(), ["Default"])
        self.assertFalse(w.profile_menu.actions()[-1].isEnabled())      # Delete
        self.click_pad(0, 1)
        w.copy()
        ask("Games", pick, "New profile…")
        self.assertEqual((names(), w.profile.text()), (["Default", "Games"], "Games"))
        self.assertIsNone(w.board.pads[1, 1].color)
        w.paste()                                       # pads can be copied across profiles
        ask("Stream", pick, "Duplicate…")
        self.assertEqual(self.store.pads(0)["0,1"]["label"], "Previous")
        ask("Live", pick, "Rename…")
        self.assertEqual(names(), ["Default", "Games", "Live"])
        if os.environ.get("SCREENSHOT"):
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".profiles.png")
            w.profile_menu.popup(w.pos())
            QTest.qWait(100)
            w.profile_menu.grab().save(os.environ["SCREENSHOT"] + ".menu.png")
            w.profile_menu.close()
        QTest.keyClicks(w.label, "x")                   # saved to the profile it was typed in
        pick("Default")
        self.assertEqual(self.store.pages, start)
        self.assertEqual(w.pad["label"], "Previous")
        self.assertEqual(open_pages({**self.store.data, "profile": 2})[0]["pads"]["0,1"]["label"],
                         "Previousx")
        w.undo()                                        # goes to where the change was made
        self.assertEqual((w.profile.text(), w.pad["label"]), ("Live", "Previous"))
        with mock.patch("launchpad_macro.window.QMessageBox.question",
                        return_value=QMessageBox.StandardButton.Yes):
            pick("Delete")
        self.assertEqual((names(), w.profile.text()), (["Default", "Games"], "Games"))
        w.undo()
        self.assertEqual((names(), w.profile.text()), (["Default", "Games", "Live"], "Live"))
        w.add_step("hotkey")
        w.fields[-1].setText("banana")
        w.pad["steps"][-1]["value"] = "banana"
        pick("Default")                     # an edit that isn't valid keeps you here
        self.assertEqual((w.profile.text(), self.store.data["profile"]), ("Live", 2))
        self.assertIn("banana", w.status.text())

    def test_stealth(self):
        w = self.window
        self.controller.start()
        self.addCleanup(self.controller.close)

        def lit():
            """Pads whose latest colour isn't black, from the messages sent."""
            leds = {}
            for m in list(self.midi.sent):
                if m[0] == 0xF0 and len(m) == 13:
                    leds[m[8]] = any(m[9:12])
            return sum(leds.values())
        pads = len(self.store.pads(0))
        self.assertTrue(until(lambda: lit() == pads))
        w.stealth.click()
        self.assertTrue(until(lambda: lit() == 0))
        w.tick()
        self.assertTrue(w.stealth.isChecked())
        self.assertEqual(w.board.pads[0, 1].color, "#8b5cf6")   # still shown in the app
        self.click_pad(0, 6)
        w.add_step("stealth")
        self.assertTrue(w.save())
        w.change("effect", "off")
        self.assertTrue(w.save())
        if os.environ.get("SCREENSHOT"):
            w.tick()
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".stealth.png")
        self.engine.press(0, 6)
        self.engine.release(0, 6)
        self.assertTrue(until(lambda: lit() == pads))
        w.tick()
        self.assertFalse(w.stealth.isChecked())

    def test_new_pads_are_dark_until_lit(self):
        w = self.window
        self.click_pad(2, 7)
        QTest.keyClicks(w.label, "Quiet")
        w.add_step("delay")
        self.assertTrue(w.save())
        self.assertEqual(self.store.pads(0)["2,7"]["effect"], "off")
        self.assertEqual(self.engine.colors()[2, 7], (0, 0, 0))
        self.click_pad(3, 7)                            # a light without a macro
        self.assertEqual(w.effect.currentData(), "off")
        w.swatches["#22c55e"].click()
        self.assertEqual(w.effect.currentData(), "steady")
        self.assertTrue(w.save())
        self.assertEqual(self.store.pads(0)["3,7"]["steps"], [])
        self.engine.press(3, 7)
        self.assertEqual(self.engine.colors()[3, 7], (0x22, 0xc5, 0x5e))
        self.engine.release(3, 7)
        if os.environ.get("SCREENSHOT"):
            w.tick()
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".dark.png")
        w.effect.setCurrentIndex(w.effect.findData("off"))
        self.assertTrue(w.save())
        self.assertEqual(self.engine.colors()[3, 7], (0, 0, 0))

    def test_grey_pads_have_no_steps(self):
        w = self.window

        def middle(xy):
            pad = w.board.pads[xy]
            return pad.grab().toImage().pixelColor(pad.width() // 2, pad.height() // 2).name()

        def edge(xy):
            pad = w.board.pads[xy]
            left = (pad.width() - min(pad.width(), pad.height()) + 6) // 2
            return pad.grab().toImage().pixelColor(left + 1, pad.height() // 2).name()
        for x, steps, light in ((2, False, False), (3, True, False), (4, False, True),
                                (5, True, True)):
            self.click_pad(x, 7)
            if steps:
                w.add_step("delay")
            if light:
                w.set_color("#22c55e")
        self.click_pad(0, 8)
        w.tick()
        self.assertEqual([middle((x, 7)) for x in (1, 2, 3, 4, 5)],
                         ["#30343b", "#30343b", "#000000", "#30343b", "#22c55e"])
        self.assertEqual((edge((2, 7)), edge((4, 7))), ("#30343b", "#22c55e"))
        if os.environ.get("SCREENSHOT"):
            w.grab().save(os.environ["SCREENSHOT"] + ".grey.png")

    def test_settings_reconnect_export_and_import(self):
        w, dialogs = self.window, "launchpad_macro.window."
        dialog = SettingsDialog(w, self.settings, self.sounds)
        buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
        with mock.patch.object(self.controller, "reconnect") as reconnect:
            buttons["Reconnect"].click()
        reconnect.assert_called_once_with()
        if os.environ.get("SCREENSHOT"):
            dialog.show()
            QTest.qWait(100)
            dialog.grab().save(os.environ["SCREENSHOT"] + ".settings2.png")
            w.grab().save(os.environ["SCREENSHOT"] + ".bar.png")
            dialog.close()
        path, start = str(self.path.with_name("export.json")), self.store.data
        with mock.patch(dialogs + "QFileDialog.getSaveFileName", return_value=(path, "")):
            buttons["Export"].click()
        self.assertEqual(dialog.status.text(), "Layout exported")
        w.engine.change_profile(self.store.add_profile, "Games")
        w.show_pages()
        with mock.patch(dialogs + "QFileDialog.getOpenFileName", return_value=(path, "")), \
                mock.patch(dialogs + "QMessageBox.question",
                           return_value=QMessageBox.StandardButton.Yes):
            buttons["Import"].click()
        self.assertEqual((self.store.data, w.profile.text()), (start, "Default"))
        self.assertEqual(dialog.status.text(), "Layout imported")
        with mock.patch(dialogs + "QFileDialog.getOpenFileName", return_value=("", "")):
            buttons["Import"].click()                   # cancelled
        self.assertEqual(dialog.status.text(), "")

    def test_pages_wrap_onto_new_rows(self):
        w = self.window

        def rows():
            QTest.qWait(50)
            boxes = [b.geometry() for b in w.tabs.buttons]
            self.assertTrue(all(w.tabs.rect().contains(box) for box in boxes))
            self.assertFalse(any(a.intersects(b) for a in boxes for b in boxes if a is not b))
            return len({box.y() for box in boxes})
        self.assertEqual(rows(), 1)
        for name in ("Music & sounds", "Streaming", "Games", "Work", "Lights", "A very " * 5):
            self.store.add_page(name)
        w.show_pages()
        self.assertGreater(rows(), 1)
        if os.environ.get("SCREENSHOT"):
            w.grab().save(os.environ["SCREENSHOT"] + ".rows.png")
        w.tabs.buttons[5].click()
        self.assertEqual((self.engine.page, self.tabs().index(True)), (5, 5))
        narrow = rows()
        w.resize(2400, 900)
        self.assertLess(rows(), narrow)
        for _ in range(6):
            self.store.delete_page(1)
        w.show_pages()
        self.assertEqual((rows(), self.tabs()), (1, [True]))

    def test_update_bar(self):
        w, updater = self.window, self.updater
        w.tick()
        self.assertFalse(w.update_bar.isVisible())
        updater.found, updater.message = ("9.0.0", "", ""), "Version 9.0.0 is available."
        w.tick()
        self.assertTrue(w.update_bar.isVisible())
        if os.environ.get("SCREENSHOT"):
            QTest.qWait(100)
            w.grab().save(os.environ["SCREENSHOT"] + ".update.png")
            dialog = SettingsDialog(w, self.settings, self.sounds)
            dialog.show()
            QTest.qWait(150)
            dialog.grab().save(os.environ["SCREENSHOT"] + ".settings3.png")
            dialog.close()
        w.update_buttons[1].click()
        w.tick()
        self.assertFalse(w.update_bar.isVisible())
        self.click_pad(0, 1)
        QTest.keyClicks(w.label, "x")
        updater.setup = "setup.exe"
        with mock.patch("launchpad_macro.window.QApplication.quit") as quit_app:
            w.tick()
            w.tick()
        quit_app.assert_called_once_with()
        self.assertEqual(self.store.pads(0)["0,1"]["label"], "Previousx")   # saved first

    def test_check_for_updates_in_settings(self):
        dialog = SettingsDialog(self.window, self.settings, self.sounds)
        next(b for b in dialog.findChildren(QPushButton)
             if b.text() == "Check for updates").click()
        dialog.show_updates()
        self.assertEqual(dialog.updates.text(), "Only the installed app can update itself.")
