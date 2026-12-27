import hashlib
import io
import json
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path

from launchpad_macro import __version__
from launchpad_macro.updates import LATEST, SETUP, Updater

from .test_app import until

FILE = b"installer" * 100_000


class Answer(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = Message()
        self.headers["Content-Length"] = str(len(data))


class Updates(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file, self.version = FILE, "999.0.0"
        self.updater = Updater(True, Path(folder.name) / "update", self.open)

    def open(self, url):
        if url != LATEST:
            self.assertEqual(url, "https://example.com/setup")
            return Answer(self.file)
        if self.version is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", Message(), None)
        return Answer(json.dumps({"tag_name": f"v{self.version}", "assets": [
            {"name": "other.zip"},
            {"name": SETUP, "browser_download_url": "https://example.com/setup",
             "digest": "sha256:" + hashlib.sha256(FILE).hexdigest()}]}).encode())

    def run_and_wait(self, action):
        action()
        self.assertTrue(until(lambda: not self.updater.busy))
        return self.updater.message

    def test_download_a_new_version(self):
        self.assertEqual(self.run_and_wait(self.updater.check), "Version 999.0.0 is available.")
        self.run_and_wait(self.updater.install)
        self.assertEqual(self.updater.setup.name, SETUP)
        self.assertEqual(self.updater.setup.read_bytes(), FILE)

    def test_nothing_newer(self):
        for self.version in (__version__, "0.9.1", None):
            self.assertEqual(self.run_and_wait(self.updater.check), "You have the newest version.")
            self.assertIsNone(self.updater.found)

    def test_damaged_download_is_not_run_and_can_be_retried(self):
        self.run_and_wait(self.updater.check)
        self.file = FILE[:-1]
        self.assertIn("damaged", self.run_and_wait(self.updater.install))
        self.assertIsNone(self.updater.setup)
        self.assertFalse((self.updater.folder / SETUP).exists())
        self.file = FILE
        self.run_and_wait(self.updater.install)
        self.assertTrue(self.updater.setup)

    def test_no_connection(self):
        def fail(url):
            raise urllib.error.URLError("offline")
        self.updater.opener = fail
        self.assertIn("Couldn't check for updates", self.run_and_wait(self.updater.check))
        self.assertIsNone(self.updater.found)
