"""Finds new versions on GitHub, downloads their installer and starts it."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__

LATEST = "https://api.github.com/repos/D1abetus/LaunchpadMacro/releases/latest"
SETUP = "LaunchpadMacroSetup.exe"
FOLDER = Path(tempfile.gettempdir()) / "LaunchpadMacroUpdate"


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "LaunchpadMacro"})
    return urllib.request.urlopen(request, timeout=20)


def _numbers(version):
    if not re.fullmatch(r"v?\d+(\.\d+)*", version):
        raise ValueError(f"unknown version {version!r}")
    return [int(n) for n in version.lstrip("v").split(".")]


class Updater:
    """Works on a thread of its own; the windows look at its fields."""

    def __init__(self, enabled=getattr(sys, "frozen", False), folder=FOLDER, opener=_open):
        self.enabled, self.folder, self.opener = enabled, Path(folder), opener
        self.message = ""       # what is going on, for people
        self.found = None       # (version, address, sha256) of a newer version
        self.hidden = False     # "Later" was pressed
        self.busy = False
        self.setup = None       # the downloaded installer, ready to run

    def check(self):
        if not self.enabled:
            self.message = "Only the installed app can update itself."
            return
        self._start(self._check, "Checking for updates…", "Couldn't check for updates")

    def install(self):
        self._start(self._download, "Downloading…", "The update failed")

    def _start(self, work, message, problem):
        if self.busy or self.setup:
            return
        self.busy, self.hidden, self.message = True, False, message

        def run():
            try:
                work()
            except Exception as error:
                self.message = f"{problem}: {error}"
            finally:
                self.busy = False
        threading.Thread(target=run, daemon=True).start()

    def _check(self):
        self.found = None
        shutil.rmtree(self.folder, ignore_errors=True)      # left by the last update
        try:
            with self.opener(LATEST) as answer:
                release = json.load(answer)
        except urllib.error.HTTPError as error:
            if error.code != 404:       # 404: nothing has been released yet
                raise
            release = {"tag_name": "0", "assets": []}
        version = release["tag_name"].lstrip("v")
        if _numbers(version) > _numbers(__version__):
            asset = next(a for a in release["assets"] if a["name"] == SETUP)
            kind, _, digest = asset["digest"].partition(":")
            if kind != "sha256":
                raise ValueError("the new version has no checksum")
            self.found = version, asset["browser_download_url"], digest
            self.message = f"Version {version} is available."
        else:
            self.message = "You have the newest version."

    def _download(self):
        version, address, digest = self.found
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True)
        path, sha, done = self.folder / SETUP, hashlib.sha256(), 0
        with self.opener(address) as answer, path.open("wb") as file:
            size = int(answer.headers.get("Content-Length") or 0)
            while block := answer.read(1 << 18):
                file.write(block)
                sha.update(block)
                done += len(block)
                percent = f" {100 * done // size} %" if size else ""
                self.message = f"Downloading version {version}…{percent}"
        if sha.hexdigest() != digest:
            path.unlink()
            raise ValueError("the downloaded file is damaged")
        self.message = f"Installing version {version}…"
        self.setup = path


def run_setup(path):
    """Start the installer. It waits for this app to end, then starts the new one."""
    if sys.platform == "win32":
        # The exe's own library folder must not be passed on to other programs.
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    subprocess.Popen([str(path), "/SILENT", "/NORESTART"], cwd=path.parent, env=env)
