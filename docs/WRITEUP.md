# iBook G3 clamshell → XGA (1024×768): project writeup

*This is the full story and technical reference. To flash an iBook, see [FLASHING.md](FLASHING.md); to build or change the firmware, see [DEVELOPING.md](DEVELOPING.md).*

**Result (v1.0 = fix 10):** Open Firmware, Mac OS 9 and Mac OS X 10.4 all run the panel at 1024×768 from the patched BootROM alone. Mac OS 9 has millions of colours and QuickDraw 3D/RAVE acceleration (Bugdom runs); Mac OS X has 32-bit colour and 2D acceleration (`ATIRagePro.kext`), with Apple's stock `ATIDriver` on disk. Open: Mac OS X sleep/wake (§5.17).

---

## 1. Goal and hardware

- **Machine:** original iBook G3 clamshell (`PowerBook2,1`, Apple codename **P1**), ATI Rage Mobility-L with 4 MB, device ID `1002:4C4E`, device-tree name `ATY,RageM_Lp`.
- **Goal:** replace the stock 12.1" 800×600 panel with an XGA panel and make the firmware and both operating systems drive it natively.
- **New panel:** **Samsung LTN121X1-L02**, 12.1" 1024×768. Single-channel 18-bit LVDS, 65 MHz typical, 1344×806 total timing.
- **Operating systems:** Mac OS 9.x, Mac OS X 10.4.11 Tiger (Darwin 8.11.0). Panther and Leopard (after a planned G4 upgrade) are wanted too.

The project's starting brief proposed diffing the clamshell ROM against a "Snow" iBook ROM, searching for `03 20 02 58`-style tables, and flashing with flashrom. Nearly all of that turned out not to apply (§4).

---

## 2. What the firmware changes

The released firmware (v1.0) is Apple's BootROM 4.1.7f4 with the edits below, all in the **main image**. Every edit is the same size as the bytes it replaces and is checked against them. `out/clamshell_xga_build.log` lists each one with its old and new value. How the pieces fit together is in §3; how each change was found is in §5.

### 2.1 Open Firmware display FCode

The ATI FCode (`ATY,RageM_Lp`, FCode 1.69) programs the panel at power-on. It's what drives the startup screen, the Open Firmware console and the first part of Mac OS X startup. Offsets are in the decompressed Open Firmware image.

| Offset | Value | Why |
|---|---|---|
| `0x63F2F`, `0x63F38` | panel native size 1024×768 (stock 800×600) | panel geometry |
| `0x63FA2…0x63FCC` | CRTC: `H_TOTAL_DISP 0x007F00A7`, `H_SYNC_STRT_WID 0x00110284`, `V_TOTAL_DISP 0x02FF0325`, `V_SYNC_STRT_WID 0x00060302` (×2) | VESA 1024×768 @ 60 Hz timing |
| `0x63FD6`, `0x63FDC` | pixel clock 65.00 MHz (stock 40.00) | VESA 1024×768 @ 60 Hz |
| `0x63FE6…0x63FF8` | mode sizes 1024×768 | |
| `0x64002`, `0x64008`, `0x6400E` | mode 0 ID `0x2B` (stock `0x2A`); mode 1 ID `0xFFFF` (skipped); mode count 1 | a single 1024×768 boot mode |
| `0x63F5C` | panel-control word `t8a5` = `0x00030274` (stock `0x00830274`) | the value Apple's XGA panels use; Open Firmware is fine with either |
| `0x63842` | FCode header checksum | recomputed |

### 2.2 Mac OS display driver (`RageMobility_L`)

The driver (an ndrv in a PEF container right after the FCode) is used by both Mac OS 9 and Mac OS X. Data offsets are in the unpacked data section; code offsets are in the code section, which starts at container `+0x5C0`.

**Panel records.** The driver picks one of its built-in panel records from the panel-ID lines (§3.3). Every 12.1" record (keys 3, 4, 5, 6 and 8 at data `0x1EB4 + key·0x5C`) describes the same 1024×768 panel, matching Apple's own 14.1" XGA records:

| Field | Value (stock 12.1") |
|---|---|
| `+0x34` mode ID | `0x2B` (`0x2A`) |
| `+0x38` / `+0x3C` width / height | 1024 / 768 (800 / 600) |
| `+0x40` pixel clock | 6500 = 65 MHz (4000) |
| `+0x50` timing ID | `0x2F` (`0x2E`) |
| `+0x48` panel-control word | **Apple's `0x00830274`, unchanged**: the XGA-class value `0x00030274` hangs Mac OS X once the 1024×768 mode is active (§5.13) |
| `+0x58` PLL `0x2A` flag | unchanged |

**Other data:**

| Offset | Value | Why |
|---|---|---|
| EDIDs `0x1CB4`, `0x1D34`, `0x1DB4`, `0x1E34` | detailed timing 1024×768 @ 60 Hz / 65 MHz, valid checksum | the driver hands these built-in EDIDs to the OS instead of reading the panel |
| mode lists for keys 3, 4, 5, 6, 8 | `{800×600: 0x403, 1024×768: 0x407}`; 1024×768 is the default (stock: 640×480 and 800×600) | these P1-specific lists decide which modes the OS may use. 640×480 had to go because the lists can't grow |
| `0x5C0` | version `9.9.9 final` (stock `1.0b32`) | Mac OS 9 takes the highest-versioned matching driver, so the ROM driver beats any copy on disk |
| PEF container header `+0x10` | `dateTimeStamp` `0xE72E7880` (2026-11-27; stock `0x000146C7`, 1904) | Mac OS X refuses a ROM driver it considers older than its own; with this date the ROM driver is used instead of Tiger's `ATIDriver` |
| loader section | all 38 imports weak | as in Apple's own Mac OS X build of this driver; a missing strong import would make Mac OS X reject the driver |

**Code:**

| Offset | Change | Why |
|---|---|---|
| `0x3634…0x3697` | The register-base routine returns the **logical** address from the `AAPL,address` property (entry 0 = BAR0), falling back to the PCI config read if the property is missing. Stock, it returns BAR0 straight from PCI config space. | The config-space value is a physical address. Mac OS 9 maps I/O 1:1, so it works there, but under Mac OS X the first register read faults (`kInitialize` panic, §5.14). Tiger's own build of the driver uses the same `AAPL,address` lookup. |

The device name stays Apple's `ATY,RageM_Lp`. Mac OS X's graphics code keys a VRAM-size quirk on that name, so it maps the real 4 MB (§5.11).

### 2.3 Container

- The Open Firmware image is LZSS-recompressed; the new stream is shorter than the original, so it fits. It's written to both image slots of the build, and the image header's `+0x24` length is updated.
- The Adler-32 region checksums are recomputed.
- The boot block, sys-config, MAC address, NVRAM and startup chime are untouched. The package flashes only the main image (`0x80000–0xFFFFF`), so the recovery image on the chip stays Apple's.

### 2.4 Updater package

Apple's *iBook Firmware Update 4.1.7*, modified (§3.4):
- **`iBook Firmware`** (the Forth flasher plus payload):
  - the main-image payload and its section checksum are replaced;
  - the boot-block, NVRAM and recovery flash calls are commented out (same length), so only the main image is written;
  - the version line and header say `000417F5`;
  - the whole-file Adler-32 is recomputed.
- **`iBook Firmware Updater`** (the Mac OS 9 app):
  - the pre-flash dispatch branch at code `0x76E8` treats "same version" as "go ahead";
  - the version constants at code `0x5F50` / `0x7614` are `0x17F5`.
  - The post-flash check still sees "same version" and reports "firmware was not updated". That message is expected.

### 2.5 Test builds (not part of the release)

- **`--old-ndrv-date`** keeps the driver's 1904 PEF date. Mac OS X then rejects the ROM driver and uses whatever `ATIDriver` is on disk, which allows testing drivers from disk without reflashing.
- **`tools/patch_osx_atidriver.py`** applies the panel changes to Tiger's own 1.0b58 driver inside `ATIDriver`, by change group. Its `--skip=ctrl` build ("variant F") is a working Tiger-only alternative to the firmware.
- **`tools/make_b32_bundle.py`** puts the ROM's driver into `ATIDriver` in place of 1.0b58.
- Commands and results for every variant are in [DEVELOPING.md](DEVELOPING.md#driver-variants).

---

## 3. How the NewWorld BootROM is built

Everything below was reverse-engineered from the dumps and verified against them. The tools in `tools/` implement it.

### 3.1 Flash layout (1 MB at `0xFFF00000`)

| Range | Contents |
|---|---|
| `0x00000–0x03F00` | **Boot block**: PowerPC reset/hwinit code, image selection, Adler-32 routine (`0x50C`), LZSS loader (`0x82D0`) |
| `0x03F00–0x03F80` | **Sys-config** (signature `C99C`): product ID, build version, clocks, RAM config (described in Apple's *Boot Flash System Configuration Block* spec, v2.5.15) |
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

### 3.2 Open Firmware image

- **Compression:** Okumura LZSS. 4096-byte ring buffer, **zero-filled**, start position `0xFEE`, flag byte LSB-first (1 = literal), 12-bit position / 4-bit length (+3).
- **Size:** 4.1.7f4 decompresses to `0x9F8F0` bytes. It is a compiled Forth dictionary with absolute pointers, so **it must keep its exact size and layout**. Every patch is an in-place, same-length edit.
- **ATI display FCode** (`ATY,RageM_Lp`, FCode 1.69): at image offset `0x63840` (start1 header, length `0x1D61`, 16-bit checksum). It sets up the panel at boot for the startup screen, the OF console and early OS X boot.
- **Mac OS display driver (ndrv)** `RageMobility_L 1.0b32`: a PEF container (`0x136D0` bytes) right after the FCode, stored as FCode `b(") <252 bytes> encode-bytes encode+` chunks that build the `driver,AAPL,MacOS,PowerPC` property.
  - **Code** section: raw.
  - **Data** section: PEF *pattern-initialized data* (pidata) with opcodes 0 (zero run), 1 (literal), 2 (repeat), 3 (interleave repeat/literal) and 4 (interleave zero/literal).
  - **Loader** section: imports and relocations.

### 3.3 How the ndrv chooses the panel and modes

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

### 3.4 Apple's firmware updater

From Apple's *iBook Firmware Update 4.1.7* (`iBook_FWUpdate_4.1.7.smi.bin`): MacBinary → self-mounting NDIF (ADC-compressed) → HFS volume.

- **`iBook Firmware Updater` (OS 9 app).**
  1. Validates the firmware file: the second line must read `\ 000417F4 20010320`.
  2. Compares the file version with the current ROM version, read from the **boot block** version word. Equal means "up-to-date". The check is at code `0x7614`; the compare function is `CompareWithCurrentVersion` at `0x66E0`.
  3. Copies the file into the System Folder, points `boot-device` at it, and installs a Startup Items alias for a post-flash check.
- **`iBook Firmware` (type `fw99`).** A **plain-text Open Firmware Forth flasher** followed by a binary payload:
  - **Header:** file size, build version and date, and 6 sections (boot block, recovery, main, sys-config, test data, NVRAM).
  - **Checks:** whole-file Adler-32 (last 4 bytes), per-section Adler-32, platform word, AC power, and flash-allowed (programmer mode). It does **not** check the image-header `+0x50` bytes.
  - **`update-firmware`** flashes main, boot block, NVRAM, then recovery, in that order. The boot block section includes sys-config, rebuilt from a per-model table: `P1` is selected for this machine. MAC and NVRAM are copied from the current chip.
  - Its boot block, recovery and main images are byte-identical to a clamshell running 4.1.7f4, which is why the build can start from the updater alone (`tools/base_rom.py`).

---

## 4. What the brief got wrong

| Brief | Reality |
|---|---|
| Search the raw ROM for `03 20 02 58` | The OF image is LZSS-compressed; nothing useful shows up raw. |
| The Snow iBook ROM is a "Rosetta Stone" | Its Rage driver is **byte-identical** and its Rage FCode is also 800×600. The Snow drives XGA with a different GPU (Mobility Radeon `ATY,RageM6p`). |
| Need an external checksum tool | The four Adler-32 regions are recomputed by our own tools, verified against the ROM's own algorithm. |
| `flashrom -p anymem` | Not a real flashrom programmer. We flashed through **Apple's own updater**, modified. |
| The clamshell has no XGA support | The driver already had XGA panel records, XGA timings and XGA mode lists (for Apple's 14.1" panels). |

---

## 5. Chronology

Fix numbers count firmware builds; flashes 1 and 2 were fixes 1 and 2, and fix 10 is the released v1.0. (Some early package folders were numbered differently; `tools/build_all.py` now builds only the current one.)

### 5.1 First build, from the wrong ROM

The initial dump (`clamshellmacrom.hex`) is **BootROM 4.1.7f4 (2001-03-20)**. The first patched image was built from it:
- FCode panel size, CRTC and clock changed for XGA.
- ndrv panel records converted to XGA.
- 12.1" EDIDs given an XGA timing.

A full verifier was written with an independent LZSS decoder and the ROM's Adler-32 re-implemented.

### 5.2 Choosing a flash method

- **flashrom:** not viable.
- **External programmer:** the safest option, kept in reserve.
- **Apple's OS 9 updater:** chosen. Two changes made it usable:
  1. **Safe mode:** three Forth lines commented out (same length) so only the main image is flashed. The boot block and recovery image are never touched, and the recovery image stays the fallback.
  2. **App patch** so a same-version update is accepted.

### 5.3 Flash 1 (safe mode) and the "wrong ROM" discovery

The flash wrote the main image exactly. joevt's ROM dumper then showed the iBook had been running **BootROM 3.1.2f4 (1999-09-14)**, so the 4.1.7 dump came from a different machine (different MAC). The chip ended up mixed: 3.1.2 boot block and recovery, 4.1.7-based XGA main.

The app's "firmware not updated" message was a **bug in the first app patch**. Making "equal" count as "newer" broke the post-flash success check. The fix was to patch the pre-flash dispatch branch at code `0x76E8` instead.

The decision was to move the machine to 4.1.7 properly rather than rebuild on 3.1.2.

### 5.4 Flash 2: full 4.1.7 + XGA

This is Apple's genuine 3.1.2→4.1.7 update, with the XGA main image and the stock app.
- **Expected result** (emulated beforehand): boot block 4.1.7, sys-config `P1`, MAC and NVRAM kept, recovery stock 4.1.7, main XGA.
- **On the iBook:** the update reported success. But the picture was noisy everywhere, only 800×600 was offered, and OS X shut down partway through booting.
- **Also in this build:** the ndrv version was raised to **9.9.9** so it outranks disk drivers on OS 9.

### 5.5 Fix 3: panel-control word

All XGA-class records in Apple's driver use panel-control word `0x0003xxxx` (`+0x48`). The 12.1" records and the FCode use `0x00830274`.
- **Changed:** the FCode `t8a5` and the records' `+0x48` → `0x00030274`. The `+0x58` flag was also cleared (later restored).
- **Packaging:** a version bump to **4.1.7f5** was needed so the app runs on a 4.1.7f4 machine. That meant the file's version line, its header, and two app constants (`0x5F50`, `0x7614`).
- **Result:** the Option-key boot picker became clean. OS 9 still broke at the desktop.

### 5.6 Fix 4: P1 per-panel mode lists

The 12.1" mode lists (§3.3) were rewritten to offer 800×600 plus **1024×768 (default)**. 640×480 had to be dropped, because the lists can't grow.
- **Repacker:** the changed bytes sit in pidata op-4 custom runs, so it was extended to patch op-3/op-4 custom bytes in place.
- **Result:** OS 9 offered 1024×768 as default and gave the full desktop, but the picture was still noisy.

### 5.7 Fix 5: device rename (and the PLL flag restored)

- **Finding:** OS X was running `AppleNDRV/ATIDriver.bundle`'s RageM_Lp **1.0b58**, not the ROM driver. That's why it showed the old EDID, a 40 MHz clock and 640/800-only modes. Its panel tables are identical to b32's.
- **Change:** renamed the device to **`ATY,RageMXGA`** in both the FCode `device-name` and the ndrv's `nameInfoStr`, so no disk driver matches. The 12.1" `+0x58` flag was also restored.
- **Result:**
  - OS X ran with **no driver**: boot framebuffer only, so dark, greyscale, 8-bit and no brightness control.
  - The ROM driver doesn't load on OS X.
  - OS 9 still noisy.

### 5.8 The noise was the wiring

A photo of the OS X screen showed correct geometry, but speckle and horizontal streaks trailing bright edges. Since OS X was then running entirely on the firmware's own register settings, the cause had to be **LVDS signal integrity**. The hand-made harness was replaced with a **shielded, improved one**.

**Result: Mac OS 9 is perfect at 1024×768, millions of colours, with acceleration.**

### 5.9 Fix 6: weak imports

Apple's OS X build (1.0b58) imports the same 38 functions as b32 but marks **all of them weak**; b32's are strong. A missing strong import makes the OS X loader reject a driver. All 38 imports in the ROM ndrv's loader section are now marked weak. Combined with the rename, every OS X version should have to use the ROM driver.

**Result on the iBook:** startup behaved better (no noise or crash), but OS X still ran on the boot framebuffer at 256 colours. Weak imports were not the blocker.

**Fallback:** a Tiger-only patch of the 1.0b58 bundle with the same panel changes and the name `ATY,RageMXGA` (`tools/patch_osx_atidriver.py`).

### 5.10 Fix 7: the ROM driver's age check

OS X's kernel log said:

```
ROM ndrv for ATY,RageMXGA is too old (0x000146c7)
```

It had logged the same about `ATY,RageM_Lp` on every boot since the machine had OS X. The value is the **PEF container header `dateTimeStamp`** (bytes `0x10–0x13`). Apple's ROM build of RageMobility_L has a bogus `0x000146C7`, about 23 hours after the 1904 Mac epoch. Real drivers carry real dates: Tiger's 1.0b58 has `0xBAF7BD88` (2003), and the ROM's own Rage128 ndrv has `0xB3F9AF76`.

OS X's IONDRV rejects ROM drivers it considers too old by this field. Mac OS 9 ignores it.

**Fix:** set the timestamp to `0xE72E7880` (2026-11-27). It's a 4-byte header field with no checksum, so it's an in-place edit. With the rename, no disk driver competes, so every OS X version should now load the patched ROM driver.


**Result:** the driver was accepted, but Mac OS X **powered off** at "Login Window Application Started". It did the same with the patched 1.0b58 bundle, and in Safe Mode.

### 5.11 Fix 8: undo the rename

Mac OS X's IOGraphics applies a Mach64 VRAM quirk keyed on the device name.
- **`ATY,RageM_Lp`:** the kernel logged `vram [91800000:00400000]`, the real 4 MB in the big-endian aperture.
- **`ATY,RageMXGA`:** it logged `vram [91000000:01000000]`, the whole 16 MB BAR, which includes the register block at `+0x7FFC00`.

With a live driver, the graphics system's use of that range at login is the likely cause of the power-off.

**Fix 8:** restores the stock name in the FCode and the ndrv, and relies on the 2026 PEF timestamp to make the ROM driver newer than any AppleNDRV copy.

**Fallback:** the Tiger bundle patch, now built with `--keep-name`.

**Result:** still no Mac OS X. The kernel log no longer said "too old" and `kextstat` showed `com.apple.driver.ndrv.ATY,RageM_Lp (9.9.9)`, so the ROM driver loaded. The machine still died at about "Login Window Application Started" (the rename wasn't the cause after all, or wasn't the only one).

### 5.12 Isolating the failure (no firmware changes)

The failure looked like a power fault: no panic text, the hard disk spun down, and `/var/log/system.log` ended in NUL bytes. A series of tests narrowed it:

| Test | Result | Conclusion |
|---|---|---|
| Stock recovery ROM (Command+Power) + patched 1.0b58 on disk | same power-off | not specific to the ROM's 1.0b32 |
| LED backlight board unplugged | same | not the backlight |
| `/etc/ttys` console → `getty` (no loginwindow/WindowServer) | `login:` appeared, then a **freeze with the screen lit** | WindowServer not needed; a hard hang, the power-off was a side effect |
| `ATIRagePro.kext` removed | same | not the accelerator |
| Ethernet driver removed | same | the network messages before the freeze were coincidence |
| Logger in single-user (`dmesg`, `kextstat`, `ps` saved every second, then `sh /etc/rc`) | in single-user the graphics stack isn't loaded at all; the freeze followed the moment it was | **the trigger is the display driver starting** |

Single-user mode never loads `IOGraphicsFamily`/`IONDRVSupport` (no `kextd`), which is why it was always stable. A remote kernel debugger (KDP, via a small Python client) was set up, but Command+Power never entered the debugger on this machine, even when nothing was frozen.

### 5.13 Bisection with Tiger driver variants (fixes 8b, 9b)

**Fix 8b** = fix 8 with the ROM driver's PEF date left at `0x000146C7`, so Mac OS X rejects it and always uses the disk driver. Variants of Tiger's 1.0b58 with subsets of the XGA changes (`patch_osx_atidriver.py --only/--skip`) were then installed from single-user mode, one per boot:

| Variant | XGA changes applied | Result |
|---|---|---|
| A | none | boots 800×600 |
| J | geometry + clock | boots 800×600 (1024×768 not offered: mode lists unchanged) |
| **F** | **all except the panel-control word** | **boots 1024×768, millions of colours** |
| C | panel-control word only | boots 800×600 |
| B | all | hangs |

**The panel-control word `0x00030274` hangs Mac OS X when combined with the 1024×768 mode.** Apple's 12.1" value `0x00830274` works. (Fix 3 had copied `0x0003…` from Apple's XGA-class records while chasing noise that turned out to be the wiring, §5.8.) The FCode keeps `0x00030274` for the firmware's own setup; Open Firmware and Mac OS 9 are fine with either.

**Fix 9** put `0x00830274` back into the ROM driver's 12.1" records. Mac OS X then stopped at the same point with a black rectangle on screen instead of powering off. **Fix 9b** (fix 9 with the old PEF date) plus variant F on disk gave a working Tiger at 1024×768, and made it possible to test ROM-driver builds from disk: `tools/make_b32_bundle.py` places the ROM's 1.0b32 into `ATIDriver` in 1.0b58's slot (loader section moved to the end and zero-padded so the container keeps 1.0b58's length). **Variant K** (fix 9's driver from disk) reproduced the failure.

### 5.14 The panic log: physical register addresses

The black rectangle is Mac OS X's panic dialog drawn while the display hardware is in an unexpected state; the "freezes" were kernel panics. After a successful boot, `/Library/Logs/panic.log` held one:

```
Unresolved kernel trap(cpu 0): 0x300 - Data access DAR=0x917FFCE0 PC=0x0404DDC0
Kernel loadable modules in backtrace: com.apple.driver.ndrv.ATY,RageM_Lp.0x40507bc(9.9.9)@0x404c000
```

- The kext address is the PEF container; the code section is at `+0x5C0`. With that base every backtrace return address follows a `bl`. The chain runs from `DoDriverIO` (`kInitializeCommand`) to the 32-bit register-read helper at code `0x17E4`, faulting at `0x1800` (`lwzx`).
- `0x917FFCE0` = BAR0 `0x91000000` + `0x7FFC00` (little-endian register block) + `0xE0` (`CONFIG_CHIP_ID`): a **physical** address. DSISR `0x40000000` = no translation.
- The register base (driver globals `+0x52C` = `+0x1C` + `0x7FFC00`) comes from the routine at code `0x3634`, which returns `ExpMgrConfigReadLong(entry, 0x10)`, i.e. BAR0 straight from PCI config space. Mac OS 9 maps I/O 1:1, so that works there; Mac OS X does not map it.
- Tiger's 1.0b58 replaced that routine with a lookup (its code `0x3980`) that matches the `assigned-addresses` entry for register `0x10` and returns the corresponding **logical** address from `AAPL,address`. That is the 132-instruction insertion the b32/b58 code diff showed at this spot.

### 5.15 The register-base fix (variant N)

The routine at code `0x3634` (25 instructions) was rewritten: `RegistryPropertyGet(entry, "AAPL,address", buf[0x28], &size)`, return `buf[0]`; if that fails, fall back to the original config-space read. It uses the same import glue (`0xFCA8`) the driver already uses to read `AAPL,address` elsewhere. On this machine `AAPL,address` is `1724d000 1824d000 17186000`, in the same order as `assigned-addresses` (BAR0, ROM, BAR at `0x18`), so entry 0 is BAR0.

**Variant N** (K + this fix, from disk) booted Mac OS X to the desktop at 1024×768.

### 5.16 Fix 10: ROM-only Mac OS X

**Fix 10** = fix 9 + the register-base fix in the ROM driver, with the 2026 PEF date. Its driver code and data are byte-identical to variant N's. Flashed, with Apple's **stock** `ATIDriver` on disk: **Mac OS X 10.4 boots to the desktop at 1024×768 from the ROM driver alone** (no "too old" in the kernel log).

This is the released firmware: `tools/build_all.py` builds it as `out/xga_package/`.

### 5.17 Still open

- **Sleep/wake under Mac OS X** fails: Sleep works, but on wake the machine ends up off. Seen with variants F and N and with fix 10 plus the stock disk driver, with and without a battery fitted. No panic is logged, and Tiger writes nothing about sleep to `system.log`. Mac OS 9 sleep/wake worked on earlier XGA builds. The next test is the stock recovery ROM (Command+Power) at 800×600 with the stock driver, to tell "the XGA changes break wake" apart from "this machine/4.1.7 never wakes under Mac OS X".
- **Instant power-off at startup:** after a crashed boot, the next Mac OS X start showed the Apple logo, a black rectangle, and powered off; a PRAM reset cured it. It hasn't recurred since the startup panics were fixed. If it does, take a ROM dump from Mac OS 9 *before* any PRAM reset and look for `aapl,panic-info` in NVRAM.
- **Mac OS 9 on fix 10** (both Mac OS X fixes also change its driver) needs a recheck; Mac OS 9 was last verified on fix 8.
- **OpenGL** under Tiger is software-only. That isn't a firmware limit: Tiger ships no OpenGL driver for the Rage Pro/Mobility, only `ATIRagePro.kext` and `ATIRageProGA.plugin` for 2D.
- **Panther / Leopard** are untested. Fix 10 is ROM-only, so it should apply as long as their `ATIDriver` doesn't outrank the ROM driver (version 9.9.9, 2026 PEF date).
- The driver now reports the panel as `LG 12.1",LVDS` (key 8; it was `Samsung 12.1"` with the original panel). All five 12.1" records carry identical XGA values, so this is harmless.


---

## 6. Mistakes and lessons

- **Verify the donor ROM came from the target machine.** The first build used a 4.1.7 dump from a different iBook. A before-flash dump of the actual chip would have caught that immediately.
- **The first app patch broke the post-flash check.** Patch where the decision is made, not the shared helper.
- **FCode `b(constant)` takes the literal *before* the token.** Misreading this briefly suggested the firmware and driver used different register maps.
- **The prediction emulator had a `pick-data` bug.** It compared the wrong field and picked "Onyx" in one scenario. Fixed by following the Forth exactly.
- **Rule out the physical layer early.** Much of the "noise" investigation (fixes 3 and 5, in part) was chasing what turned out to be the LVDS harness at 65 MHz. Whether the PLL `0x2A` flag matters at all is unknown now that the wiring is fixed.
- **A power-off isn't always a power fault.** The Mac OS X "power-offs" and "freezes" were kernel panics whose dialog was drawn as a black rectangle. `/Library/Logs/panic.log`, written on the next successful boot, held the exact faulting instruction. Look for it first.
- **Old ndrvs assume Mac OS 9's 1:1 I/O mapping.** Anything that reads a BAR from config space and dereferences it will fault under Mac OS X; use `AAPL,address`.
- **Bisect with cheap iterations.** Testing drivers from disk (with a ROM whose own driver Mac OS X rejects) replaced a flash per experiment with a file copy.
- **Don't copy values from other panels' records without a reason.** The panel-control word change (fix 3) was made to chase noise that was really the wiring, and it later turned out to hang Mac OS X.
- **Every flash was main-image-only after the 4.1.7 upgrade**, so the stock recovery image was always intact. Combined with before/after dumps, that made the iteration safe.

---

## 7. Tools

| Script | Purpose |
|---|---|
| `tools/romlib.py` | ROM layout, Adler-32, LZSS (decode and optimal encode), ndrv blob extraction, PEF and pidata (decode, exact-size encode, `repack_pidata`), EDID helpers |
| `tools/build_all.py` | One command: builds, verifies and packages everything from Apple's updater, then checks `SHA1SUMS` |
| `tools/base_rom.py` | Rebuilds the stock 4.1.7f4 ROM from Apple's updater (or checks a dump) |
| `tools/build_xga_rom.py` | Builds `out/clamshell_xga.bin` from the stock ROM; asserts every old byte; writes a log |
| `tools/verify_xga_rom.py` | Independent verifier (ROM-faithful Adler-32 and LZSS decoder, diff confinement, FCode and PEF checks) |
| `tools/build_updater.py` | Builds Apple-updater packages (`safe`/`full`, `patched`/`stock` app, optional version bump) |
| `tools/predict_full_update.py` | Emulates the Forth `build-image`/`update-firmware` against a dump and writes the expected ROM |
| `tools/check_dump.py` | Identifies what a ROM dump holds (stock / XGA, builds, checksums) |
| `tools/make_flash_image.py` | Merges the XGA main image into your own dump, for an external programmer |
| `tools/patch_osx_atidriver.py` | Patches Tiger's 1.0b58 in `ATIDriver`; `--only`/`--skip` change groups for bisection |
| `tools/make_b32_bundle.py` | Puts the ROM's 1.0b32 into `ATIDriver` for testing from disk; `--fix-regbase`, `--disable-control`; its `fix_regbase()` is also used by the ROM build |
| `tools/kdp_client.py` | Minimal Kernel Debugging Protocol client for a PPC Mac OS X kernel (UDP 41139) |
| `ibook/xga.sh` | iBook-side helper for single-user mode: logging (`cap`/`done`), driver installs (`drv X`), accelerator/Ethernet/debug toggles |
| `ibook/xga_check.sh` | Read-only Mac OS X health check, usually run over SSH |
| `tools/gputest/gputest.c` | Lists the OpenGL renderers and runs a short full-screen draw test under Tiger |
| `tools/os9pack/mksit.py` | Packs a folder into an uncompressed StuffIt archive (keeps resource forks) for moving files to Mac OS 9 |
| `tools/macpkg.py` | MacBinary, resource forks, NDIF/ADC, HFS reader |
| `tools/detok.py` | FCode detokenizer |
| `tools/ppcdis.py` | PowerPC disassembler (Homebrew capstone) |
