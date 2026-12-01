# iBook G3 clamshell at 1024×768

The original clamshell iBook shipped with an 800×600 screen. This project patches its boot ROM so it can drive a 12.1" 1024×768 panel instead, properly, everywhere: the startup screen, Mac OS 9 and Mac OS X.

You can grab the firmware from [Releases](../../releases) and flash it from Mac OS 9 with a tweaked copy of Apple's own firmware updater. Only the main firmware image gets replaced. Apple's backup image stays on the chip, so you can always get back.

## Does it work?

| | |
|---|---|
| Startup screen | ✅ 1024×768 |
| Mac OS 9 | ✅ 1024×768, millions of colours, 3D acceleration (Bugdom runs) |
| Mac OS X 10.4 Tiger | ✅ 1024×768, millions of colours, 2D acceleration, with no changes to the system |
| Sleep under Mac OS X | ❌ It goes to sleep, but doesn't wake up. Turn sleep off for now |
| Panther / Leopard | Haven't tried. They should work, since the fix lives entirely in the ROM |

So far it's been tested on one machine: an original iBook with a Samsung LTN121X1-L02 panel.

## Getting it

From [Releases](../../releases):

- **`ibook-xga-v1.0.zip`**: the firmware updater. This is what most people want.
- **`clamshell_xga_v1.0_main.bin`**: the raw ROM image, if you'd rather use a flash programmer.
- **`clamshell_xga_v1.0_full.bin`**: a full 1 MB ROM image, for reference. Don't write this one straight to a chip: its MAC address is blank.
- **`ibook-restore-stock-4.1.7.zip`**: puts Apple's original firmware back.

[docs/FLASHING.md](docs/FLASHING.md) walks you through it. The short version: your iBook needs to be on Boot ROM 4.1.7f4 (Apple's last update) and plugged in. Then, in Mac OS 9, you run the updater, restart holding Command + Power until you hear a long tone, and let it finish. Afterwards the updater will claim the firmware "was not updated". It was; just click Cancel.

If you'd rather build it yourself, you'll need Python 3 and Apple's *iBook Firmware Update 4.1.7*. [Macintosh Repository](https://www.macintoshrepository.org/34363-ibook-firmware-update-4-1-7) has a copy. Then run:

```bash
mkdir -p input && cp ~/Downloads/iBook_FWUpdate_4.1.7.smi.bin input/
```
```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin
```

You'll get the same files as the release, byte for byte. The script checks against [SHA1SUMS](SHA1SUMS).

## What's actually changed

In short: the panel settings the firmware uses at startup, and the display driver built into the ROM. The driver now knows about 1024×768 for every 12.1" panel it might detect, offers it as the default resolution, and claims a newer version number than the drivers on disk, so both Mac OS 9 and Mac OS X use it. It also had a bug that crashed Mac OS X, and that's fixed. The full list, with offsets, is in [the writeup](docs/WRITEUP.md#2-what-the-firmware-changes).

## Known issues

- **Mac OS X won't wake from sleep.** The machine just ends up switched off. Set Energy Saver to never sleep. I don't know yet whether the firmware causes this or whether this particular iBook never woke properly under OS X. If you want to dig in, see [DEVELOPING.md](docs/DEVELOPING.md#whats-left).
- **The first time you start Mac OS X after flashing,** you might need to reset PRAM (hold Command-Option-P-R at the chime).
- **No 3D acceleration in Tiger.** Apple never shipped an OpenGL driver for this chip under OS X. 2D acceleration works fine.
- **Mac OS 9 wants a recheck** on this exact build. It was perfect on the build just before, and the last two fixes touched the driver it uses too.

## More reading

- [FLASHING.md](docs/FLASHING.md): how to flash it, check it, and undo it
- [HARDWARE.md](docs/HARDWARE.md): the panel and the wiring (short version: shield your LVDS cable)
- [WRITEUP.md](docs/WRITEUP.md): the whole story: how the ROM works, what I changed, and the long hunt for why Mac OS X kept crashing
- [DEVELOPING.md](docs/DEVELOPING.md): working on the code, testing changes without reflashing, and what's left to do
- [SSH_TO_OLD_MACS.md](docs/SSH_TO_OLD_MACS.md): getting a modern Mac to SSH into Tiger
- [AGENTS.md](AGENTS.md): notes for AI coding agents

## Credits

Apple wrote the firmware, the updater and the drivers this builds on. The repository itself contains none of Apple's code; the release files contain Apple's firmware and updater, modified. Thanks to joevt for the Mac OS 9 ROM dumper I used the whole way through. The reverse engineering, tools and docs were done with Claude (Anthropic).

## License

The code and docs here are [MIT](LICENSE). Apple's firmware, updater and drivers (including the parts in the release files) belong to Apple and aren't covered. No warranty: flash at your own risk.
