# Developing

How to build and verify the firmware, how it's put together, how to test driver changes without a flash per experiment, and what's still open. The background for all of this is in [WRITEUP.md](WRITEUP.md).

## Setup

- **Python 3** (3.9 or later). The tools use only the standard library. `tools/ppcdis.py` (disassembly) also needs [capstone](https://www.capstone-engine.org/) (`brew install capstone` or `pip install capstone`).
- Run every script as `python3 -I tools/<script>.py` from the repository root. `-I` keeps Python from importing stray modules from the current directory, which matters when you're working next to downloaded Apple files.
- **Apple's input files** go in the git-ignored `input/` folder:

| File | Needed for | SHA-1 |
|---|---|---|
| `iBook_FWUpdate_4.1.7.smi.bin` (Apple *iBook Firmware Update 4.1.7*, MacBinary) | everything | `a3c3ab825a778cca322a93d3887d844cfcb37143` |
| `ATIDriver` (Tiger: `/System/Library/Extensions/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver`) | driver variants only | `0520da2d6a857f80f3a67640206e603d196c5125` (10.4.11) |

Instead of the updater, the ROM tools also accept a 1 MB dump of a clamshell running 4.1.7f4 (`tools/base_rom.py` checks it). The boot block, recovery image and main image are identical either way.

## Build and verify

```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin --diskdrv
```

It runs, in order:

| Step | Script | Output |
|---|---|---|
| Rebuild Apple's stock ROM from the updater's payload | `base_rom.py` | `out/stock_4.1.7f4.bin` |
| Patch it | `build_xga_rom.py` | `out/clamshell_xga.bin` + `_build.log` (every byte edit), and its main image alone as `out/clamshell_xga_v1.0_main.bin` |
| Independent check | `verify_xga_rom.py` | prints `RESULT: ALL CHECKS PASSED` |
| Package (main image only, 4.1.7f5) | `build_updater.py … safe patched 000417F5` | `out/xga_package/` |
| Package Apple's stock 4.1.7 as a reinstall | `build_updater.py … full patched` | `out/restore_stock_4.1.7/` |
| Emulate the flash | `predict_full_update.py` | `out/xga_package/expected_rom.bin` |
| (`--diskdrv`) test ROM | `build_xga_rom.py … --old-ndrv-date` | `out/clamshell_xga_diskdrv.bin` |

Finally it compares every output with [`SHA1SUMS`](../SHA1SUMS). The build is deterministic. **If you change the firmware on purpose, regenerate `SHA1SUMS` and say why in the commit.**

To package a test ROM (for example the disk-driver build), run the packaging step yourself:

```bash
python3 -I tools/build_updater.py input/iBook_FWUpdate_4.1.7.smi.bin input/iBook_FWUpdate_4.1.7.smi.bin out/clamshell_xga_diskdrv.bin out/diskdrv_package safe patched 000417F5
```

## How the code is organised

| Module | Role |
|---|---|
| `romlib.py` | ROM layout and Adler-32 regions, LZSS (decoder plus an optimal encoder), ndrv blob extraction from the FCode, PEF and pidata (decode, exact-size encode, in-place repack), EDID helpers |
| `base_rom.py` | Stock 4.1.7f4 ROM from Apple's updater, or a checked dump |
| `build_xga_rom.py` | Every firmware change. `patch_fcode()` (Open Firmware display FCode) and `patch_ndrv()` (Mac OS driver) |
| `verify_xga_rom.py` | Re-derives everything with *independent* code: the ROM's own Adler-32 and LZSS re-implemented from the boot block, diff confinement, FCode re-detokenized, PEF re-parsed, EDIDs re-validated |
| `build_updater.py`, `macpkg.py` | Unpack Apple's updater (MacBinary → NDIF/ADC → HFS), patch the Forth flasher and the app, repack (MacBinary files plus a raw HFS image) |
| `predict_full_update.py` | Emulates the updater's Forth (`build-image`, `update-firmware`) against a ROM to predict the chip afterwards |
| `check_dump.py` | Identifies a dump's contents by region hash |
| `make_flash_image.py` | Merges the XGA main image into a dump, for external programmers |
| `make_b32_bundle.py` | Puts the ROM's driver into Tiger's `ATIDriver` for testing from disk. Its `fix_regbase()` is also used by the ROM build |
| `patch_osx_atidriver.py` | Applies the panel changes to Tiger's own 1.0b58 driver, by change group |
| `detok.py`, `ppcdis.py` | FCode detokenizer, PowerPC disassembler |
| `kdp_client.py` | Read-only PPC Kernel Debugging Protocol client. Written for this project but never got a session: Command+Power never entered the debugger on this machine |

### Rules every change follows

- **Same size, in place.** The Open Firmware image is a compiled Forth dictionary with absolute pointers, and the ndrv PEF container sits in fixed FCode chunks. Neither may change length. The LZSS stream must come out no longer than the original (the encoder is optimal, so it does).
- **Assert the old bytes.** Every edit goes through `put()` (or equivalent) with the expected original value, so a wrong offset or a different base fails loudly instead of corrupting.
- **Log it.** `_build.log` lists every edit with its offset and old/new values.
- **Teach the verifier.** If you change something new, extend `verify_xga_rom.py` so the change is expected and nothing else moved.
- **Flash only the main image** (`safe` packages). The recovery image is everyone's way back.

### Offset conventions

- **ROM offsets:** absolute within the 1 MB flash.
- **FCode offsets:** within the *decompressed* Open Firmware image (the FCode header is at `0x63840`).
- **ndrv data offsets:** within the *unpacked* pidata data section.
- **ndrv code offsets:** within the code section, which starts at PEF container `+0x5C0`. In a Mac OS X backtrace the kext address is the container start.

## Testing driver changes without reflashing

Every firmware experiment used to mean a flash. Two tricks made it a file copy instead:

1. **A ROM whose driver Mac OS X rejects.** `--old-ndrv-date` keeps Apple's bogus 1904 PEF date in the ROM driver. Mac OS X then logs `ROM ndrv … too old` and uses whatever `ATIDriver` is on disk. Mac OS 9 and Open Firmware still get the full XGA firmware. Flash this once (`out/clamshell_xga_diskdrv.bin`, packaged as above).
2. **Driver variants on disk.** Install a patched `ATIDriver` from single-user mode (`sh /xga.sh drv X`) and boot normally. The stock recovery ROM (Command+Power to the long tone) works too: its own driver is also "too old".

### Driver variants

Build into `out/variants/` (the names match `ibook/xga.sh drv X`, which expects `/XGADRV/DRV_X.BIN` on the iBook):

```bash
mkdir -p out/variants
```
```bash
python3 -I tools/patch_osx_atidriver.py input/ATIDriver out/variants/DRV_F.BIN --keep-name --skip=ctrl
```
```bash
python3 -I tools/make_b32_bundle.py out/clamshell_xga.bin input/ATIDriver out/variants/DRV_N.BIN
```

`make_b32_bundle.py` copies the driver out of whichever ROM build you give it. The v1.0 ROM already has the register-base fix; `--fix-regbase` applies it to an older ROM's driver, and `--disable-control=` stubs out Control calls. Variant hashes (MD5, as `xga.sh` prints them): A `e5cf6d9a…`, F `0a444582…`, N `1128fefb…`.

Change groups for `--only=` / `--skip=`:
- `geom`: mode ID, width, height, timing ID;
- `clock`: 40 → 65 MHz;
- `ctrl`: panel-control word `0x00830274` → `0x00030274`;
- `edid`: built-in EDID → 1024×768;
- `lists`: P1 mode lists.

| Var | Build | Result on the test machine |
|---|---|---|
| A | Apple's original (`input/ATIDriver` as is) | boots 800×600 |
| B | `patch_osx_atidriver.py --keep-name` (all groups) | hangs |
| C | `--keep-name --only=ctrl` | boots 800×600 |
| D / E | `--only=edid` / `--only=lists` | not tested |
| **F** | `--keep-name --skip=ctrl` | **boots 1024×768**: the Tiger-only alternative to the ROM fix |
| G / H / I | `--skip=clock` / `--skip=edid` / `--skip=lists` | not tested |
| J | `--only=geom,clock` | boots 800×600 (1024×768 not offered) |
| K | `make_b32_bundle.py` from a fix 9 ROM (without the register-base fix) | panics (the bug fix 10 fixed) |
| L / M | K with `--disable-control=…` | superseded by the panic log |
| **N** | `make_b32_bundle.py` from the v1.0 ROM (or a fix 9 ROM with `--fix-regbase`) | **boots 1024×768**: the ROM driver from disk, identical to fix 10's |

## On the iBook

- **`ibook/xga.sh`**: copy it to `/xga.sh` on the Mac OS X disk; most modes run in single-user mode (Command-S). The `usage` line lists them all:
  - `cap` / `done`: log `dmesg`, `kextstat`, `ps` and part of `ioreg` every second through a boot, and save it after a freeze;
  - `drv X`: install variant X from `/XGADRV`;
  - `accel` / `noaccel`, `net` / `nonet`: toggle `ATIRagePro.kext` and the Ethernet driver;
  - `debug` / `nodebug`: verbose boot and NMI debugger boot-args;
  - `ttys`: undo the text-console test.
- **`ibook/xga_check.sh`**: a read-only health check under normal Mac OS X. It reports which display driver is in use, the VRAM mapping, the resolution, whether acceleration is active, test leftovers and panics. Run it over SSH: `ssh ibook 'sh -s' < ibook/xga_check.sh` ([SSH_TO_OLD_MACS.md](SSH_TO_OLD_MACS.md)).
- **`tools/gputest/gputest.c`**: OpenGL renderer list and a short full-screen draw test, built on the iBook.
- **`tools/os9pack/mksit.py`**: packs a folder into an uncompressed StuffIt archive with resource forks intact, for moving Mac software across.

Useful facts about this machine under Tiger:
- **Single-user mode has no `kextd`:** no graphics stack, no USB storage and no network interface. Graphics problems only show up once multi-user startup begins.
- **Panics often look like power-offs or freezes,** because the panic dialog is drawn as a black rectangle. Read `/Library/Logs/panic.log` after the next good boot. That's how the fix 10 bug was found.
- **The PMU clock resets whenever power is lost,** so log dates often read 1969.

## Open problems

1. **Mac OS X sleep/wake.** Sleep works, but on wake the machine ends up off. Seen with fix 10 and the stock disk driver, with Tiger 1.0b58 variant F, and with the ROM driver from disk (N). No panic is logged, and Tiger logs nothing about sleep. The decisive next test:
   - Boot the **stock recovery ROM** (Command+Power to the long tone; stock 800×600 driver) with the stock disk driver, and try sleep.
   - **If it wakes**, the XGA changes break wake. Repeat with variant F on disk to separate the driver tables from the main ROM image. Then look at the driver's power path: Control `cscSetPowerState` (csCode 25, b32 code `0xAE78`), the `TheDriverPowerCapabilities` export, and the LVDS/panel-control power sequencing.
   - **If it doesn't wake**, it's the machine or Mac OS X with this 4.1.7 boot block. One lead is the sys-config differences between 3.1.2 and 4.1.7 (the HID0 init word `0xC010C084` → 0, and two RAM bytes).
   - Mac OS 9 sleep/wake worked on earlier XGA builds.
2. **Mac OS 9 on v1.0.** Recheck 1024×768, colours, acceleration and sleep. Both Mac OS X fixes also change the driver Mac OS 9 runs.
3. **Panther and Leopard.** Check that the ROM driver still wins over their `ATIDriver` (it should, at version 9.9.9 with a 2026 date) and that nothing else in those releases trips over the 1.0b32 code.
4. **Instant power-off after a crashed boot** (Apple logo, black rectangle, off; cured by PRAM reset). It hasn't recurred since the startup panics were fixed. If it does, dump the ROM from Mac OS 9 *before* resetting PRAM and look for `aapl,panic-info` in NVRAM.
5. **Hardware documentation.** The harness pinout and photos are still missing from [HARDWARE.md](HARDWARE.md).
