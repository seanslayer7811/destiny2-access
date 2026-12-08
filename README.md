# Destiny 2 Access

Speaks Destiny 2's menus through NVDA (the Windows voice when NVDA is not running) and lets you work them from the keyboard. It runs as a separate program next to the game: it reads the screen and moves the mouse or a virtual controller (ViGEm). It never touches the game's files or memory.

## Start

1. Install the ViGEmBus driver (for the virtual controller).
2. Run `Destiny 2 Access Setup.exe` from the latest release: it installs Python 3.12 if needed, the packages, and a Start menu and desktop shortcut that starts the reader (and Destiny 2 if it isn't running).

## Files

- `src/`: the reader (keyboard hook, menus, speech, mouse and controller).
- `tools/`: helpers used while building it.
- `nvda/`: the NVDA controller client.
