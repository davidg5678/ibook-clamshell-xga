# Flashing

This assumes your new panel is already in and wired up ([HARDWARE.md](HARDWARE.md)). On the stock firmware the new panel may not show a usable picture. If so, do the first couple of steps with the old panel connected.

## What you'll need

- An iBook G3 Clamshell. I've only tried an original (`PowerBook2,1`), but Apple's 4.1.7 update covers every Clamshell model, so others will probably work.
- Mac OS 9.1 to 9.2.2, started from the internal drive. Apple's updater won't run any other way.
- The power adapter plugged in. The updater won't start without it.
- `ibook-xga-v1.0.zip` from [Releases](../../../releases) (or `out/xga_package/` if you built it).
- Ideally, a way to dump the ROM (I used joevt's Mac OS X build of [flashrom](https://www.flashrom.org/)) and a modern computer with Python 3 to check the dumps. That part is optional, but it's nice to have a backup and to see that the flash did what it should.

Inside the zip, `iBook Firmware Update XGA.img` is a disk image you can mount with Disk Copy. The two `.bin` files hold the same thing in MacBinary format. If you'd rather use those, decode both with StuffIt Expander and keep them in the same folder. You only need one or the other.

## 1. Make sure you're on Boot ROM 4.1.7f4

Open Apple System Profiler and look at the Boot ROM version. If it says 4.1.7f4, carry on.

If it's anything older (mine shipped with 3.1.2f4), install Apple's regular *iBook Firmware Update 4.1.7* first, the normal way. This firmware is built on top of it.

## 2. Back up your ROM (optional, recommended)

Dump the ROM and keep the file somewhere safe. It's your iBook's exact firmware, including its Ethernet address. To see what's in it:

```bash
python3 -I tools/check_dump.py before.bin
```

On a stock 4.1.7 machine everything should say `Apple stock 4.1.7f4`.

## 3. Flash it

1. In Mac OS 9, open the package and run **iBook Firmware Updater**. It checks the firmware file and asks you to shut down.
2. Shut down. Hold **Command + Power** and keep holding through the chime until you hear a long tone, then let go.
3. A progress bar fills up while it writes the new firmware. Leave it alone; it restarts by itself.
4. Back in Mac OS 9 the updater pops up again and says the firmware **was not updated**. Ignore that and click Cancel. It's comparing version numbers in a part of the ROM that's deliberately left alone, so it always thinks nothing changed.

The startup screen should now be crisp at 1024×768.

## 4. Check it

- If you made a backup, dump the ROM again and run `check_dump.py` on it. The main image should now say `XGA 1024x768 (v1.0, fix 10)`, and the rest should still say stock 4.1.7f4.
- In Mac OS 9, the Monitors control panel should offer 1024×768 (the default) and 800×600, up to millions of colours.
- In Mac OS X there's nothing to install. If it misbehaves on the first start, reset PRAM (hold Command-Option-P-R at the chime until it chimes again). If you've got SSH set up ([SSH_TO_OLD_MACS.md](SSH_TO_OLD_MACS.md)), `ssh ibook 'sh -s' < ibook/xga_check.sh` gives you a quick report.
- **Sleep:** Mac OS 9 sleeps and wakes fine. My iBook won't wake from sleep in Mac OS X, which I think is down to my machine rather than the ROM. If yours has the same trouble, set Energy Saver to never sleep.

## If something goes wrong

The updater only replaces the main firmware image. Apple's backup ("recovery") image stays exactly as it was. So if the iBook won't start properly, hold **Command + Power until the long tone**: that boots the backup image, and from there you can get into Mac OS 9 and flash again. The iBook also falls back to the backup image by itself if the main one is damaged.

To go back to stock completely, flash `ibook-restore-stock-4.1.7.zip` the same way. It's just Apple's own 4.1.7 update, tweaked so it agrees to reinstall over itself. Your Ethernet address and settings are kept.

## Using a flash programmer instead

In theory you could skip Mac OS 9 and write the flash chip directly. I don't know anyone who has the gear for that, and I haven't done it myself, so this is just here in case someone cares to try:

1. Read the chip and save the dump. It needs to be on 4.1.7f4 (check with `check_dump.py`).
2. Drop the XGA image into your own dump:
   ```bash
   python3 -I tools/make_flash_image.py before.bin clamshell_xga_v1.0_main.bin xga_flash.bin
   ```
   This only replaces the main image. Everything else, including your Ethernet address, stays put. You end up with exactly what the updater would have written.
3. Write `xga_flash.bin` back to the chip.

`clamshell_xga_v1.0_full.bin` in the release is a complete ROM image, but its Ethernet address and settings area are blank. It's handy for comparing, but don't flash it as it is.

If you're curious how the updater was modified, it's in [the writeup](WRITEUP.md#24-updater-package).
