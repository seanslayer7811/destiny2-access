# Destiny 2 Access

Speaks Destiny 2's menus through NVDA (the Windows voice when NVDA is not running) and lets you work them from the keyboard. It runs as a separate program next to the game: it reads the screen and moves the mouse or a virtual controller (ViGEm). It never touches the game's files or memory.

## Start

1. Install Python 3 and the ViGEmBus driver.
2. Run `start.cmd`, then start Destiny 2.

## Files

- `src/`: the reader (keyboard hook, menus, speech, mouse and controller).
- `tools/`: helpers used while building it.
- `nvda/`: the NVDA controller client.
