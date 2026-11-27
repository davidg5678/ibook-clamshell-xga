# Handoff: iBook clamshell XGA project

*Updated 2026-11-27. The full story and the technical reference are in [docs/WRITEUP.md](docs/WRITEUP.md) (§4.12–4.17 cover the Mac OS X work). [CONTEXT_DUMP.md](CONTEXT_DUMP.md) has older resume notes from before fix 10.*

> **Latest result:** fix 10 is flashed and Apple's **stock** Tiger `ATIDriver` is on disk. **Mac OS X 10.4 boots to the desktop at 1024×768 from the ROM driver alone.**

## Where things stand

| Area | Status |
|---|---|
| Panel / wiring | Samsung **LTN121X1-L02**, shielded LVDS harness. The driver senses it as `LG 12.1",LVDS` (panel key 8); harmless, all 12.1" records carry the same XGA values. |
| Open Firmware / startup | ✅ 1024×768 |
| **Mac OS 9** | ✅ 1024×768, millions, acceleration (verified on fix 8). **Recheck on fix 10**, whose driver keeps the 12.1" panel-control word and has the register-base fix. |
| **Mac OS X 10.4 Tiger** | ✅ 1024×768 from the ROM driver (fix 10). Open: sleep/wake, accelerator kext, instant power-off after crashed boots. |
| Panther / Leopard | Untested. Fix 10 is ROM-only, so it should apply if their `ATIDriver` doesn't outrank the ROM driver (the ROM driver is version 9.9.9 with a 2026 PEF date). |

### What is on the iBook now

| Region | Contents |
|---|---|
| Boot block | Apple **4.1.7f4** |
| Sys-config | Apple `P1` variant, own MAC |
| Recovery image (`0x8000`) | **Stock Apple 4.1.7f4** (800×600 driver, 1904 PEF date). Command+Power to the long tone boots it. |
| Main image (`0x80000`) | **Fix 10** (`out/xga_fix10_main_only/`, version 4.1.7f5) |
| Disk: `ATIDriver.bundle` | Apple's stock Tiger driver (variant A). Backup of the original also at `/ATIDriver.original`. |
| Disk: `ATIRagePro.kext` | **Disabled**, moved to `/System/Library/ATIRagePro.kext.off`. Re-enable with `sudo sh /xga.sh accel`. |
| Disk: `/xga.sh`, `/XGADRV/` | Test helper and driver variants (see below) |
| `/etc/ttys` | Should be stock (`noaccel`/`drv` restored it). If the console still shows a text `login:`, run `sh /xga.sh ttys`. |

## What fixed Mac OS X

1. **Panel-control word (fix 9).** Fix 3 had changed the 12.1" records' `+0x48` from `0x00830274` to Apple's XGA-class `0x00030274`. Combined with the 1024×768 mode, that value hangs Mac OS X as the driver starts. Found by bisecting Tiger 1.0b58 variants (variant F = everything but that change worked). The ROM driver keeps `0x00830274`; the FCode keeps `0x00030274`.
2. **Register base (fix 10).** The ROM's 1.0b32 got the chip's base from PCI config space (BAR0, a physical address). Mac OS X doesn't map it, so `kInitialize` panicked on its first register read (`DAR=0x917FFCE0`). Code `0x3634` now returns the logical address from `AAPL,address`, as Tiger's 1.0b58 does. Found from `/Library/Logs/panic.log`.

The earlier "power-offs" and "freezes" were kernel panics; the black rectangle on screen is the panic dialog drawn in the wrong display state.

## Next steps

1. **Mac OS 9 on fix 10:** still clean at 1024×768? Sleep/wake?
2. **Accelerator:** `sudo sh /xga.sh accel` (reboots). Does Mac OS X still boot and draw correctly?
3. **Sleep/wake in Mac OS X:** fails with both drivers (F and N). Test with the stock disk driver now installed. If it dies, check `/Library/Logs/panic.log` after the next good boot.
4. **Instant power-off at startup** (Apple logo, black rectangle, power-off; cured by PRAM reset). It has followed crashed boots. With no more startup panics it may not recur. If it does, take a joevt dump from Mac OS 9 *before* any PRAM reset and look for `aapl,panic-info` in NVRAM.
5. **Cleanup:** `sh /xga.sh nodebug` if a debug `boot-args` was ever saved; on the modern Mac, `sudo networksetup -setdhcp "USB 10/100/1000 LAN"`.

## Flashing procedure

Mac OS 9.1–9.2.2 from the internal disk, AC power:
1. Mount `iBook Firmware Update XGA.img` from the package, or decode the two `.bin` files into one folder. Run *iBook Firmware Updater*.
2. Start up holding **Command + Power** until the long tone. The progress bar runs, then the iBook restarts.
3. The relaunched app says "firmware was not updated". **Expected** (the boot block still reports 4.1.7f4). Click **Cancel**. There are never any leftovers to clean up.
4. A PRAM reset may be needed before the next Mac OS X start.

## Test tooling

- **`/xga.sh`** (source `out/ibook_scripts/xga.sh`, copy via Mac OS 9 or a USB stick in multi-user): single-user helper. `cap`/`done` log the kernel state every second through a boot; `drv X` installs a driver variant from `/XGADRV` and powers off; `accel`/`noaccel`, `net`/`nonet`, `debug`/`nodebug`, `ttys`.
- **Driver variants** (`out/osx_driver_variants/README.md`, binaries git-ignored, rebuild with the commands there): A–J are Tiger 1.0b58 with subsets of the XGA changes; K–N are the ROM's 1.0b32 placed into `ATIDriver` (N = with the register-base fix).
- **Fix 8b / 9b** (`--old-ndrv-date`): ROM builds whose driver Mac OS X rejects as "too old", so it uses whatever driver is on disk. Use them to test driver changes without flashing each time.

## Safety rules that have worked

- **Only flash the main image** (safe mode). Command+Power to the long tone always boots the stock recovery image.
- **AC power**, and don't interrupt a flash. (There is no battery in this machine.)
- **Take a joevt dump before and after a flash** and compare with the package's `expected_rom_*.bin`.
- **Full restore:** `out/restore_stock_4.1.7/`.
- **Last resort:** an external programmer with the **pristine** `private/ibook_3.1.2f4_before_flash.bin` (never the sanitized copy).

## Rebuilding

Run from the project root, Python with `-I`.

```bash
python3 -I tools/build_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin
```
```bash
python3 -I tools/verify_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin
```
```bash
python3 -I tools/build_updater.py iBook_FWUpdate_4.1.7.smi.bin original/clamshellmacrom.hex out/clamshell_xga.bin out/xga_fix10_main_only safe patched 000417F5
```
```bash
python3 -I tools/predict_full_update.py "out/xga_fix10_main_only/iBook Firmware.bin" out/full_4.1.7_xga/expected_rom_after_update.bin out/xga_fix10_main_only/expected_rom_after_fix10.bin
```
Disk-driver test ROM (fix 9b equivalent of the current build):
```bash
python3 -I tools/build_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga_fix9b_diskdrv.bin --old-ndrv-date
```
ROM driver into Tiger's bundle, with the register-base fix (variant N):
```bash
python3 -I tools/make_b32_bundle.py out/clamshell_xga.bin "osx commands results/ATIDriver" out/osx_driver_variants/XGADRV/DRV_N.BIN --fix-regbase
```

**Version bumps:** main-only re-flashes on a 4.1.7f4 boot block reuse `000417F5`.

## Working notes

- Files from the user arrive in the project folder or on the DGDRIVE stick; this app can't read `~/Downloads`. Photos, logs and dumps go in the git-ignored `private/`.
- Single-user Mac OS X has no `kextd`: no USB storage, no graphics stack, no network interface until `configd` runs.
- FCode offsets are decompressed-image coordinates (base `0x63840`); ndrv data offsets are unpacked data-section coordinates; ndrv code offsets are code-section coordinates (the code section sits at container `+0x5C0`). Every edit asserts its old bytes. The OF image and PEF container never change size.

## Checksums (SHA-1)

The dumps in `original/` are sanitized (MAC at `0x3F81–0x3F87` zeroed, NVRAM serials masked). Never flash them back.

| File | SHA-1 |
|---|---|
| `original/clamshellmacrom.hex` (4.1.7f4 donor, sanitized) | `b93e79e1a56e694fee9c8516781436c829d56a40` |
| `iBook_FWUpdate_4.1.7.smi.bin` | `a3c3ab825a778cca322a93d3887d844cfcb37143` |
| `out/clamshell_xga.bin` (**fix 10**) | `f89efc04446f6efcf193c7ceffaf77de32048861` |
| `out/xga_fix10_main_only/iBook Firmware.bin` (what gets flashed) | `acab0d8386fd7d5fd552627209e9db1631794a40` |
| `out/xga_fix10_main_only/expected_rom_after_fix10.bin` | `9400b5b1c4cea5e6d21cabdfdfebd9556bcf22cc` |
| `out/clamshell_xga_fix9b_diskdrv.bin` | `73301716b5cc65069e1fc78d30a3afbf57aba729` |
| `out/clamshell_xga_fix9.bin` / `_fix8.bin` | `5d154ab4acd7e3815d1d29f23f01b93634fa42d1` / `3775ba22c44222834ce8e59f415d3412fe996edf` |
| `osx commands results/ATIDriver` (Tiger, original) | `0520da2d6a857f80f3a67640206e603d196c5125` |
