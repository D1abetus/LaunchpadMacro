# Launchpad Macro

Turns a Novation Launchpad into a macro keyboard: each pad can press hotkeys,
type text, open programs and websites, play sounds, click the mouse or switch
page. The idea comes from [LPHK](https://github.com/nimaid/LPHK); the code is new.

## Install (Windows)

Download `LaunchpadMacroSetup.exe` from the
[latest release](https://github.com/D1abetus/LaunchpadMacro/releases/latest) and run it.
It installs the app for you only, in `%LOCALAPPDATA%\Programs\LaunchpadMacro`, with
desktop and Start menu shortcuts. The installer isn't signed, so Windows may warn about
it: choose **More info** and **Run anyway**.

When the app starts, it checks this repository for a new version and shows an **Install**
button if there is one. Nothing is installed until you press it. Your pads, profiles and
settings are kept. **Settings** also has **Check for updates**.

Plug in the Launchpad and the app connects by itself. Closing the window keeps
the pads working; to quit, right-click the icon by the clock.

Close Ableton Live or other software that uses the Launchpad first, because
Windows usually lets only one program use a MIDI device at a time.

## Supported models

Mini MK3, X, Pro MK3, MK2, Pro, and the original Launchpad / Mini / S (these
show only red, green and mixes of the two).

## Profiles

The **Profile** menu at the left of the top bar switches between profiles, and also adds,
duplicates, renames and deletes them. Each profile has its own pages and pads, for example
one for games and one for streaming. Switching stops running macros.
**Export** and **Import** in **Settings** cover all profiles.

## Copying, cutting and undoing

Click a pad and press Ctrl+C (copy) or Ctrl+X (cut), then click another pad and press
Ctrl+V. This takes the whole pad: steps, mode, label and colour. Ctrl+Z takes back the
last change, up to 100 changes since the app was started. In a text field, these keys
work on the text.

## Colours and light modes

Each pad has a colour and, in the menu next to the colours, a light mode: steady, pulse,
blink, rainbow (all colours) or off. A new pad is off until you choose a colour or a light
mode. A pad can also have a light without a macro.

In the app, pads without steps are grey, with a coloured edge if they have a light. Pads
with steps are black (off) or show their colour.

The "Change colour" step gives the pad another colour and light mode until its macro
changes it again, you edit the pad or the app closes. If the pad already looks like that,
it goes back to its own look, so a mute button can pulse red on one press and be normal on
the next. "Stop all macros" gives every pad its own look back.

## Stealth

**Stealth** in the top bar turns off all lights on the Launchpad, while the pads keep
working. Press it again to turn them back on. The "Stealth" step does the same from a pad.
The lights are always on when the app starts.

## Activating a window

The "Activate window" step brings a program's window to the front, so the steps after
it go there. Pick the program from the list of open windows. If it has several windows,
type a part of the right one's title. If no window is found, the macro stops.

## Sound settings

**Settings** has the device that "Play sound" steps come out of, and an optional
second one that plays the same sound at the same time. Each "Play sound" step has
its own volume.

## Modes

| Mode | What it does |
| --- | --- |
| Run once | Runs the steps. Pressing again while they run stops them. |
| Hold | Keeps the hotkeys down for as long as you hold the pad. |
| Repeat | Repeats the steps while you hold the pad. |
| Loop | Loops until you press the pad again. |

Only import layouts you trust, since a layout can open programs and type.

Your layout is saved in `%APPDATA%\LaunchpadMacro\layout.json`.
Windows blocks simulated keys from reaching programs that run as administrator,
unless this app also runs as administrator.

## Development

`build.bat` builds and installs the app from this folder. It needs Python 3.11+.

To release a version, change `__version__` in `launchpad_macro/__init__.py` and push it to
the default branch. GitHub then builds, tests and releases the installer, and installed
apps offer it.

    pip install -r requirements.txt
    python -m unittest discover -s tests -t .
    python -m launchpad_macro               # run without building
    python -m launchpad_macro --simulate    # records keys instead of sending them
