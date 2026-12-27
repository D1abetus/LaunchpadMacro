"""Uses SDL's dummy device, so the real mixer and helper process run silently."""
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from launchpad_macro.sounds import Sounds


class TwoOutputs(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        patch.start()
        self.addCleanup(patch.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "beep.wav")
        with wave.open(self.path, "wb") as file:
            file.setparams((1, 2, 44100, 0, "NONE", ""))
            file.writeframes(b"\0\0" * 22050)
        self.sounds = Sounds()
        self.addCleanup(self.sounds.set_devices, "")
        self.addCleanup(self.sounds.close)
        self.name = self.sounds.devices()[0]

    def test_play_stop_and_restart(self):
        self.sounds.set_devices("", self.name)
        self.sounds.play(self.path, 50)
        self.sounds.play(self.path)
        self.sounds.stop()
        helper = self.sounds._second._process
        helper.kill()
        helper.join()
        self.sounds.play(self.path)         # a dead helper is replaced
        self.assertTrue(self.sounds._second._process.is_alive())
        helper = self.sounds._second._process
        self.sounds.close()
        self.assertFalse(helper.is_alive())

    def test_errors(self):
        self.sounds.set_devices("", self.name)
        with self.assertRaisesRegex(Exception, "missing.wav"):
            self.sounds.play("missing.wav")
        self.sounds.play(self.path)         # still in step after an error

    def test_same_device_twice_plays_once(self):
        self.sounds.set_devices(self.name, self.name)
        self.assertIsNone(self.sounds._second)


if __name__ == "__main__":
    unittest.main()
