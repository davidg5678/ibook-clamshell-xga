# Developing

Notes for anyone who wants to build this, change it, or pick up where I left off. The background (how the ROM and the driver work) is in [WRITEUP.md](WRITEUP.md).

## Setup

You need Python 3 (3.9 or newer). The tools use nothing outside the standard library, except `tools/ppcdis.py`, the disassembler, which wants [capstone](https://www.capstone-engine.org/) (`brew install capstone` or `pip install capstone`).

Run the scripts from the repository root as `python3 -I tools/whatever.py`. The `-I` stops Python from picking up stray modules from the current folder. That's worth having when you're working next to a pile of downloaded files.

Apple's files go in `input/`, which git ignores:

- **`iBook_FWUpdate_4.1.7.smi.bin`**: Apple's *iBook Firmware Update 4.1.7*. Everything is built from this. SHA-1 `a3c3ab825a778cca322a93d3887d844cfcb37143`.
- **`ATIDriver`**: only needed for the driver experiments below. Copy it from a Tiger install, at `/System/Library/Extensions/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver` (10.4.11's has SHA-1 `0520da2d…`).

A ROM dump from a clamshell on 4.1.7f4 works in place of the updater, if that's what you have.

## Building

```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin --diskdrv
```

That does everything:
1. Rebuilds Apple's stock ROM from the updater.
2. Applies the patches (`out/clamshell_xga.bin`, plus a log of every byte it changed).
3. Runs an independent verifier.
4. Packages the updater (`out/xga_package/`) and the restore package (`out/restore_stock_4.1.7/`).
5. Builds the test ROM described below (`--diskdrv`).
6. Checks it all against [SHA1SUMS](../SHA1SUMS).

The build is deterministic. If you change the firmware on purpose, update `SHA1SUMS` and say why in the commit.

To turn any ROM build into a flashable package:

```bash
python3 -I tools/build_updater.py input/iBook_FWUpdate_4.1.7.smi.bin input/iBook_FWUpdate_4.1.7.smi.bin out/clamshell_xga_diskdrv.bin out/diskdrv_package safe patched 000417F5
```

## Where things live

- **`build_xga_rom.py`**: every firmware change. `patch_fcode()` does the startup-screen code, and `patch_ndrv()` does the Mac OS driver.
- **`romlib.py`**: the shared plumbing: ROM layout and checksums, the LZSS compression the ROM uses, the PEF driver format and its packed data, EDIDs.
- **`verify_xga_rom.py`**: checks a build using separately written code (the checksum and decompression are re-implemented straight from the ROM's own routines), and makes sure nothing changed that shouldn't have.
- **`build_updater.py`, `macpkg.py`**: unpack Apple's updater, patch it, and pack it back up.
- **`base_rom.py`**: rebuilds the stock ROM from the updater.
- **`predict_full_update.py`**: simulates the updater, to predict what ends up on the chip.
- **`check_dump.py`, `make_flash_image.py`**: look at a ROM dump; merge the XGA image into one.
- **`make_b32_bundle.py`, `patch_osx_atidriver.py`**: build test drivers for Tiger (see below).
- **`detok.py`, `ppcdis.py`**: an FCode detokenizer and a PowerPC disassembler.
- **`kdp_client.py`**: a little kernel-debugger client for PowerPC Tiger. I never actually got to use it, because this iBook wouldn't drop into the debugger.

### A few ground rules

- **Never change the size of anything.** The Open Firmware image is compiled Forth full of absolute pointers, and the driver sits in fixed-size chunks. Every edit swaps bytes for the same number of bytes.
- **Check the old bytes before you write the new ones.** Every edit goes through `put()`, which refuses if the original isn't what it expects. That way a wrong offset fails loudly instead of quietly corrupting something.
- **Tell the verifier** about anything new you change, so it still proves nothing else moved.
- **Only ever flash the main image.** The recovery image is everyone's safety net.

Offsets come in a few flavours. ROM offsets are into the 1 MB flash. FCode offsets are into the *decompressed* Open Firmware image. Driver data offsets are into the *unpacked* data section. Driver code offsets count from the start of the code section, which sits 0x5C0 bytes into the driver. In a Mac OS X backtrace, the driver's load address is where the driver starts, not the code.

## Testing without reflashing every time

Early on, every experiment meant a flash. Two tricks turned that into copying a file instead.

**A ROM whose driver Mac OS X ignores.** Build with `--old-ndrv-date` and the ROM's driver keeps Apple's original (bogus, 1904) date. Mac OS X then decides it's "too old" and loads whatever driver is on disk. Mac OS 9 and the startup screen still get the full XGA firmware. You flash that once.

**Test drivers on disk.** Then you build a modified `ATIDriver`, drop it in from single-user mode with `sh /xga.sh drv X`, and reboot. Booting the stock recovery ROM (Command + Power to the long tone) works too: its driver is also "too old".

```bash
mkdir -p out/variants
```
```bash
python3 -I tools/patch_osx_atidriver.py input/ATIDriver out/variants/DRV_F.BIN --keep-name --skip=ctrl
```
```bash
python3 -I tools/make_b32_bundle.py out/clamshell_xga.bin input/ATIDriver out/variants/DRV_N.BIN
```

`patch_osx_atidriver.py` applies my panel changes to Tiger's own driver. You can leave out groups of changes with `--skip=` or pick them with `--only=`: `geom` (resolution), `clock` (pixel clock), `ctrl` (panel-control word), `edid`, and `lists` (which resolutions are offered). `make_b32_bundle.py` copies the ROM's driver into Tiger's bundle instead, so you can test ROM driver changes from disk.

That's how the Mac OS X problems were found. Here's what I tried:

| Variant | What it is | What happened |
|---|---|---|
| A | Apple's original | 800×600, fine |
| B | all my panel changes | hung |
| C | only the panel-control word | 800×600, fine |
| F | everything *except* the panel-control word | **1024×768, works** |
| J | resolution and clock only | 800×600 (1024×768 not offered) |
| K | the ROM's driver, before the crash fix | crashed |
| N | the ROM's driver with the crash fix | **1024×768, works** (same driver as v1.0) |

The others (D, E, G, H, I, L, M) were planned but never needed.

## On the iBook

- **`ibook/xga.sh`**: a helper for single-user mode. Copy it to `/xga.sh` on the Mac OS X disk. It can log what the kernel's doing every second through a boot (`cap`, then `done` after a freeze), install a test driver (`drv X`), switch the accelerator or Ethernet driver off and on, and set debug boot flags. Run it with no arguments for the list.
- **`ibook/xga_check.sh`**: a quick health check for normal Mac OS X: which display driver is loaded, resolution, acceleration, leftovers from testing, panics. Easiest over SSH: `ssh ibook 'sh -s' < ibook/xga_check.sh`.
- **`tools/gputest/gputest.c`**: lists the OpenGL renderers and runs a short full-screen draw test. Build it on the iBook.
- **`tools/os9pack/mksit.py`**: wraps a folder up as a StuffIt archive (keeping resource forks) for moving Mac software across.

Some things worth knowing about Tiger on this machine:
- **Single-user mode doesn't load the graphics drivers** (or USB storage, or the network), so display problems only show up once normal startup gets going.
- **Kernel panics look like freezes or power-offs.** The panic message gets drawn as a plain black rectangle. Check `/Library/Logs/panic.log` after the next successful boot. That file is what cracked the Mac OS X crash.
- **The clock resets whenever power is lost**, so log dates often say 1969.

## What's left

1. **Waking from sleep under Mac OS X.** Sleep works, but on wake the iBook ends up off. That happens with the v1.0 ROM, with variant F, and with variant N. Nothing gets logged.
   - The next test is to boot the stock recovery ROM (Command + Power, long tone) with Apple's driver and try sleeping.
   - **If it wakes,** something I changed breaks it. Look at the driver's power handling (the `cscSetPowerState` control call, and its `TheDriverPowerCapabilities` export) and at how the panel gets powered back up.
   - **If it doesn't wake,** it's the machine, or Mac OS X with the 4.1.7 boot ROM. One lead: a couple of settings in the system config block differ between 3.1.2 and 4.1.7.
   - Mac OS 9 slept and woke fine on earlier builds.
2. **Mac OS 9 on v1.0.** It needs a quick recheck (resolution, colours, acceleration, sleep), since the Mac OS X fixes touched its driver too.
3. **Panther and Leopard.** Does the ROM driver still win over their own drivers? It should.
4. **Power-off after a crash.** After a crashed boot, the next Mac OS X start would sometimes show the Apple logo and a black rectangle, then switch off; a PRAM reset fixed it. It hasn't happened since the crashes were fixed. If it comes back, dump the ROM from Mac OS 9 *before* resetting PRAM, and look for saved panic info in NVRAM.
5. **Hardware docs.** The cable pinout and photos are still missing from [HARDWARE.md](HARDWARE.md).
