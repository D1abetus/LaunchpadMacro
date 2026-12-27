"""Plays sound files through one output device, or through two at once.

pygame can only have one device open per process, so the second output is
played by a small helper process.
"""
import multiprocessing
import threading

REPLY_TIME = 20     # seconds; the first sound may wait for the helper to start


class Player:
    """Plays sounds on one device in this process."""

    def __init__(self, device=""):
        self._lock = threading.Lock()
        self._cache = {}
        self._device = device       # "" means the Windows default

    def open(self):
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(devicename=self._device or None)
            pygame.mixer.set_num_channels(32)
        return pygame.mixer

    def play(self, path, volume=100):
        with self._lock:
            mixer = self.open()
            path = path.strip().strip('"')
            if path not in self._cache:
                self._cache[path] = mixer.Sound(path)
            sound = self._cache[path]
            sound.set_volume((volume / 100) ** 2)   # sounds even to the ear
            sound.play()

    def stop(self):
        import pygame
        with self._lock:
            if pygame.mixer.get_init():
                pygame.mixer.stop()

    def set_device(self, name):
        """Play through another device. The next sound opens it."""
        import pygame
        with self._lock:
            self._device = name
            self._cache.clear()
            pygame.mixer.quit()

    def devices(self):
        """Names of the devices that sounds can be played through."""
        import pygame
        from pygame._sdl2.audio import get_audio_device_names
        with self._lock:
            opened = not pygame.mixer.get_init()
            try:
                if opened:
                    pygame.mixer.init()     # names are only known once audio is on
                return list(get_audio_device_names(False))
            except pygame.error:
                return []
            finally:
                if opened:
                    pygame.mixer.quit()


def _helper(pipe, device):
    """The helper process: runs commands until the app closes the pipe."""
    player = Player(device)
    try:
        player.open()       # so that the first sound starts without a delay
    except Exception:
        pass                # play() tries again and reports the problem
    while True:
        try:
            command, *args = pipe.recv()
        except (EOFError, OSError):
            return
        try:
            getattr(player, command)(*args)
            pipe.send(None)
        except Exception as error:
            pipe.send(str(error))


class HelperPlayer:
    """A Player on another device, in a helper process."""

    def __init__(self, device):
        self._device = device
        self._pipe = self._process = None
        self.start()

    def start(self):
        context = multiprocessing.get_context("spawn")
        self._pipe, theirs = context.Pipe()
        self._process = context.Process(target=_helper, args=(theirs, self._device), daemon=True)
        self._process.start()
        theirs.close()

    def send(self, *command):
        if not self._process.is_alive():
            self.close()
            self.start()
        self._pipe.send(command)

    def result(self):
        """Wait for the last command and raise its error, if it had one."""
        try:
            if not self._pipe.poll(REPLY_TIME):
                raise EOFError
            error = self._pipe.recv()
        except (EOFError, OSError):
            self._process.kill()        # the next send() starts a new one
            self._process.join(1)
            raise OSError("The second sound output stopped working. Try again.") from None
        if error:
            raise OSError(f"Second sound output: {error}")

    def close(self):
        self._pipe.close()
        self._process.join(1)
        if self._process.is_alive():
            self._process.kill()


class Sounds:
    """What the rest of the app uses: one or two outputs."""

    def __init__(self, device="", second=None):
        self._lock = threading.RLock()
        self._main, self._second = Player(device), None
        self.set_devices(device, second)

    def set_devices(self, device, second=None):
        """"" is the Windows default. A second device of None means no second."""
        with self._lock:
            if self._second:
                self._second.close()
            self._second = None
            self._main.set_device(device)
            if second is not None and second != device:
                self._second = HelperPlayer(second)

    def devices(self):
        return self._main.devices()

    def play(self, path, volume=100):
        self._both("play", path, volume)

    def stop(self):
        self._both("stop")

    def close(self):
        with self._lock:
            if self._second:
                self._second.close()
                self._second = None

    def _both(self, command, *args):
        with self._lock:
            second = self._second
            if second:
                second.send(command, *args)
            try:
                getattr(self._main, command)(*args)
            finally:
                if second:
                    second.result()
