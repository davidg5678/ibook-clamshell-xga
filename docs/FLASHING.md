# Flashing the XGA firmware

This guide takes a clamshell iBook from stock firmware to the XGA BootROM, and back if you want. It assumes the XGA panel is already installed and wired (see [HARDWARE.md](HARDWARE.md)). With stock firmware the new panel is driven at 800×600 timing and may not display properly. If so, do steps 1–2 with the original panel connected.

## What you need

- **An iBook G3 clamshell.** It was tested on the original iBook (`PowerBook2,1`). Apple's 4.1.7 update covers all clamshell variants (its sys-config table has `P1`, `P1_05` and `P1_1`), but variants other than the tested one are untested.
- **Mac OS 9.1–9.2.2 booted from the internal disk.** Apple's updater only runs there.
- **The AC adapter, plugged in.** The updater refuses to run without it. Don't interrupt a flash.
- **The XGA package** (`ibook-xga-v1.0.zip` from the repository's Releases, or `out/xga_package/` if you build it): `iBook Firmware Updater` plus `iBook Firmware`, either as the disk image `iBook Firmware Update XGA.img` or as two MacBinary `.bin` files. With an external flash programmer instead, see [below](#with-an-external-flash-programmer).
- **Recommended:** a Mac OS 9 ROM dumping tool (we used joevt's), and a modern machine with Python 3 to run `tools/check_dump.py` on the dumps.

**Getting files onto Mac OS 9.** A `.img` mounts with Disk Copy. The `.bin` files are MacBinary: decode them with StuffIt Expander, and put both decoded files in the **same folder**. Transfer through anything that doesn't strip resource forks, such as a USB stick or a network share. MacBinary itself carries the forks.

## Step 1: get to BootROM 4.1.7f4

The XGA package rewrites only the main image, and it expects the **4.1.7f4 boot block**.

1. On the iBook, open **Apple System Profiler** and read the **Boot ROM** version. Alternatively, dump the ROM and run `python3 -I tools/check_dump.py dump.bin`.
2. If the version is **4.1.7f4**, go to step 2.
3. If it is older (for example 3.1.2f4, which some machines still had), first install Apple's own **iBook Firmware Update 4.1.7**, unmodified, exactly as Apple intended. Its own instructions apply: run the updater, shut down, start up holding Command + Power until the long tone. Then check again.

## Step 2: dump the ROM (recommended)

Take a ROM dump before flashing and keep it somewhere safe. It's your machine's exact firmware, including its Ethernet MAC address and NVRAM, and it's the only thing an external flash programmer could restore from if all else failed.

```bash
python3 -I tools/check_dump.py before.bin
```

You should see the boot block, recovery image and main image all reported as `Apple stock 4.1.7f4`, and every checksum `ok`.

## Step 3: flash

1. Boot Mac OS 9 from the internal disk, with AC power connected.
2. Open the XGA package and run **iBook Firmware Updater**. It checks the `iBook Firmware` file next to it, copies it into the System Folder, and asks you to shut down.
3. Shut down. Then **hold Command + Power** (the power key at the top of the keyboard) and keep holding through the chime until you hear a **long tone**. Let go.
4. A progress bar runs while the main image is written. Don't touch anything. The iBook restarts by itself.
5. Back in Mac OS 9, the updater opens again and says the firmware **was not updated**. **This is expected:** the updater reads the version from the boot block, which still says 4.1.7f4. Click **Cancel**. There's nothing to clean up afterwards.

The startup screen should now be sharp at 1024×768.

## Step 4: check

- **ROM dump (recommended):**
  ```bash
  python3 -I tools/check_dump.py after.bin
  ```
  The main image should read `XGA 1024x768 (v1.0, fix 10)`, and the boot block and recovery image should still read `Apple stock 4.1.7f4`.
- **Mac OS 9:** the Monitors control panel offers 800×600 and 1024×768 (the default), up to millions of colours.
- **Mac OS X 10.4:** the first start may need a **PRAM reset**: hold Command-Option-P-R at the chime until it chimes a second time. You don't need to change anything on disk. Tiger's own drivers stay as they are, and the ROM driver takes over. If you can reach the iBook over SSH ([SSH_TO_OLD_MACS.md](SSH_TO_OLD_MACS.md)), `ssh ibook 'sh -s' < ibook/xga_check.sh` confirms the ROM driver, the VRAM mapping, the resolution and acceleration.
- **Turn off sleep under Mac OS X** (Energy Saver → never). Waking from sleep doesn't work yet; the machine ends up off.

## If something goes wrong

- **The machine still boots, but the picture is wrong:** run the restore package (below), or reflash.
- **The main image won't boot:** hold **Command + Power until the long tone**. That boots Apple's untouched 4.1.7 **recovery image**, which the XGA package never writes. The boot ROM also falls back to the recovery image on its own if the main image's checksum is bad. From there, boot Mac OS 9 and flash again (XGA or restore).
- **Undo completely:** the package `restore_stock_4.1.7/` is Apple's genuine 4.1.7 update, with the updater app patched to accept a reinstall on a machine that already reports 4.1.7f4. Flash it exactly like step 3. It rewrites the main image, boot block and recovery image with Apple's stock 4.1.7f4. Your MAC address and NVRAM are carried over, as in any Apple update.
- **Last resort:** an external SPI/parallel flash programmer and your own `before.bin` dump.

## With an external flash programmer

If you have a programmer for the iBook's flash chip, you don't need Mac OS 9 or the updater:

1. Read the chip and keep the dump (`before.bin`). Run `python3 -I tools/check_dump.py before.bin`: the boot block must be 4.1.7f4. If it isn't, install Apple's 4.1.7 update first (step 1), or write a 4.1.7f4 image with your MAC address carried over.
2. Merge the XGA main image into **your own** dump:
   ```bash
   python3 -I tools/make_flash_image.py before.bin clamshell_xga_v1.0_main.bin xga_flash.bin
   ```
   Only `0x80000–0xFFFFF` changes. Your boot block, sys-config, MAC address, NVRAM and recovery image stay as they were. The result is exactly what the updater package would leave on the chip.
3. Write `xga_flash.bin`, then check it with `tools/check_dump.py`.

The release also has `clamshell_xga_v1.0_full.bin`, a complete 1 MB image (stock 4.1.7f4 plus the XGA main image). Its MAC address and NVRAM are blank (`0xFF`), so don't write it to a chip as is. It's there for reference and for comparing against.

## What the XGA package changes on your machine

| Region | Changed? |
|---|---|
| Main image (`0x80000–0xFFFFF`) | **Yes:** replaced with the XGA build |
| Recovery image (`0x8000–0x7FFFF`) | No: stays Apple's stock 4.1.7f4 |
| Boot block, sys-config | No |
| Ethernet MAC, NVRAM | No |
| Anything on disk | No |

How the updater was modified, and why it's safe: [WRITEUP.md §2.4](WRITEUP.md#24-updater-package) (and how Apple's updater works, §3.4).
