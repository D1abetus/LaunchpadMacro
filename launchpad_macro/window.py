"""The desktop window: a picture of the Launchpad and an editor for one pad."""
import copy
import json
import sys
import time
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QDrag, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QSystemTrayIcon,
    QToolButton, QVBoxLayout, QWidget)

from . import __version__
from .layout import MAX_PAGES, MAX_PROFILES, clean_layout
from .lights import light
from .settings import SettingsDialog
from .widgets import Combo, PageTabs
from .windows import STORE_HOST

ICON = Path(__file__).with_name("icon.ico")
STEPS = {"hotkey": "Hotkey", "text": "Type text", "open": "Open", "window": "Activate window",
         "sound": "Play sound",
         "stop_sounds": "Stop sounds", "mouse": "Mouse", "delay": "Wait",
         "color": "Change colour", "stealth": "Stealth", "page": "Go to page"}
EFFECTS = {"steady": "Steady", "pulse": "Pulse", "blink": "Blink", "rainbow": "Rainbow",
           "off": "Off"}
MODES = {"once": "Run once (press again to stop early)",
         "hold": "Hold the keys down while the pad is held",
         "repeat": "Repeat while the pad is held",
         "toggle": "Loop until pressed again"}
MOUSE = {"left": "Left click", "right": "Right click", "middle": "Middle click",
         "double": "Double click", "scroll_up": "Scroll up", "scroll_down": "Scroll down"}
MEDIA = {"play_pause": "Play / pause", "next_track": "Next track",
         "previous_track": "Previous track", "volume_up": "Volume up",
         "volume_down": "Volume down", "mute": "Mute"}
COLORS = {"Red": "#ef4444", "Orange": "#f97316", "Yellow": "#eab308", "Green": "#22c55e",
          "Cyan": "#06b6d4", "Blue": "#2563eb", "Purple": "#8b5cf6", "Pink": "#ec4899",
          "White": "#d4d4d8"}
STYLE = """
* { font-size: 14px; }
QWidget { background: #16181c; color: #eceef1; }
QLabel, QScrollArea, #steps { background: transparent; }
QPushButton, QToolButton, QLineEdit, QPlainTextEdit, QComboBox, QDoubleSpinBox {
    background: #2a2e35; border: 1px solid #3a4049; border-radius: 6px; padding: 6px 10px; }
QToolButton { padding: 6px; min-width: 16px; }
QComboBox::drop-down { border: none; width: 24px; }
QPushButton:hover, QToolButton:hover, QComboBox:hover { border-color: #737c89; }
QPushButton:focus, QToolButton:focus, QLineEdit:focus, QPlainTextEdit:focus,
QComboBox:focus, QDoubleSpinBox:focus { border-color: #f0a63a; }
QPushButton:disabled, QToolButton:disabled { color: #69717d; }
QPushButton:checked { border-color: #f0a63a; color: #f0a63a; }
QComboBox QAbstractItemView, QMenu { background: #2a2e35; border: 1px solid #3a4049; }
#profile { text-align: left; }
QMenu::item { padding: 6px 22px; } QMenu::item:selected { background: #454c57; }
#panel { background: #1f2227; border: 1px solid #343941; border-radius: 10px; }
#panel QLabel { background: transparent; }
#board { background: #0c0d0f; border: 1px solid #343941; border-radius: 14px; }
#step { background: transparent; border: none; border-top: 1px solid #343941; }
#title { font-size: 17px; font-weight: 600; }
#dim { color: #a0a7b1; font-size: 13px; }
#error { background: #43211f; } #error QLabel { color: #ffd9d5; background: transparent; }
#update { background: #1d3527; } #update QLabel { color: #c9f2d9; background: transparent; }
QSlider { background: transparent; min-height: 22px; }
QSlider::groove:horizontal { background: #3a4049; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #f0a63a; height: 4px; border-radius: 2px; }
QSlider::handle:horizontal { background: #eceef1; width: 14px; margin: -5px 0; border-radius: 7px; }
QSlider::handle:horizontal:focus { background: #f0a63a; }
"""

_K = Qt.Key
KEY_NAMES = {
    _K.Key_Control: "ctrl", _K.Key_Shift: "shift", _K.Key_Alt: "alt", _K.Key_AltGr: "alt_gr",
    _K.Key_Meta: "win", _K.Key_Space: "space", _K.Key_Escape: "esc", _K.Key_Tab: "tab",
    _K.Key_Backtab: "tab", _K.Key_Return: "enter", _K.Key_Enter: "enter",
    _K.Key_Backspace: "backspace", _K.Key_Delete: "delete", _K.Key_Insert: "insert",
    _K.Key_Home: "home", _K.Key_End: "end", _K.Key_PageUp: "page_up",
    _K.Key_PageDown: "page_down", _K.Key_Up: "up", _K.Key_Down: "down", _K.Key_Left: "left",
    _K.Key_Right: "right", _K.Key_CapsLock: "caps_lock", _K.Key_NumLock: "num_lock",
    _K.Key_ScrollLock: "scroll_lock", _K.Key_Print: "print_screen", _K.Key_Pause: "pause",
    _K.Key_Menu: "menu", _K.Key_MediaPlay: "play_pause",
    _K.Key_MediaTogglePlayPause: "play_pause", _K.Key_MediaNext: "next_track",
    _K.Key_MediaPrevious: "previous_track", _K.Key_VolumeUp: "volume_up",
    _K.Key_VolumeDown: "volume_down", _K.Key_VolumeMute: "mute",
    **{_K(_K.Key_F1.value + n): f"f{n + 1}" for n in range(20)},
}
MODIFIERS = ("ctrl", "shift", "alt", "alt_gr", "win")


def key_name(event):
    """Our name for the key in a Qt key event, or None."""
    if event.key() in KEY_NAMES:
        return KEY_NAMES[event.key()]
    code = event.nativeVirtualKey()
    if sys.platform == "win32" and 0x30 <= code <= 0x39:
        return chr(code)            # Shift+1 is "1", not "!"
    if 0x21 <= event.key() < 0x10FFFF:
        return chr(event.key()).lower()
    return None


class Pad(QWidget):
    clicked = Signal(tuple)
    dropped = Signal(tuple, tuple)

    def __init__(self, x, y):
        super().__init__()
        self.pos_xy, self.round = (x, y), y == 0 or x == 8
        self.label, self.color, self.steps = "", None, False
        self.live = self.selected = self.target = False
        self.start = QPoint()
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(48, 48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_pad(self, pad, color, live, selected):
        new = pad["label"] if pad else "", color, bool(pad and pad["steps"]), live, selected
        if new != (self.label, self.color, self.steps, self.live, self.selected):
            self.label, self.color, self.steps, self.live, self.selected = new
            self.setToolTip(self.label)
            self.setAccessibleName(self.label or "Empty pad")
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = min(self.width(), self.height()) - 6
        box = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        # Grey means no steps. Such a pad shows its light as a coloured edge.
        color = QColor("#ffffff" if self.live else self.color if self.steps else "#30343b")
        radius = size / 2 if self.round else 7
        # A dark pad needs an edge to be seen on the dark board.
        p.setPen(QColor("#3a4049") if color.value() < 40 else Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(box, radius, radius)
        if self.color and not self.steps and QColor(self.color).value():
            p.setPen(QPen(QColor(self.color), 3))
            p.drawRoundedRect(box.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1.5, radius - 1.5)
        if self.selected or self.target or self.hasFocus():
            p.setPen(QPen(QColor("#f0a63a" if self.target else "#ffffff"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
        if self.label:
            font = p.font()
            font.setPixelSize(11)
            p.setFont(font)
            p.setPen(QColor("#000000" if color.lightnessF() > .55 or color.green() > 150
                            else "#ffffff"))
            p.drawText(box.adjusted(3, 3, -3, -3), int(
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), self.label)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = event.position().toPoint()
            self.clicked.emit(self.pos_xy)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit(self.pos_xy)
        else:
            super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        far = (event.position().toPoint() - self.start).manhattanLength()
        if not self.color or far < QApplication.startDragDistance():
            return
        drag, data = QDrag(self), QMimeData()
        data.setData("application/x-launchpad-pad", json.dumps(self.pos_xy).encode())
        drag.setMimeData(data)
        drag.setPixmap(self.grab())
        drag.setHotSpot(self.start)
        drag.exec(Qt.DropAction.MoveAction)

    def _target(self, on):
        self.target = on
        self.update()

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-launchpad-pad"):
            event.acceptProposedAction()
            self._target(True)

    def dragLeaveEvent(self, _):
        self._target(False)

    def dropEvent(self, event):
        self._target(False)
        source = tuple(json.loads(bytes(event.mimeData().data("application/x-launchpad-pad").data())))
        event.acceptProposedAction()
        if source != self.pos_xy:
            self.dropped.emit(source, self.pos_xy)


class Board(QFrame):
    """The 9 x 9 pads, always kept square."""

    def __init__(self):
        super().__init__(objectName="board")
        self.setMinimumSize(500, 500)
        self.grid = QGridLayout(self)
        self.grid.setSpacing(2)
        self.pads = {}
        for y in range(9):
            for x in range(9):
                if (x, y) != (8, 0):
                    self.pads[x, y] = pad = Pad(x, y)
                    self.grid.addWidget(pad, y, x)
        for i in range(9):
            self.grid.setRowStretch(i, 1)
            self.grid.setColumnStretch(i, 1)

    def resizeEvent(self, event):
        size = min(self.width(), self.height())
        side, top = (self.width() - size) // 2 + 10, (self.height() - size) // 2 + 10
        self.grid.setContentsMargins(side, top, side, top)
        super().resizeEvent(event)


class RecordButton(QPushButton):
    recorded = Signal(str)

    def __init__(self):
        super().__init__("Record")
        self.setCheckable(True)
        self.toggled.connect(self._toggled)
        self.alone = None       # a modifier pressed with nothing else yet

    def _toggled(self, on):
        self.setText("Press keys…" if on else "Record")
        self.alone = None
        (self.grabKeyboard if on else self.releaseKeyboard)()

    def event(self, event):
        if self.isChecked():
            if event.type() == event.Type.ShortcutOverride:
                event.accept()
                return True
            if event.type() == event.Type.KeyPress:
                self._pressed(event)
                return True
            if event.type() == event.Type.KeyRelease:
                if self.alone and key_name(event) == self.alone:
                    self._done(self.alone)
                return True
        return super().event(event)

    def _pressed(self, event):
        name = key_name(event)
        if not name:
            return
        if name in MODIFIERS:
            self.alone = name
            return
        flags, held = event.modifiers(), Qt.KeyboardModifier
        mods = [n for n, flag in (("ctrl", held.ControlModifier), ("alt", held.AltModifier),
                                  ("shift", held.ShiftModifier), ("win", held.MetaModifier))
                if flags & flag]
        self._done("+".join([*mods, name]))

    def _done(self, hotkey):
        self.setChecked(False)
        self.recorded.emit(hotkey)

    def focusOutEvent(self, event):
        self.setChecked(False)
        super().focusOutEvent(event)


class WindowPicker(Combo):
    """A drop-down of the programs that have a window open right now."""

    def __init__(self, desktop):
        super().__init__()
        self.desktop = desktop
        self.setSizeAdjustPolicy(self.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(12)

    def show_choice(self, program, title):
        self.clear()
        self.addItem(program.removesuffix(".exe") if program else "Choose a window…",
                     (program, title) if program else None)

    def showPopup(self):
        chosen = self.currentData()
        while self.count() > 1:
            self.removeItem(1)
        seen = {chosen[0].casefold()} if chosen and chosen[0].casefold() != STORE_HOST else set()
        for window in self.desktop.windows():
            program = window.program.casefold()
            store = program == STORE_HOST
            if program not in seen or store:
                seen.add(program)
                name = window.title if store else \
                    f"{window.program.removesuffix('.exe')}  –  {window.title}"
                self.addItem(name[:90], (window.program, window.title if store else ""))
        super().showPopup()


def combo(options, value, changed):
    box = Combo()
    for key, text in options.items():
        box.addItem(text, key)
    box.setCurrentIndex(max(0, box.findData(value)))
    box.currentIndexChanged.connect(lambda _: changed(box.currentData()))
    return box


class Window(QMainWindow):
    def __init__(self, store, engine, controller, settings, updater):
        super().__init__()
        self.store, self.engine, self.controller = store, engine, controller
        self.settings, self.updater = settings, updater
        self.selected, self.clip, self.page_shown = (0, 1), None, None
        self.pad, self.unsaved, self.quitting, self.told_tray = {}, False, False, False
        self.setWindowTitle("Launchpad Macro")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setStyleSheet(STYLE)
        self.resize(1180, 760)
        self._build()
        self._build_tray()
        self.save_timer = QTimer(self, singleShot=True, interval=300)
        self.save_timer.timeout.connect(self.save)
        self.show_pages()
        self.tick()
        self.timer = QTimer(self, interval=50)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    # --- building ---------------------------------------------------------
    def _build(self):
        def button(text, action, tip=""):
            b = QPushButton(text, toolTip=tip)
            b.clicked.connect(lambda: action())
            return b

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 18)
        outer.setSpacing(12)

        top = QVBoxLayout()
        top.setSpacing(4)
        top.addWidget(QLabel("Profile", objectName="dim"))
        bar = QHBoxLayout()
        bar.setSpacing(12)
        top.addLayout(bar)
        self.profile = QPushButton(objectName="profile", accessibleName="Profile",
                                   toolTip="Each profile has its own pages and pads")
        self.profile.setFixedWidth(180)
        self.profile_menu = QMenu(self.profile)
        self.profile_menu.setMinimumWidth(180)
        self.profile_menu.aboutToShow.connect(self.fill_profile_menu)
        self.profile.setMenu(self.profile_menu)
        bar.addWidget(self.profile)
        self.device = QLabel()
        self.device.setMinimumWidth(1)      # so its text doesn't limit how small the window gets
        bar.addWidget(self.device, 1)
        bar.addWidget(QLabel(f"Version {__version__}", objectName="dim"))
        bar.addWidget(button("Stop all macros", self.engine.stop_all,
                             "Also gives every pad its own colour and light mode back"))
        self.stealth = button("Stealth", self.engine.toggle_stealth,
                              "Turns off all lights on the Launchpad. The pads still work.")
        self.stealth.setCheckable(True)
        bar.addWidget(self.stealth)
        bar.addWidget(button("Settings", self.open_settings,
                             "Sound outputs, reconnect, export, import and updates"))
        outer.addLayout(top)

        self.error = QFrame(objectName="error", visible=False)
        line = QHBoxLayout(self.error)
        self.error_text = QLabel(wordWrap=True)
        line.addWidget(self.error_text, 1)
        line.addWidget(button("Dismiss", self.dismiss))
        outer.addWidget(self.error)

        self.update_bar = QFrame(objectName="update", visible=False)
        line = QHBoxLayout(self.update_bar)
        self.update_text = QLabel(wordWrap=True)
        line.addWidget(self.update_text, 1)
        self.update_buttons = (button("Install", self.updater.install,
                                      "The app closes and opens again. Your pads are kept."),
                               button("Later", self.hide_update))
        for b in self.update_buttons:
            line.addWidget(b)
        outer.addWidget(self.update_bar)

        columns = QHBoxLayout()
        columns.setSpacing(18)
        outer.addLayout(columns, 1)

        left = QVBoxLayout()
        pages = QHBoxLayout()
        self.tabs = PageTabs()
        self.tabs.chosen.connect(self.open_page)
        pages.addWidget(self.tabs, 1)
        self.add_page_button = button("+ Page", self.add_page)
        self.delete_page_button = button("Delete", self.delete_page, "Delete this page")
        rename = button("Rename", self.rename_page, "Rename this page")
        for b in (self.add_page_button, rename, self.delete_page_button):
            pages.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        left.addLayout(pages)
        self.board = Board()
        for pad in self.board.pads.values():
            pad.clicked.connect(self.select)
            pad.dropped.connect(self.swap)
        left.addWidget(self.board, 1)
        left.addWidget(QLabel("Click a pad to edit it. Drag a pad onto another to swap them. "
                              "A pad turns white while its macro runs. Grey pads have no steps.",
                              objectName="dim", wordWrap=True))
        columns.addLayout(left, 5)

        panel = QFrame(objectName="panel")
        columns.addWidget(panel, 4)
        side = QVBoxLayout(panel)
        side.setContentsMargins(16, 14, 16, 14)
        side.setSpacing(10)
        head = QHBoxLayout()
        self.title = QLabel(objectName="title")
        head.addWidget(self.title, 1)
        self.paste_button = button("Paste", self.paste, "Ctrl+V")
        self.paste_button.setEnabled(False)
        head.addWidget(button("Copy", self.copy, "Ctrl+C"))
        head.addWidget(self.paste_button)
        head.addWidget(button("Clear", self.clear, "Empty this pad (Ctrl+Z brings it back)"))
        side.addLayout(head)

        self.label = QLineEdit(maxLength=40, placeholderText="Label shown on the pad")
        self.label.setAccessibleName("Label")
        self.label.textEdited.connect(lambda text: self.change("label", text))
        side.addWidget(self.label)

        swatches = QHBoxLayout()
        swatches.setSpacing(6)
        self.swatches = {}
        for name, color in COLORS.items():
            swatch = QToolButton(toolTip=name, accessibleName=name)
            swatch.setFixedSize(26, 26)
            swatch.clicked.connect(lambda _=False, c=color: self.set_color(c))
            self.swatches[color] = swatch
            swatches.addWidget(swatch)
        self.custom = button("Other…", self.pick_color)
        swatches.addWidget(self.custom)
        self.effect = combo(EFFECTS, "off", self.set_effect)
        self.effect.setAccessibleName("Light mode")
        self.effect.setToolTip("How the pad is lit. Rainbow goes through all colours.")
        swatches.addWidget(self.effect, 1)
        side.addLayout(swatches)

        side.addWidget(QLabel("When pressed", objectName="dim"))
        self.mode = combo(MODES, "once", self.set_mode)
        side.addWidget(self.mode)

        side.addWidget(QLabel("Steps", objectName="dim"))
        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll = scroll
        side.addWidget(scroll, 1)

        foot = QHBoxLayout()
        self.add_button = QPushButton("Add step")
        menu = QMenu(self.add_button)
        self.add_actions = {}
        for kind, text in STEPS.items():
            self.add_actions[kind] = menu.addAction(text, lambda k=kind: self.add_step(k))
        self.add_button.setMenu(menu)
        foot.addWidget(self.add_button)
        foot.addWidget(button("Test in 2 seconds", self.test,
                              "Gives you time to click the window you want to test in"))
        foot.addStretch()
        side.addLayout(foot)
        self.status = QLabel(objectName="dim", wordWrap=True)
        side.addWidget(self.status)

        # A text field that has the focus handles these keys itself.
        for keys, action in ((QKeySequence.StandardKey.Copy, self.copy),
                             (QKeySequence.StandardKey.Cut, self.cut),
                             (QKeySequence.StandardKey.Paste, self.paste),
                             (QKeySequence.StandardKey.Undo, self.undo)):
            QShortcut(keys, self, action)

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("Launchpad Macro")
        menu = QMenu(self)
        menu.addAction("Open Launchpad Macro", self.bring_up)
        menu.addAction("Stop all macros", self.engine.stop_all)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.bring_up() if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.show()

    # --- window -----------------------------------------------------------
    def bring_up(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def quit(self):
        self.quitting = True
        self.save()
        if self.tray:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event):
        self.save()
        if self.tray and not self.quitting:
            # Keep the pads working in the background.
            event.ignore()
            self.hide()
            if not self.told_tray:
                self.told_tray = True
                self.tray.showMessage(
                    "Launchpad Macro is still running",
                    "Your pads keep working. To quit, right-click this icon.", self.windowIcon())
            return
        event.accept()
        if not self.quitting:
            self.quit()

    def say(self, text, bad=False):
        self.status.setText(text)
        self.status.setStyleSheet("color: #ff8a80;" if bad else "")

    def attempt(self, action, *args):
        """Run a change and show why if it fails. Returns True on success."""
        try:
            action(*args)
            return True
        except (ValueError, OSError) as error:
            self.say(f"Not saved: {error}", bad=True)
            return False

    def tick(self):
        engine, controller = self.engine, self.controller
        with engine.lock:
            page = engine.page
            live = {(x, y) for p, x, y in engine.runs if engine.is_live((p, x, y)) and p == page}
            live |= {xy for xy, run in engine.held.items() if not (run and run.recolored)}
        if page != self.page_shown:
            self.save()
            self.page_shown = page
            self.tabs.set_current(page)
            self.select(self.selected)
        pads, now = self.store.pads(page), time.monotonic()
        for (x, y), widget in self.board.pads.items():
            here = (x, y) == self.selected
            pad = self.pad if here and self.unsaved else pads.get(f"{x},{y}")
            color = "#%02x%02x%02x" % light(*engine.look((page, x, y), pad), x, y, now) \
                if pad else None
            widget.show_pad(pad, color, (x, y) in live, here)
        self.stealth.setChecked(engine.stealth)
        model = controller.model
        self.device.setText(f"Connected: {model.name}" if model else
                            "No Launchpad found. Plug it in to connect.")
        self.device.setStyleSheet("color: #74d99f;" if model else "color: #a0a7b1;")
        problem = engine.error or controller.error or self.store.warning
        self.error_text.setText(problem)
        self.error.setVisible(bool(problem))
        updater = self.updater
        self.update_text.setText(updater.message)
        self.update_bar.setVisible(bool(updater.found) and not updater.hidden)
        for b in self.update_buttons:
            b.setEnabled(not updater.busy and not updater.setup)
        if updater.setup and not self.quitting:
            self.quit()     # the installer starts when the app has ended

    def open_settings(self):
        SettingsDialog(self, self.settings, self.engine.sounds).exec()

    def reconnect(self, _):
        self.controller.reconnect()
        self.say("Reconnecting…")

    def hide_update(self):
        self.updater.hidden = True

    def dismiss(self):
        self.engine.error = self.controller.error = self.store.warning = ""

    # --- profiles ---------------------------------------------------------
    def profile_names(self):
        return [p["name"] or f"Profile {i + 1}"
                for i, p in enumerate(self.store.data["profiles"])]

    def profile_name(self):
        return self.profile_names()[self.store.data["profile"]]

    def show_profile(self):
        name = self.profile.fontMetrics().elidedText(
            self.profile_name(), Qt.TextElideMode.ElideRight, 135)
        self.profile.setText(name.replace("&", "&&"))

    def fill_profile_menu(self):
        menu, names = self.profile_menu, self.profile_names()
        menu.clear()
        for i, name in enumerate(names):
            action = menu.addAction(name.replace("&", "&&"), lambda i=i: self.open_profile(i))
            action.setCheckable(True)
            action.setChecked(i == self.store.data["profile"])
        menu.addSeparator()
        room = len(names) < MAX_PROFILES
        menu.addAction("New profile…", lambda: self.add_profile()).setEnabled(room)
        menu.addAction("Duplicate…", lambda: self.add_profile(True)).setEnabled(room)
        menu.addAction("Rename…", self.rename_profile)
        menu.addAction("Delete", self.delete_profile).setEnabled(len(names) > 1)

    def change_profile(self, change, *args):
        if self.save() and self.attempt(self.engine.change_profile, change, *args):
            self.show_pages()

    def open_profile(self, index):
        if index != self.store.data["profile"]:
            self.change_profile(self.store.open_profile, index)

    def add_profile(self, duplicate=False):
        text = f"{self.profile_name()} copy" if duplicate else \
            f"Profile {len(self.profile_names()) + 1}"
        name, ok = QInputDialog.getText(
            self, "Duplicate profile" if duplicate else "New profile", "Profile name:", text=text)
        if ok:
            self.change_profile(self.store.add_profile, name.strip()[:40], duplicate)

    def rename_profile(self):
        name, ok = QInputDialog.getText(self, "Rename profile", "Profile name:",
                                        text=self.profile_name())
        if ok and self.attempt(self.store.rename_profile, name.strip()[:40]):
            self.show_profile()

    def delete_profile(self):
        answer = QMessageBox.question(
            self, "Delete profile",
            f"Delete the profile “{self.profile_name()}” with all its pages and pads?")
        if answer == QMessageBox.StandardButton.Yes:
            self.change_profile(self.store.delete_profile)

    # --- pages ------------------------------------------------------------
    def show_pages(self):
        """Rebuild the tabs after the list of pages or the profile changed."""
        self.show_profile()
        self.engine.clamp_page()
        pages = self.store.pages
        self.tabs.set_names([page["name"] or f"Page {i + 1}" for i, page in enumerate(pages)])
        self.add_page_button.setEnabled(len(pages) < MAX_PAGES)
        self.delete_page_button.setEnabled(len(pages) > 1)
        self.page_shown = None
        self.tick()

    def open_page(self, index):
        if self.save():
            self.engine.set_page(index)
        self.page_shown = None
        self.tick()

    def add_page(self):
        count = len(self.store.pages)
        if self.save() and self.attempt(self.store.add_page, f"Page {count + 1}"):
            self.engine.set_page(count)
            self.show_pages()

    def rename_page(self):
        page = self.engine.page
        name, ok = QInputDialog.getText(self, "Rename page", "Page name:",
                                        text=self.store.pages[page]["name"])
        if ok and self.save() and self.attempt(self.store.rename_page, page, name.strip()[:40]):
            self.show_pages()

    def delete_page(self):
        page = self.engine.page
        name = self.store.pages[page]["name"]
        answer = QMessageBox.question(self, "Delete page",
                                      f"Delete the page “{name}” and all its pads?")
        if answer == QMessageBox.StandardButton.Yes and self.save() \
                and self.attempt(self.store.delete_page, page):
            self.show_pages()

    # --- the selected pad ---------------------------------------------------
    def select(self, xy):
        if not self.save():
            return
        self.selected = x, y = xy
        self.pad = copy.deepcopy(self.store.pads(self.engine.page).get(f"{x},{y}")) or {
            "label": "", "color": "#2563eb", "effect": "off", "mode": "once", "steps": []}
        self.title.setText(f"Top button {x + 1}" if y == 0 else f"Side button {y}" if x == 8
                           else f"Pad {x + 1}, row {y}")
        self.say("")
        self.show_editor()

    def show_editor(self):
        self.label.setText(self.pad["label"])
        for box, value in (self.mode, self.pad["mode"]), (self.effect, self.pad["effect"]):
            box.blockSignals(True)
            box.setCurrentIndex(box.findData(value))
            box.blockSignals(False)
        for color, swatch in self.swatches.items():
            chosen = self.pad["effect"] != "off" and color == self.pad["color"].lower()
            edge = "#ffffff" if chosen else color
            swatch.setStyleSheet(f"background: {color}; border: 2px solid {edge}; "
                                 "border-radius: 13px; padding: 0; min-width: 0;")
        for kind, action in self.add_actions.items():
            action.setVisible(self.pad["mode"] != "hold" or kind == "hotkey")
        self.show_steps()

    def show_steps(self):
        box = QWidget(objectName="steps")
        rows = QVBoxLayout(box)
        rows.setContentsMargins(0, 0, 6, 0)
        rows.setSpacing(0)
        self.fields = []
        for i, step in enumerate(self.pad["steps"]):
            rows.addWidget(self._step_row(i, step))
        if not self.pad["steps"]:
            rows.addWidget(QLabel("No steps yet. Add one below to make this pad do something.",
                                  objectName="dim", wordWrap=True))
        rows.addStretch()
        self.scroll.setWidget(box)

    def _step_row(self, i, step):
        steps = self.pad["steps"]

        def put(value):
            step["value"] = value
            self.touch()

        row = QFrame(objectName="step")
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 8, 0, 8)
        name = QLabel(STEPS[step["type"]])
        name.setFixedWidth(84)
        name.setWordWrap(True)
        line.addWidget(name, 0, Qt.AlignmentFlag.AlignTop)
        middle = QVBoxLayout()
        line.addLayout(middle, 1)
        field = self._step_field(step, put, middle)
        if field:
            field.setAccessibleName(STEPS[step["type"]])
        self.fields.append(field)

        def move(offset):
            steps.insert(i + offset, steps.pop(i))
            self.touch()
            self.show_steps()

        def remove():
            steps.pop(i)
            self.touch()
            self.show_steps()

        for text, tip, action, on in (("↑", "Move up", lambda: move(-1), i > 0),
                                      ("↓", "Move down", lambda: move(1), i < len(steps) - 1),
                                      ("✕", "Remove step", remove, True)):
            tool = QToolButton(text=text, toolTip=tip, accessibleName=tip, enabled=on)
            # Rebuilding the rows deletes this button, so wait until its click is over.
            tool.clicked.connect(lambda _=False, a=action: QTimer.singleShot(0, a))
            line.addWidget(tool, 0, Qt.AlignmentFlag.AlignTop)
        return row

    def _step_field(self, step, put, box):
        kind, value = step["type"], step.get("value")
        if kind == "hotkey":
            top = QHBoxLayout()
            edit = QLineEdit(value, placeholderText="ctrl+shift+s")
            edit.textEdited.connect(put)
            record = RecordButton()
            media = combo({"": "Media keys…", **MEDIA}, value,
                          lambda key: key and (edit.setText(key), put(key)))
            record.recorded.connect(lambda key: (edit.setText(key), put(key)))
            top.addWidget(edit, 1)
            top.addWidget(record)
            box.addLayout(top)
            box.addWidget(media)
            return edit
        if kind == "text":
            edit = QPlainTextEdit(value)
            edit.setFixedHeight(76)
            edit.setTabChangesFocus(True)
            edit.textChanged.connect(lambda: put(edit.toPlainText()))
            box.addWidget(edit)
            return edit
        if kind in ("open", "sound"):
            top = QHBoxLayout()
            hint = "Website, program, file or folder" if kind == "open" else "Sound file"
            edit = QLineEdit(value, placeholderText=hint)
            edit.textEdited.connect(put)
            kinds = "" if kind == "open" else "Sounds (*.wav *.ogg *.mp3 *.flac)"

            def browse():
                path, _ = QFileDialog.getOpenFileName(self, "Choose a file", value or "", kinds)
                if path:
                    path = str(Path(path))
                    edit.setText(path)
                    put(path)
            pick = QPushButton("Browse…")
            pick.clicked.connect(browse)
            top.addWidget(edit, 1)
            top.addWidget(pick)
            box.addLayout(top)
            if kind == "sound":
                box.addLayout(self._volume_row(step))
            return edit
        if kind == "stealth":
            box.addWidget(QLabel("Turns all lights off, or back on.", objectName="dim",
                                 wordWrap=True))
            return None
        if kind == "color":
            return self._color_field(step, put, box)
        if kind == "window":
            return self._window_field(step, box)
        if kind == "delay":
            field = QDoubleSpinBox(minimum=0, maximum=3600, singleStep=0.1, decimals=2,
                                   suffix=" s", value=value)
            field.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            field.wheelEvent = lambda event: event.ignore()
            field.valueChanged.connect(put)
        elif kind == "mouse":
            field = combo(MOUSE, value, put)
        elif kind == "page":
            field = combo({n: p["name"] or f"Page {n + 1}"
                           for n, p in enumerate(self.store.pages)}, value, put)
        else:
            return None
        box.addWidget(field)
        return field

    def _color_field(self, step, put, box):
        value = step["value"].lower()
        names = {c: name for name, c in COLORS.items()}
        if value != "normal":
            names.setdefault(value, value)
        pick = Combo()
        for color, name in names.items():
            patch = QPixmap(16, 16)
            patch.fill(QColor(color))
            pick.addItem(QIcon(patch), name, color)
        pick.addItem("Other…", "other")
        pick.addItem("The pad's own colour", "normal")
        pick.setCurrentIndex(pick.findData(value))

        def picked():
            color = pick.currentData()
            if color == "other":
                chosen = QColorDialog.getColor(QColor(step["value"]), self, "Colour")
                color = chosen.name() if chosen.isValid() else step["value"]
            if color != step["value"]:
                put(color)
            QTimer.singleShot(0, self.show_steps)
        pick.activated.connect(lambda _: picked())
        box.addWidget(pick)

        def set_effect(effect):
            step["effect"] = effect
            pick.setEnabled(effect not in ("rainbow", "off"))
            self.touch()
        effects = combo(EFFECTS, step["effect"], set_effect)
        effects.setAccessibleName("Light mode")
        effects.setVisible(value != "normal")
        pick.setEnabled(value == "normal" or step["effect"] not in ("rainbow", "off"))
        box.addWidget(effects)
        note = QLabel("If the pad already looks like this, it changes back.",
                      objectName="dim", wordWrap=True)
        note.setVisible(value != "normal")
        box.addWidget(note)
        return pick

    def _window_field(self, step, box):
        pick, title = WindowPicker(self.engine.desktop), QLineEdit(step["title"])
        pick.show_choice(step["value"], step["title"])
        title.setPlaceholderText("Only if the title contains… (optional)")
        title.setAccessibleName("Window title contains")

        def picked():
            if pick.currentData():
                step["value"], step["title"] = pick.currentData()
                title.setText(step["title"])
                self.touch()

        def typed(text):
            step["title"] = text
            self.touch()
        pick.activated.connect(lambda _: picked())
        title.textEdited.connect(typed)
        box.addWidget(pick)
        box.addWidget(title)
        return pick

    def _volume_row(self, step):
        slider = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, pageStep=10,
                         value=step.get("volume", 100), accessibleName="Volume")
        slider.wheelEvent = lambda event: event.ignore()
        number = QLabel(f"{slider.value()} %")
        number.setFixedWidth(48)
        number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        def changed(value):
            number.setText(f"{value} %")
            step["volume"] = value
            self.touch()
        slider.valueChanged.connect(changed)
        row = QHBoxLayout()
        row.addWidget(QLabel("Volume", objectName="dim"))
        row.addWidget(slider, 1)
        row.addWidget(number)
        return row

    # --- editing ------------------------------------------------------------
    def touch(self):
        self.unsaved = True
        self.save_timer.start()

    def save(self):
        """Save the pad being edited. Returns False if it is not valid yet."""
        self.save_timer.stop()
        if not self.unsaved:
            return True
        page = self.engine.page if self.page_shown is None else self.page_shown
        if self.attempt(self.store.set_pad, page, *self.selected, self.pad, True):
            self.unsaved = False
            self.say("Saved")
            return True
        return False

    def change(self, name, value):
        self.pad[name] = value
        self.touch()

    def set_color(self, color):
        """Choosing a colour also turns the light on."""
        if self.pad["effect"] == "off":
            self.pad["effect"] = "steady"
        self.change("color", color)
        self.show_editor()

    def set_effect(self, effect):
        self.change("effect", effect)
        self.show_editor()

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.pad["color"]), self, "Pad colour")
        if color.isValid():
            self.set_color(color.name())

    def set_mode(self, mode):
        if mode == "hold" and any(s["type"] != "hotkey" for s in self.pad["steps"]):
            self.say("Hold works only with hotkey steps. Remove the other steps first.", bad=True)
        else:
            self.change("mode", mode)
        self.show_editor()

    def add_step(self, kind):
        step = {"type": kind}
        if kind not in ("stop_sounds", "stealth"):
            step["value"] = {"delay": 0.5, "mouse": "left", "page": 0, "color": "#ef4444"}.get(kind, "")
        if kind == "sound":
            step["volume"] = 100
        if kind == "color":
            step["effect"] = "steady"
        if kind == "window":
            step["title"] = ""
        self.pad["steps"].append(step)
        self.touch()
        self.show_steps()
        if self.fields[-1]:
            self.fields[-1].setFocus()
        bar = self.scroll.verticalScrollBar()
        QTimer.singleShot(50, bar, lambda: bar.setValue(bar.maximum()))

    def copy(self):
        self.clip = copy.deepcopy(self.pad)
        self.paste_button.setEnabled(True)
        self.say("Copied")

    def paste(self):
        if not self.clip:
            return
        self.save()             # on its own, so that undo brings it back
        self.unsaved = False
        if self.attempt(self.store.set_pad, self.engine.page, *self.selected, self.clip):
            self.select(self.selected)
            self.say("Pasted")

    def cut(self):
        x, y = self.selected
        self.save()
        if f"{x},{y}" in self.store.pads(self.engine.page):
            self.copy()
            self.clear()
            self.say("Cut")

    def undo(self):
        if not self.save():     # an edit that isn't valid was never saved, so just drop it
            self.unsaved = False
            self.select(self.selected)
            self.say("Undone")
            return
        if not self.store.history:
            self.say("Nothing to undo")
            return
        try:
            before = self.store.data
            where = self.store.undo()
        except OSError as error:
            self.say(f"Not saved: {error}", bad=True)
            return
        after = self.store.data
        if before["profile"] != after["profile"] or \
                len(before["profiles"]) != len(after["profiles"]):
            self.engine.change_profile(lambda: None)
        if where:
            self.engine.set_page(where[0])
            self.selected = where[1:]
        self.show_pages()       # also shows the pad again
        self.say("Undone")

    def clear(self):
        self.save()
        self.unsaved = False
        if self.attempt(self.store.set_pad, self.engine.page, *self.selected, None):
            self.select(self.selected)
            self.say("Cleared")

    def swap(self, a, b):
        if self.save() and self.attempt(self.store.swap, self.engine.page, a, b):
            self.select(b)

    def test(self):
        if not self.save():
            return
        x, y = self.selected
        hold = 50 if self.pad["mode"] == "once" else 1000
        self.say("Click the window you want to test in…")

        def go():
            self.engine.press(x, y)
            QTimer.singleShot(hold, lambda: self.engine.release(x, y))
            self.say("Test sent")
        QTimer.singleShot(2000, go)

    # --- files --------------------------------------------------------------
    def export_layout(self, parent):
        if not self.save():
            return
        path, _ = QFileDialog.getSaveFileName(parent, "Export layout", "launchpad-layout.json",
                                              "Layouts (*.json)")
        if path:
            text = json.dumps(self.store.data, indent=2, ensure_ascii=False)
            if self.attempt(Path(path).write_text, text, "utf-8"):
                self.say("Layout exported")

    def import_layout(self, parent):
        path, _ = QFileDialog.getOpenFileName(parent, "Import layout", "", "Layouts (*.json)")
        if not path:
            return
        try:
            data = clean_layout(json.loads(Path(path).read_text("utf-8")))
        except (ValueError, OSError) as error:
            QMessageBox.warning(parent, "Import layout", f"That file can't be used: {error}")
            return
        answer = QMessageBox.question(parent, "Import layout",
                                      "Replace all your profiles, pages and pads with this file?")
        if answer == QMessageBox.StandardButton.Yes:
            self.unsaved = False
            if self.attempt(self.engine.change_profile, self.store.edit, lambda _: data):
                self.show_pages()
                self.say("Layout imported")
