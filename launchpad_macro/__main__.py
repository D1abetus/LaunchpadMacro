import argparse
import multiprocessing
import sys

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from launchpad_macro.engine import Engine
from launchpad_macro.keys import LogInput, SystemInput
from launchpad_macro.layout import Store, data_dir
from launchpad_macro.midi import Controller
from launchpad_macro.settings import Settings
from launchpad_macro.sounds import Sounds
from launchpad_macro.updates import Updater, run_setup
from launchpad_macro.window import Window
from launchpad_macro.windows import Desktop

INSTANCE = "LaunchpadMacro-instance"


def main():
    parser = argparse.ArgumentParser(prog="launchpad_macro")
    parser.add_argument("--layout", default=data_dir() / "layout.json")
    parser.add_argument("--simulate", action="store_true",
                        help="record key presses instead of sending them")
    parser.add_argument("--quit", action="store_true", help="close the running app")
    args = parser.parse_args()

    if sys.platform == "win32":
        # Gives the app its own taskbar button and icon.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LaunchpadMacro")

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Launchpad Macro")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    # A second start only brings up the window that is already running.
    other = QLocalSocket()
    other.connectToServer(INSTANCE)
    if other.waitForConnected(300):
        other.write(b"quit" if args.quit else b"show")
        other.waitForBytesWritten(1000)
        return 0
    if args.quit:
        return 0
    QLocalServer.removeServer(INSTANCE)
    single = QLocalServer()
    single.listen(INSTANCE)

    settings = Settings(data_dir() / "settings.json")
    store = Store(args.layout)
    engine = Engine(store, LogInput() if args.simulate else SystemInput(),
                    Sounds(settings.sound_device, settings.second_device), Desktop())
    controller = Controller(engine)
    updater = Updater()
    window = Window(store, engine, controller, settings, updater)

    def called():
        caller = single.nextPendingConnection()
        caller.waitForReadyRead(500)
        window.quit() if caller.readAll().data() == b"quit" else window.bring_up()
        caller.close()
    single.newConnection.connect(called)
    # Closing the window hides it, but that must not hold up a Windows shutdown.
    app.commitDataRequest.connect(lambda _: setattr(window, "quitting", True))
    controller.start()
    if updater.enabled:
        updater.check()
    window.show()
    code = app.exec()
    engine.shutdown()
    controller.close()
    if updater.setup:
        run_setup(updater.setup)
    return code


if __name__ == "__main__":
    multiprocessing.freeze_support()    # lets the exe start the sound helper
    sys.exit(main())
