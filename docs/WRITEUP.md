# iBook G3 clamshell → XGA (1024×768): project writeup

*Status as of 2026-11-27. Mac OS 9 works at 1024×768 in millions of colours, with QuickDraw 3D/RAVE acceleration (Bugdom runs). Mac OS X is the open item: its root cause is found (§4.10) and the fix is built. See [HANDOFF.md](../HANDOFF.md) for current state and next steps.*

---

## 1. Goal and hardware

- **Machine:** original iBook G3 clamshell (`PowerBook2,1`, Apple codename **P1**), ATI Rage Mobility-L with 4 MB, device ID `1002:4C4E`, device-tree name `ATY,RageM_Lp`.
- **Goal:** replace the stock 12.1" 800×600 panel with an XGA panel and make the firmware and both operating systems drive it natively.
- **New panel:** **Samsung LTN121X1-L02**, 12.1" 1024×768. Single-channel 18-bit LVDS, 65 MHz typical, 1344×806 total timing.
- **Operating systems:** Mac OS 9.x, Mac OS X 10.4.11 Tiger (Darwin 8.11.0). Panther and Leopard (after a planned G4 upgrade) are wanted too.

The starting brief ([ibook_g3_clamshell_xga_resolution_upgrade_handoff.md](../ibook_g3_clamshell_xga_resolution_upgrade_handoff.md)) proposed diffing the clamshell ROM against a "Snow" iBook ROM, searching for `03 20 02 58`-style tables, and flashing with flashrom. Nearly all of that turned out not to apply (§3).

---

## 2. How the NewWorld BootROM is built

Everything below was reverse-engineered from the dumps and verified against them. The tools in `tools/` implement it.

### 2.1 Flash layout (1 MB at `0xFFF00000`)

| Range | Contents |
|---|---|
| `0x00000–0x03F00` | **Boot block**: PowerPC reset/hwinit code, image selection, Adler-32 routine (`0x50C`), LZSS loader (`0x82D0`) |
| `0x03F00–0x03F80` | **Sys-config** (signature `C99C`): product ID, build version, clocks, RAM config (see `Configblk_2.5.15-1.pdf`) |
| `0x03F80–0x04000` | Test data / **Ethernet MAC address** |
| `0x04000–0x08000` | **NVRAM** |
| `0x08000–0x80000` | **Image A = "recovery" image** |
| `0x80000–0x100000` | **Image B = "main" (boot) image**, plus the startup-chime sound |

**Integrity:** four Adler-32 checksums, described by a table at ROM+`0x28`. Each entry is a `(start, length)` pair, and the checksum lives in the last 4 bytes of its region.

| Region | Covered | Checksum at |
|---|---|---|
| boot block | `0x0`+`0x3F00` | `0x3EFC` |
| image A | `0x8000`+`0x78000` | `0x7FFFC` |
| image B | `0x80000`+`0x80000` | `0xFFFFC` |
| sys-config | `0x3F00`+`0x80` | `0x3F7C` |

**Image selection** (boot block `0x21C–0x274`, identical in 3.1.2 and 4.1.7):
- **Normal power-on:** boot the main image (B) if its Adler-32 is valid, else the recovery image (A).
- **Command+Power held to the long tone ("programmer mode"):** boot the recovery image first. This mode also unlocks flash writes.

**Image header** (at image base): `+0x20/+0x24` = (offset | 1 = compressed, length) of the LZSS Open Firmware image. `+0x48/+0x4C` = startup-chime pointer and size; image A's chime pointer points into image B. The boot loader reads only `+0x20…+0x44`.

### 2.2 Open Firmware image

- **Compression:** Okumura LZSS. 4096-byte ring buffer, **zero-filled**, start position `0xFEE`, flag byte LSB-first (1 = literal), 12-bit position / 4-bit length (+3).
- **Size:** 4.1.7f4 decompresses to `0x9F8F0` bytes. It is a compiled Forth dictionary with absolute pointers, so **it must keep its exact size and layout**. Every patch is an in-place, same-length edit.
- **ATI display FCode** (`ATY,RageM_Lp`, FCode 1.69): at image offset `0x63840` (start1 header, length `0x1D61`, 16-bit checksum). It sets up the panel at boot for the startup screen, the OF console and early OS X boot.
- **Mac OS display driver (ndrv)** `RageMobility_L 1.0b32`: a PEF container (`0x136D0` bytes) right after the FCode, stored as FCode `b(") <252 bytes> encode-bytes encode+` chunks that build the `driver,AAPL,MacOS,PowerPC` property.
  - **Code** section: raw.
  - **Data** section: PEF *pattern-initialized data* (pidata) with opcodes 0 (zero run), 1 (literal), 2 (repeat), 3 (interleave repeat/literal) and 4 (interleave zero/literal).
  - **Loader** section: imports and relocations.

### 2.3 How the ndrv chooses the panel and modes

Found by disassembling the ndrv (capstone).

1. **Panel sensing.**
   - `0xE840` reads the panel-ID lines and returns a raw code.
   - `0xE8CC` maps it through the table at data+`0x2646` (`0000 0114 0221 0335 040A 051E 062B 073F 073A`) to **key 0–8**. Unknown codes, and key 7, fall back to key 4 (Samsung 12.1").
2. **Panel record.** `0x933C`/`0x9B48` select record `key` from the table at data+`0x1EB4` (12 records × `0x5C` bytes):

   | Offset | Field |
   |---|---|
   | `+0x00` | name |
   | `+0x32` | key |
   | `+0x34` | mode ID |
   | `+0x38` / `+0x3C` | width / height |
   | `+0x40` | pixel clock (10 kHz units) |
   | `+0x44` | LVDS-PLL-reset flag |
   | `+0x48` | panel-control word (LCD index 0) |
   | `+0x4C` | `LCD_GEN_CNTL` base |
   | `+0x50` | timing ID |
   | `+0x54` | built-in EDID pointer |
   | `+0x58` | flag that sets PLL register `0x2A` bit 7 |

   Keys 0–2 are Apple 14.1" XGA panels, 3–6 and 8 are 12.1" SVGA panels, 7 is `Apple_2`, and `0x10–0x12` are XGA/SXGA/UXGA.
3. **EDID.** The DDC status call (`0x7EBC`) returns the record's built-in ROM EDID when the pointer is set, rather than reading the panel over I²C.
4. **Mode validity (P1-specific).** `GetModeTiming` (`0x7A7C` → `0x5AC8`):
   - It looks up `(key<<8)|0xFF` in a 28-entry ID table at data+`0xE18` and uses the **per-panel mode list** with the same index (lists start at data+`0xE54`; each is a header, a count, then `(modeID, flags)` pairs).
   - The 12.1" lists offered only 640×480 and 800×600 (default). This is what limited the OS to 800×600 even after the panel records were XGA.
5. **Mode list / timings.** `GetNextResolution` walks the timing table at data+`0x778` (36-byte entries). `0xD070` checks only VRAM and memory bandwidth (1024×768 at 65 MHz allows 16- and 32-bit on this board).
6. **Register access.** LCD registers go through `LCD_INDEX` (`0xA4`) / `LCD_DATA` (`0xA8`); PLL registers through `0x91` / `0x92`. The FCode uses the same map.
7. **Driver choice by the OS.**
   - **Mac OS 9** takes the highest-versioned driver whose `nameInfoStr` matches the device name.
   - **Mac OS X** loads drivers from `/System/Library/Extensions/AppleNDRV/ATIDriver.bundle`: 49 concatenated PEF ndrvs, matched by name. For a matching name it **replaces the ROM driver regardless of version**.

### 2.4 Apple's firmware updater

From `iBook_FWUpdate_4.1.7.smi.bin`: MacBinary → self-mounting NDIF (ADC-compressed) → HFS volume.

- **`iBook Firmware Updater` (OS 9 app).**
  1. Validates the firmware file: the second line must read `\ 000417F4 20010320`.
  2. Compares the file version with the current ROM version, read from the **boot block** version word. Equal means "up-to-date". The check is at code `0x7614`; the compare function is `CompareWithCurrentVersion` at `0x66E0`.
  3. Copies the file into the System Folder, points `boot-device` at it, and installs a Startup Items alias for a post-flash check.
- **`iBook Firmware` (type `fw99`).** A **plain-text Open Firmware Forth flasher** followed by a binary payload:
  - **Header:** file size, build version and date, and 6 sections (boot block, recovery, main, sys-config, test data, NVRAM).
  - **Checks:** whole-file Adler-32 (last 4 bytes), per-section Adler-32, platform word, AC power, and flash-allowed (programmer mode). It does **not** check the image-header `+0x50` bytes.
  - **`update-firmware`** flashes main, boot block, NVRAM, then recovery, in that order. The boot block section includes sys-config, rebuilt from a per-model table: `P1` is selected for this machine. MAC and NVRAM are copied from the current chip.
  - Its payload is byte-identical to the 4.1.7f4 donor dump.

---

## 3. What the brief got wrong

| Brief | Reality |
|---|---|
| Search the raw ROM for `03 20 02 58` | The OF image is LZSS-compressed; nothing useful shows up raw. |
| The Snow iBook ROM is a "Rosetta Stone" | Its Rage driver is **byte-identical** and its Rage FCode is also 800×600. The Snow drives XGA with a different GPU (Mobility Radeon `ATY,RageM6p`). |
| Need an external checksum tool | The four Adler-32 regions are recomputed by our own tools, verified against the ROM's own algorithm. |
| `flashrom -p anymem` | Not a real flashrom programmer. We flashed through **Apple's own updater**, modified. |
| The clamshell has no XGA support | The driver already had XGA panel records, XGA timings and XGA mode lists (for Apple's 14.1" panels). |

---

## 4. Chronology

### 4.1 First build, from the wrong ROM

The initial dump (`original/clamshellmacrom.hex`) is **BootROM 4.1.7f4 (2001-03-20)**. The first patched image was built from it:
- FCode panel size, CRTC and clock changed for XGA.
- ndrv panel records converted to XGA.
- 12.1" EDIDs given an XGA timing.

A full verifier was written with an independent LZSS decoder and the ROM's Adler-32 re-implemented.

### 4.2 Choosing a flash method

- **flashrom:** not viable.
- **External programmer:** the safest option, kept in reserve.
- **Apple's OS 9 updater:** chosen. Two changes made it usable:
  1. **Safe mode:** three Forth lines commented out (same length) so only the main image is flashed. The boot block and recovery image are never touched, and the recovery image stays the fallback.
  2. **App patch** so a same-version update is accepted.

### 4.3 Flash 1 (safe mode) and the "wrong ROM" discovery

The flash wrote the main image exactly. joevt's ROM dumper then showed the iBook had been running **BootROM 3.1.2f4 (1999-09-14)**, so the 4.1.7 dump came from a different machine (different MAC). The chip ended up mixed: 3.1.2 boot block and recovery, 4.1.7-based XGA main.

The app's "firmware not updated" message was a **bug in the first app patch**. Making "equal" count as "newer" broke the post-flash success check. The fix was to patch the pre-flash dispatch branch at code `0x76E8` instead.

The user chose to go to 4.1.7 properly rather than rebuild on 3.1.2.

### 4.4 Flash 2: full 4.1.7 + XGA

This is Apple's genuine 3.1.2→4.1.7 update, with the XGA main image and the stock app.
- **Expected result** (emulated beforehand): boot block 4.1.7, sys-config `P1`, MAC and NVRAM kept, recovery stock 4.1.7, main XGA.
- **On the iBook:** the update reported success. But the picture was noisy everywhere, only 800×600 was offered, and OS X shut down partway through booting.
- **Also in this build:** the ndrv version was raised to **9.9.9** so it outranks disk drivers on OS 9.

### 4.5 Fix 3: panel-control word

All XGA-class records in Apple's driver use panel-control word `0x0003xxxx` (`+0x48`). The 12.1" records and the FCode use `0x00830274`.
- **Changed:** the FCode `t8a5` and the records' `+0x48` → `0x00030274`. The `+0x58` flag was also cleared (later restored).
- **Packaging:** a version bump to **4.1.7f5** was needed so the app runs on a 4.1.7f4 machine. That meant the file's version line, its header, and two app constants (`0x5F50`, `0x7614`).
- **Result:** the Option-key boot picker became clean. OS 9 still broke at the desktop.

### 4.6 Fix 4: P1 per-panel mode lists

The 12.1" mode lists (§2.3) were rewritten to offer 800×600 plus **1024×768 (default)**. 640×480 had to be dropped, because the lists can't grow.
- **Repacker:** the changed bytes sit in pidata op-4 custom runs, so it was extended to patch op-3/op-4 custom bytes in place.
- **Result:** OS 9 offered 1024×768 as default and gave the full desktop, but the picture was still noisy.

### 4.7 Fix 5: device rename (and the PLL flag restored)

- **Finding:** OS X was running `AppleNDRV/ATIDriver.bundle`'s RageM_Lp **1.0b58**, not the ROM driver. That's why it showed the old EDID, a 40 MHz clock and 640/800-only modes. Its panel tables are identical to b32's.
- **Change:** renamed the device to **`ATY,RageMXGA`** in both the FCode `device-name` and the ndrv's `nameInfoStr`, so no disk driver matches. The 12.1" `+0x58` flag was also restored.
- **Result:**
  - OS X ran with **no driver**: boot framebuffer only, so dark, greyscale, 8-bit and no brightness control.
  - The ROM driver doesn't load on OS X.
  - OS 9 still noisy.

### 4.8 The noise was the wiring

A photo of the OS X screen showed correct geometry, but speckle and horizontal streaks trailing bright edges. Since OS X was then running entirely on the firmware's own register settings, the cause had to be **LVDS signal integrity**. The hand-made harness was replaced with a **shielded, improved one**.

**Result: Mac OS 9 is perfect at 1024×768, millions of colours, with acceleration.**

### 4.9 Fix 6 (built, not yet flashed): weak imports

Apple's OS X build (1.0b58) imports the same 38 functions as b32 but marks **all of them weak**; b32's are strong. A missing strong import makes the OS X loader reject a driver. All 38 imports in the ROM ndrv's loader section are now marked weak. Combined with the rename, every OS X version should have to use the ROM driver.

**Result on the iBook:** startup behaved better (no noise or crash), but OS X still ran on the boot framebuffer at 256 colours. Weak imports were not the blocker.

**Fallback:** `out/osx_driver/ATIDriver`, a Tiger-only patch of the 1.0b58 bundle with the same panel changes and the name `ATY,RageMXGA`.

### 4.10 Fix 7 (built, not yet flashed): the real Mac OS X blocker

OS X's kernel log said:

```
ROM ndrv for ATY,RageMXGA is too old (0x000146c7)
```

It had logged the same about `ATY,RageM_Lp` on every boot since the machine had OS X. The value is the **PEF container header `dateTimeStamp`** (bytes `0x10–0x13`). Apple's ROM build of RageMobility_L has a bogus `0x000146C7`, about 23 hours after the 1904 Mac epoch. Real drivers carry real dates: Tiger's 1.0b58 has `0xBAF7BD88` (2003), and the ROM's own Rage128 ndrv has `0xB3F9AF76`.

OS X's IONDRV rejects ROM drivers it considers too old by this field. Mac OS 9 ignores it.

**Fix:** set the timestamp to `0xE72E7880` (2026-11-27). It's a 4-byte header field with no checksum, so it's an in-place edit. With the rename, no disk driver competes, so every OS X version should now load the patched ROM driver.

**Package:** `out/xga_fix5_main_only/` (since removed).

**Result:** the driver was accepted, but Mac OS X **powered off** at "Login Window Application Started". It did the same with the patched 1.0b58 bundle, and in Safe Mode.

### 4.11 Fix 8 (built, not yet flashed): undo the rename

Mac OS X's IOGraphics applies a Mach64 VRAM quirk keyed on the device name.
- **`ATY,RageM_Lp`:** the kernel logged `vram [91800000:00400000]`, the real 4 MB in the big-endian aperture.
- **`ATY,RageMXGA`:** it logged `vram [91000000:01000000]`, the whole 16 MB BAR, which includes the register block at `+0x7FFC00`.

With a live driver, the graphics system's use of that range at login is the likely cause of the power-off.

**Fix 8:** restores the stock name in the FCode and the ndrv, and relies on the 2026 PEF timestamp to make the ROM driver newer than any AppleNDRV copy.

**Package:** `out/xga_fix6_main_only/`. **Fallback:** the Tiger bundle patch, now built with `--keep-name`.


---

## 5. Final list of changes

### 5.1 Firmware, in the decompressed OF image

**ATI FCode:**

| Offset | Change |
|---|---|
| `0x63F2F`, `0x63F38` | panel native size 800×600 → 1024×768 |
| `0x63FA2…0x63FCC` | 8 CRTC literals → VESA 1024×768@60: `H_TOTAL_DISP 0x007F00A7`, `H_SYNC_STRT_WID 0x00110284`, `V_TOTAL_DISP 0x02FF0325`, `V_SYNC_STRT_WID 0x00060302` (×2) |
| `0x63FD6`, `0x63FDC` | pixel clock 40.00 → 65.00 MHz |
| `0x63FE6…0x63FF8` | mode sizes → 1024×768 |
| `0x64002` / `0x64008` / `0x6400E` | mode 0 ID `0x2A`→`0x2B`; mode 1 ID → `0xFFFF` (skipped); mode count 2→1 |
| `0x63F5C` | panel-control word `t8a5` `0x00830274` → `0x00030274` |
| `0x6552C` | `device-name` (renamed to `ATY,RageMXGA` in fix 5, **restored** to `ATY,RageM_Lp` in fix 8) |
| `0x63842` | FCode checksum recomputed |

**ndrv `RageMobility_L 1.0b32`, data-section offsets:**

| Offset | Change |
|---|---|
| `0x5A1` | `nameInfoStr` (renamed in fix 5, restored to `ATY,RageM_Lp` in fix 8) |
| `0x5C0` | version `1.0b32` → `9.9.9 final` |
| records keys 3,4,5,6,8 (`0x1EB4 + key·0x5C`) | `+0x34` `0x2A`→`0x2B`, `+0x38` 800→1024, `+0x3C` 600→768, `+0x40` 4000→6500, `+0x48` `0x00830274`→`0x00030274`, `+0x50` `0x2E`→`0x2F`. `+0x58` unchanged |
| EDIDs `0x1CB4`, `0x1D34`, `0x1DB4`, `0x1E34` | DTD → 1024×768@60 / 65 MHz; checksum made valid |
| mode lists for keys 3,4,5,6,8 | `{640:0x403, 800:0x407}` → `{800:0x403, 1024:0x407}` |
| loader section | all 38 imports weak (fix 6) |
| PEF container header `+0x10` | `dateTimeStamp` `0x000146C7` → `0xE72E7880` (fix 7; OS X "ROM ndrv too old" check) |

**Container:**
- LZSS re-compressed, still smaller than the original, so it fits.
- Image header `+0x24` length updated.
- Adler-32 checksums recomputed.
- Boot block, sys-config, MAC and chime untouched. Only the main image is flashed in safe mode.

### 5.2 Updater packages

- **App:**
  - pre-flash dispatch branch at data fork `0x7768` / code `0x76E8`;
  - version constants at code `0x5F50` / `0x7614` → `0x17F5` (4.1.7f5).
- **Firmware file:**
  - version line and header → `000417F5`;
  - main-image payload and section checksum replaced;
  - safe-mode Forth edits;
  - file Adler-32 recomputed.

### 5.3 Mac OS X bundle patch (fallback)

`tools/patch_osx_atidriver.py` makes the same record, EDID and mode-list edits to the 1.0b58 ndrv inside Tiger's `ATIDriver`, plus the name change. Only 110 bytes change, all inside that driver's data section. The file size and all PEF offsets are unchanged.

---

## 6. Mistakes and lessons

- **Verify the donor ROM came from the target machine.** The first build used a 4.1.7 dump from a different iBook. A before-flash dump of the actual chip would have caught that immediately.
- **The first app patch broke the post-flash check.** Patch where the decision is made, not the shared helper.
- **FCode `b(constant)` takes the literal *before* the token.** Misreading this briefly suggested the firmware and driver used different register maps.
- **The prediction emulator had a `pick-data` bug.** It compared the wrong field and picked "Onyx" in one scenario. Fixed by following the Forth exactly.
- **Rule out the physical layer early.** Much of the "noise" investigation (fixes 3 and 5, in part) was chasing what turned out to be the LVDS harness at 65 MHz. Whether the PLL `0x2A` flag matters at all is unknown now that the wiring is fixed.
- **Every flash was main-image-only after the 4.1.7 upgrade**, so the stock recovery image was always intact. Combined with before/after dumps, that made the iteration safe.

---

## 7. Tools

| Script | Purpose |
|---|---|
| `tools/romlib.py` | ROM layout, Adler-32, LZSS (decode and optimal encode), ndrv blob extraction, PEF and pidata (decode, exact-size encode, `repack_pidata`), EDID helpers |
| `tools/build_xga_rom.py` | Builds `out/clamshell_xga.bin` from the 4.1.7f4 dump; asserts every old byte; writes a log |
| `tools/verify_xga_rom.py` | Independent verifier (ROM-faithful Adler-32 and LZSS decoder, diff confinement, FCode and PEF checks) |
| `tools/build_updater.py` | Builds Apple-updater packages (`safe`/`full`, `patched`/`stock` app, optional version bump) |
| `tools/predict_full_update.py` | Emulates the Forth `build-image`/`update-firmware` against a dump and writes the expected ROM |
| `tools/patch_osx_atidriver.py` | Patches Mac OS X's `ATIDriver` bundle (fallback) |
| `tools/macpkg.py` | MacBinary, resource forks, NDIF/ADC, HFS reader |
| `tools/detok.py` | FCode detokenizer |
| `tools/ppcdis.py` | PowerPC disassembler (Homebrew capstone) |
