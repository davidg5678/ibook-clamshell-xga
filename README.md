# iBook G3 Clamshell at 1024×768

If you'd like to read a 100% human-written writeup of this project, take a look at my blog post here: https://davidigreen.com/blog/adding-an-xga-lcd-to-an-ibook-clamshell

The iBook G3 Clamshell shipped with an 800×600 screen. This project patches its boot ROM so it can drive a 12.1" 1024×768 panel instead. The ROM enables artifact-free XGA on the startup screen, in Open Firmware, and most importantly, in Mac OS 9 and Mac OS X.

You can grab the firmware from [Releases](../../releases) and flash it from Mac OS 9 with a tweaked copy of Apple's own firmware updater. Only the main firmware image gets replaced. Apple's backup image stays on the chip, so you can always get back if something goes wrong.

## Does it work?

| | |
|---|---|
| Startup screen | 1024×768 |
| Mac OS 9 | 1024×768, millions of colors, 3D acceleration |
| Mac OS X 10.4 Tiger | 1024×768, millions of colors, 2D acceleration |
| Sleep | Mac OS 9 sleeps and wakes fine. Under Mac OS X my iBook won't wake, but I think that's my machine, not the ROM |
| Panther / Leopard | I haven't tried them yet, but I thikn they should work. |

So far it's just been tested on my Blueberry iBook with a Samsung LTN121X1-L02 panel. I look forward to hearing if this works on your Clamshells too!

## Getting it

From [Releases](../../releases):

- **`ibook-xga-v1.0.zip`**: the firmware updater. This is what most people want.
- **`clamshell_xga_v1.0_main.bin`**: the raw ROM image, for a flash programmer. I don't know anyone with the gear for this, but it's here in case you want it for some reason.
- **`clamshell_xga_v1.0_full.bin`**: a full 1 MB ROM image, for reference. Don't write this one straight to a chip: its MAC address is blank.
- **`ibook-restore-stock-4.1.7.zip`**: puts Apple's original firmware back.

[docs/FLASHING.md](docs/FLASHING.md) walks you through the ROM flashing process. Your iBook needs to be on Boot ROM 4.1.7f4 (Apple's last firmware update) and plugged in. Then, in Mac OS 9, you run the updater, restart holding Command + Power until you hear a long tone, and let it finish. Afterward the updater will claim the firmware "was not updated". But it was, just click Cancel, and you should be all set for XGA!

If you'd rather build this project yourself, you'll need Python 3 and Apple's *iBook Firmware Update 4.1.7*. Then run:

```bash
mkdir -p input && cp ~/Downloads/iBook_FWUpdate_4.1.7.smi.bin input/
```
```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin
```

You'll get the same files as the release, byte for byte. The script checks against [SHA1SUMS](SHA1SUMS).

## What I've changed in the ROM

This new ROM tweaks the panel settings the firmware uses at startup, and also the display driver built into the ROM. The driver now knows about 1024×768 for every 12.1" panel it might detect, and offers it as the default resolution. It also claims a newer version number, which is what Mac OS 9 goes by, and a newer date, which is what Mac OS X goes by, so both use it instead of the drivers on disk. The full list of changes, is available in [the writeup](docs/WRITEUP.md#2-what-the-firmware-changes) here.

## Known issues

- **The first time you start Mac OS X after flashing,** you might need to reset PRAM (hold Command-Option-P-R at the chime).
- **Sleep under Mac OS X.** My iBook won't wake from sleep in Mac OS X; it just ends up switched off. I'm fairly sure that's a problem with my machine rather than the ROM work, since Mac OS 9 sleeps and wakes fine. If yours does the same, set Energy Saver to never sleep. More in [DEVELOPING.md](docs/DEVELOPING.md#whats-left).

## More reading

- [FLASHING.md](docs/FLASHING.md): how to flash your iBook with this new ROM
- [HARDWARE.md](docs/HARDWARE.md): information about the LCD panel and the wiring
- [WRITEUP.md](docs/WRITEUP.md): how the ROM works, what I changed, and more info about how this was all developed
- [DEVELOPING.md](docs/DEVELOPING.md): if you're interested in working on the code, testing changes without reflashing, and what's left to do, take a look here.
- [SSH_TO_OLD_MACS.md](docs/SSH_TO_OLD_MACS.md): getting a modern Mac to SSH into Tiger
- [AGENTS.md](AGENTS.md): notes for AI coding agents if you decide to use them to work on this project some more

## Credits

Apple wrote the original firmware, the updater and the drivers this project builds on. The repository itself contains none of Apple's code; the release files contain Apple's firmware and updater, with modifications. The reverse engineering, tools and docs were done with the assistance of Claude, but also received extensive human edits and rework.

- A big thanks goes to the folks on the [68kMLA](https://68kmla.org/), [Tinker different](https://tinkerdifferent.com/), and [MacRumors](https://forums.macrumors.com/) forums, whose posts on iBook modding helped me throughout the whole process and encouraged me to keep working at this project over the years.
- The people on [LiveJournal](https://ibookmod.livejournal.com/), who helped develop the original FireWire iBook XGA mod many years ago.
- [flashrom](https://www.flashrom.org/), in particular, joevt's build for Mac OS X Tiger, which I used to dump the stock iBook ROM.
- [Capstone](https://www.capstone-engine.org/), for disassembling the PowerPC driver code
- [joevt](https://github.com/joevt), for explaining how the FCode images are organized, and for [OpenBIOSStuff](https://github.com/joevt/OpenBIOSStuff), which converts Mac ROM FCode to readable Forth.

## License

The code and docs here are [MIT](LICENSE). Apple's firmware, updater and drivers (including the parts in the release files) belong to Apple and aren't covered. No warranty: flash at your own risk.
