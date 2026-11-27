# Handoff: iBook clamshell XGA project

*Updated 2026-11-27. **For resuming in a new chat, start with [CONTEXT_DUMP.md](CONTEXT_DUMP.md).** The full story and the technical reference are in [docs/WRITEUP.md](docs/WRITEUP.md).*

> **Latest result:** fix 8 is flashed, Tiger's original ATIDriver restored, PRAM reset. Mac OS X **still powers off** at login. Next diagnostic: see CONTEXT_DUMP.md §0 and §6.

## Where things stand

| Area | Status |
|---|---|
| Panel / wiring | Samsung **LTN121X1-L02** with a **new shielded LVDS harness**. The earlier noise was the old harness. |
| **Mac OS 9** | ✅ **Works:** 1024×768, millions of colours, acceleration (Bugdom runs). |
| **Mac OS X 10.4 Tiger** | ❌ Not yet, but the **cause is now known**. The kernel log says `ROM ndrv for ATY,RageMXGA is too old (0x000146c7)`: OS X rejects the ROM driver by its PEF `dateTimeStamp` and falls back to the boot framebuffer (1024×768, 8-bit). Fix 7 is built. |
| Panther / Leopard | Untested. The goal is a ROM-only fix that covers them. |

### What is on the iBook's chip right now

It was flashed with the old "fix 4" package (weak imports); that build is no longer in `out/`, and its main image is fix 6 in the writeup.

| Region | Contents |
|---|---|
| Boot block | Apple **4.1.7f4**, from the full 4.1.7 update |
| Sys-config | Apple `P1` variant; the iBook's own MAC address kept |
| Recovery image (`0x8000`) | **Stock Apple 4.1.7f4**, 800×600 driver. This is the safety net. |
| Main image (`0x80000`) | XGA build: device renamed to `ATY,RageMXGA`, PLL `0x2A` flag at its 12.1" value, imports marked weak. **No** PEF timestamp fix yet. |

No dump of the chip has been taken since the full update; a fresh joevt dump would confirm its contents.

**Also:** `ATIRagePro.kext` was copied back with the wrong ownership (OS X shows "installed improperly"). Fix it with `sudo chown -R root:wheel /System/Library/Extensions/ATIRagePro.kext && sudo chmod -R go-w /System/Library/Extensions/ATIRagePro.kext && sudo touch /System/Library/Extensions`, then reboot. It's only the accelerator, so it can't be the cause of the 256-colour fallback.

## Next step: flash fix 8 and test Mac OS X

**What fix 7 showed:** with the 2026 timestamp the ROM driver loaded, but Mac OS X then **powered off** at "Login Window Application Started". It did the same with the patched 1.0b58 bundle, and even in Safe Mode.

**Cause:** the `ATY,RageMXGA` rename. Mac OS X's IOGraphics keys a Mach64 VRAM quirk on the device name. With the stock name it logged `vram [91800000:00400000]` (the real 4 MB). Renamed, it logged `vram [91000000:01000000]` (the whole 16 MB window, which overlaps the register block at `+0x7FFC00`).

**Package:** `out/xga_fix6_main_only/`, version 4.1.7f5, main image only. It restores the stock name `ATY,RageM_Lp` and keeps the 2026 timestamp, so the ROM driver should be *newer* than any AppleNDRV copy. Version 9.9.9, weak imports and all panel changes are kept.

**Before flashing:** in single-user mode, restore Tiger's original driver: `cp -p /ATIDriver.original /System/Library/Extensions/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver`.

**Procedure** (Mac OS 9.1–9.2.2, internal disk, AC power):
1. (No cleanup needed: on this machine no *iBook Firmware Updater Alias* or *iBook Firmware* leftovers have ever remained after a flash.)
2. Decode the two `.bin` files from `out/xga_fix6_main_only/` into one folder, or mount the `.img`. Run *iBook Firmware Updater*.
3. Start up holding **Command + Power** until the long tone. The progress bar runs, then the iBook restarts by itself.
4. The relaunched app says "firmware was not updated". That's **expected**, because the boot block still reports 4.1.7f4. Click **Cancel**. There are no leftovers to remove.
5. Reset PRAM once.

### What to check

1. **OS 9:** still perfect, as expected.
2. **OS X:**
   - Does it boot **without** a PRAM reset?
   - Is it colour at 1024×768?
   - Is 1024×768 in Displays?
   - Does brightness work?
3. **Check the kernel log:** `grep -iE 'ndrv|IONDRV|RageM' /var/log/system.log | tail`. There should be no "too old" line, and `vram [91800000:00400000]`.
4. **If OS X is still wrong:** run `ioreg -l -w0 > ~/Desktop/ioreg_fix5.txt` and look at the `ATY,RageMXGA` node:
   - **`driver,AAPL,MacOS,PowerPC` present with version `09998000`, plus `ATY,Panel` and `VCK1,VCK2`:** the ROM driver loaded. Debug from there: modes, colour, brightness.
   - **Apple's 1.0b58 loaded instead (`0100603a`, 800×600):** Mac OS X still prefers its disk driver. Install the stock-name Tiger patch below.

### Fallback for Tiger only

`out/osx_driver/ATIDriver` (MD5 `4d01ce8490cd4af9990c069ff843ac2b`): Tiger's 1.0b58 driver with the same panel, EDID and mode-list changes. It **keeps the stock name** `ATY,RageM_Lp`, built with `--keep-name`. Install it as `/System/Library/Extensions/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver`, back up the original first, `sudo touch /System/Library/Extensions`, then reboot. **Not tested.** Don't combine it with the fix-6 test.

## Open questions

- **Why OS X needs a PRAM reset to boot.** The working theory is that OS 9 saves the 1024×768 mode in NVRAM (`ADMS`) and OS X's old 800×600-only driver chokes on it. This should vanish once OS X uses the XGA driver.
- **Panther and Leopard `ATIDriver.bundle`s** haven't been seen. The rename assumes they also name the driver `ATY,RageM_Lp`. All 49 drivers in Tiger's bundle match by name.
- **PLL register `0x2A` bit 7** (record `+0x58`) is at the 12.1" value. Whether it matters at all is unknown, since the noise turned out to be wiring.
- **640×480** was dropped from the 12.1" mode lists, which can't grow. Scaled **800×600** quality is unverified.
- **OS 9 ATI acceleration** works with the renamed device. Whether **OS X's ATIRagePro.kext** works with the ROM driver is unknown.
- **The `out/full_4.1.7_xga` package** is for upgrading a **3.1.2** machine in one step. It has been rebuilt with the current XGA image but not re-tested since its first use.

## Safety rules that have worked

- **Only flash the main image** (safe mode). The boot block and the stock 4.1.7 recovery image stay untouched. Command+Power to the long tone always boots the recovery image.
- **Use AC power and a charged battery**, and don't interrupt a flash.
- **Take a joevt dump before and after any flash.** Compare against the `expected_rom_*.bin` predictions.
- **Full restore:** `out/restore_stock_4.1.7/` (Apple's untouched 4.1.7 firmware plus the patched app, which accepts a same-version reinstall).
- **Last resort:** an external programmer, with the **pristine** `private/ibook_3.1.2f4_before_flash.bin` (not the sanitized copy) or a 4.1.7 image.

## Rebuilding everything

Run from the project root. Python 3 must be run with `-I`; capstone (Homebrew) is needed only for disassembly.

```bash
python3 -I tools/build_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin
```
```bash
python3 -I tools/verify_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin
```
```bash
python3 -I tools/build_updater.py iBook_FWUpdate_4.1.7.smi.bin original/clamshellmacrom.hex out/clamshell_xga.bin out/xga_fix6_main_only safe patched 000417F5
```
```bash
python3 -I tools/build_updater.py iBook_FWUpdate_4.1.7.smi.bin original/clamshellmacrom.hex out/clamshell_xga.bin out/full_4.1.7_xga full stock
```
```bash
python3 -I tools/predict_full_update.py "out/full_4.1.7_xga/iBook Firmware.bin" original/ibook_after_safe_flash.bin out/full_4.1.7_xga/expected_rom_after_update.bin
```
```bash
python3 -I tools/build_updater.py iBook_FWUpdate_4.1.7.smi.bin original/clamshellmacrom.hex original/clamshellmacrom.hex out/restore_stock_4.1.7 full patched
```
```bash
python3 -I tools/predict_full_update.py "out/xga_fix6_main_only/iBook Firmware.bin" out/full_4.1.7_xga/expected_rom_after_update.bin out/xga_fix6_main_only/expected_rom_after_fix6.bin
```
```bash
python3 -I tools/patch_osx_atidriver.py "osx commands results/ATIDriver" out/osx_driver/ATIDriver --keep-name
```

**Version bumps:** each main-only re-flash on a machine whose boot block says 4.1.7f4 can reuse `000417F5`. Use a higher value (e.g. `000417F6`) only if the boot block itself is ever changed.

## Working notes for whoever continues

- **Files you send:** this app can't read `~/Downloads` (macOS privacy). Put files in the project folder or on an external drive.
- **Untrusted downloads:** keep them in their own directory and run Python with `-I`.
- **Edit offsets:**
  - FCode offsets are in **decompressed OF-image** coordinates (base `0x63840`).
  - ndrv offsets are in **unpacked data-section** coordinates.
  - All edits assert the old bytes first.
- **Exact-size repacking:** `romlib.repack_pidata()` patches literal and op-3/op-4 custom bytes in place, and re-encodes anything else to its exact original packed length. The OF image and the PEF container must never change size.

## Checksums (SHA-1)

The ROM dumps in `original/` are **sanitized**:
- The Ethernet MAC at `0x3F81–0x3F87` is zeroed. It lies outside every checksummed region.
- The serial-number strings in NVRAM are replaced with `X`.

The pristine dumps, raw logs and photo are kept locally in `private/`, which is **git-ignored**. Never flash a sanitized dump back: its NVRAM partition checksums no longer match.

| File | SHA-1 |
|---|---|
| `original/clamshellmacrom.hex` (4.1.7f4 donor, MAC masked) | `b93e79e1a56e694fee9c8516781436c829d56a40` |
| `original/ibook_3.1.2f4_before_flash.bin` (sanitized) | `b327daab23e795c5b44467b7fb54efd7bc6ab301` |
| `original/ibook_after_safe_flash.bin` (sanitized) | `3137e60a13e1fac7bc0e67c1da8fe1f68dfe07ba` |
| `iBook_FWUpdate_4.1.7.smi.bin` | `a3c3ab825a778cca322a93d3887d844cfcb37143` |
| `out/clamshell_xga.bin` (current, incl. fix 8) | `3775ba22c44222834ce8e59f415d3412fe996edf` |
| `out/xga_fix6_main_only/iBook Firmware.bin` (what gets flashed) | `f2583b4d9a5815a39388fed1eabff19a83e0e9e6` |
| `out/xga_fix6_main_only/expected_rom_after_fix6.bin` | `b41f5eef31ba80ad49c9c3ef4a39fa65e1393c29` |
| `osx commands results/ATIDriver` (Tiger, original) | `0520da2d6a857f80f3a67640206e603d196c5125` |
| `out/osx_driver/ATIDriver` (patched, stock name) | `3c00cdf7555be541784c0b2920d7889bfc512746` |
