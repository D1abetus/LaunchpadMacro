"""The Settings window."""
import json
import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from . import __version__
from .widgets import Combo


class Settings:
    """App settings that are not part of the layout, saved as JSON."""

    def __init__(self, path):
        self.path = Path(path)
        self.sound_device = ""      # "" means the Windows default
        self.second_device = None   # None means no second output
        try:
            data = json.loads(self.path.read_text("utf-8"))
            first, second = data.get("sound_device"), data.get("second_device")
        except (OSError, ValueError, AttributeError):
            return
        if isinstance(first, str):
            self.sound_device = first
        if isinstance(second, str):
            self.second_device = second

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        data = {"sound_device": self.sound_device, "second_device": self.second_device}
        temp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        os.replace(temp, self.path)


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, sounds):
        super().__init__(parent)
        self.settings, self.sounds = settings, sounds
        self.setWindowTitle("Settings")
        self.setMinimumWidth(480)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(12)

        names = {"": "Windows default", **{n: n for n in sounds.devices()}}
        self.first = _picker(names, settings.sound_device, "Sound output")
        self.second = _picker({None: "None", **names}, settings.second_device, "Second output")
        self.first.activated.connect(lambda _: self.save())
        self.second.activated.connect(lambda _: self.save())
        form = QFormLayout()
        form.addRow("Sound output", self.first)
        form.addRow("Second output", self.second)
        box.addLayout(form)
        box.addWidget(QLabel("“Play sound” steps come out of both at the same time. "
                             "Other programs are not affected.",
                             objectName="dim", wordWrap=True))
        form = QFormLayout()
        form.addRow("Launchpad", self._buttons(("Reconnect", parent.reconnect)))
        form.addRow("All profiles", self._buttons(("Export", parent.export_layout),
                                                  ("Import", parent.import_layout)))
        box.addLayout(form)
        box.addWidget(QLabel("Export saves all profiles to a file. Import replaces them all "
                             "with the ones in a file.", objectName="dim", wordWrap=True))
        form = QFormLayout()
        updates = QPushButton("Check for updates", autoDefault=False)
        updates.clicked.connect(lambda: parent.updater.check())
        row = QHBoxLayout()
        row.addWidget(QLabel(__version__))
        row.addWidget(updates)
        row.addStretch()
        form.addRow("Version", row)
        box.addLayout(form)
        self.updates = QLabel(objectName="dim", wordWrap=True)
        box.addWidget(self.updates)
        timer = QTimer(self, interval=100)
        timer.timeout.connect(self.show_updates)
        timer.start()
        self.show_updates()
        self.status = QLabel(objectName="dim", wordWrap=True)
        box.addWidget(self.status)
        box.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def show_updates(self):
        updater = self.parent().updater
        close = " Close this window to install it." if updater.found and not updater.busy else ""
        self.updates.setText(updater.message + close)

    def _buttons(self, *actions):
        row = QHBoxLayout()
        for text, action in actions:
            button = QPushButton(text, autoDefault=False)
            button.clicked.connect(lambda _=False, a=action: self.run(a))
            row.addWidget(button)
        row.addStretch()
        return row

    def run(self, action):
        """Run one of the main window's actions and show its message here too."""
        window = self.parent()
        window.say("")
        action(self)
        self.status.setText(window.status.text())
        self.status.setStyleSheet(window.status.styleSheet())

    def save(self):
        self.settings.sound_device = self.first.currentData()
        self.settings.second_device = self.second.currentData()
        self.sounds.set_devices(self.settings.sound_device, self.settings.second_device)
        try:
            self.settings.save()
        except OSError as error:
            self.status.setText(f"Not saved: {error}")
            self.status.setStyleSheet("color: #ff8a80;")
        else:
            self.status.setText("Saved")
            self.status.setStyleSheet("")


def _picker(names, chosen, label):
    if chosen not in names:
        names = {**names, chosen: f"{chosen} (not connected)"}
    box = Combo()
    box.setAccessibleName(label)
    for name, text in names.items():
        box.addItem(text, name)
    box.setCurrentIndex(list(names).index(chosen))
    return box
