# Context dump: iBook G3 clamshell XGA project

*Written 2026-11-27 to resume this work in a new chat, **before fix 10**. Superseded: Mac OS X now works (fix 10); see [HANDOFF.md](HANDOFF.md) and [docs/WRITEUP.md](docs/WRITEUP.md) §4.12–4.17. The user preferences in §1 still apply.*
*Deeper references in the repo: `HANDOFF.md` (procedures, checksums, rebuild commands) and `docs/WRITEUP.md` (full technical reference and history).*

---

## 0. TL;DR, where we are right now

**Hardware:**
- Original iBook G3 clamshell (`PowerBook2,1`, codename P1), ATI Rage Mobility-L, 4 MB VRAM (PCI `1002:4C4E`).
- 12.1" 800×600 panel replaced with a **Samsung LTN121X1-L02** (12.1" XGA, single-channel 18-bit LVDS, 65 MHz).
- Shielded LVDS harness; custom LED backlight (well tested, considered irrelevant).
- Runs on **AC only, no battery**.

| OS | Status |
|---|---|
| Open Firmware, boot screen, Option-key picker | ✅ clean at 1024×768 |
| **Mac OS 9** | ✅ perfect at 1024×768, millions of colours, acceleration (Bugdom runs), sleep/wake fine |
| **Mac OS X 10.4.11 Tiger** | ❌ **hard power-off** (HDD spins down, machine off) at about **"Login Window Application Started"** in a verbose boot. Still happens with fix 8 flashed, Tiger's original ATIDriver restored and a PRAM reset (latest result, unanalysed). |
| Panther / Leopard | Untested. The goal is a ROM-only fix that works on all of them (Leopard after a planned BGA G4 upgrade). |

**Latest action by the user:** flashed fix 8 (`out/xga_fix6_main_only/`), restored Tiger's original `ATIDriver` from `/ATIDriver.original`, reset PRAM, then booted OS X. **It still powers off.** No logs or photos from this boot yet.

**Immediate next steps:**
1. Get the kernel log lines from the last *successful* boot on fix 8, if any. Otherwise film a ⌘V verbose boot and read the last frames before power-off. Specifically:
   - Is `ROM ndrv for ATY,RageM_Lp is too old` gone?
   - Which `vram [...]` line appears (expect `[91800000:00400000]`)?
   - Which driver loaded (ROM 9.9.9 vs Tiger's 1.0b58)?
2. **The key discriminating test** (see §6): boot the **stock 4.1.7 recovery image** (Command+Power to the long tone) with the **stock-name patched Tiger driver** installed (`out/osx_driver/ATIDriver`, MD5 `4d01ce8490cd4af9990c069ff843ac2b`). The recovery ROM's driver is still dated 1904, so OS X will prefer the disk 1.0b58, which carries the XGA tables, with the correct VRAM quirk.
   - **If OS X reaches the desktop at XGA:** the ROM's 1.0b32 driver is what kills OS X.
   - **If it still powers off:** it's something about driving this panel at XGA under OS X in general.

---

## 1. User and working preferences

- Wants the ROM work done **agentically**, but **wants to be asked questions** rather than have setup details assumed. Use multiple-choice questions where possible.
- **Runs all commands on the iBook themselves.** Give exact commands; don't assume the environment.
  - Single-user ⌘S has no `sudo`, needs `/sbin/fsck -fy` then `/sbin/mount -uw /`, and `diskutil` **hangs** there because disk arbitration isn't running.
  - Mount a FAT32 stick manually: `mkdir /Volumes/DGDRIVE; /sbin/mount_msdos /dev/disk1s1 /Volumes/DGDRIVE`. Check `ls /dev/disk*` for the node.
- **iBook volumes:** "NineDrive USB" is **not** a USB stick; it's a partition on the internal HDD (`disk0s12`). "Macintosh HD" is `disk0s10`. The FAT32 flash drive is called **DGDRIVE**.
- **Files from the user** arrive in the project folder (or a flash drive). This app **cannot read `~/Downloads`** (macOS privacy).
- **Privacy:** PII must stay out of anything shared or committed: the user's name, the iBook hostname, serial numbers, MAC address, disk serials, photo metadata. Put new photos, terminal output and ioreg dumps from the user into the **git-ignored `private/`** folder.
- **Git:** private GitHub repo **`davidg5678/ibook-clamshell-xga`** (branch `main`, one commit so far). **Commit or push only when the user asks.** The fix 7/8 work and doc updates are **not yet committed**. Commits use the user's GitHub no-reply email. End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Python must be run with `python3 -I`. capstone (Homebrew, `/opt/homebrew/opt/capstone`) is used for PowerPC disassembly via `tools/ppcdis.py`.

---

## 2. Project folder layout

```
original/   SANITIZED ROM dumps (MAC zeroed at 0x3F81-0x3F87, NVRAM serials -> X)
  clamshellmacrom.hex              4.1.7f4 dump from ANOTHER clamshell = patch base (matches Apple's 4.1.7 updater payload)
  ibook_3.1.2f4_before_flash.bin   this iBook as shipped (BootROM 3.1.2f4, 1999-09-14)
  ibook_after_safe_flash.bin       after flash 1 (mixed 3.1.2 boot/recovery + 4.1.7 XGA main)
  snow41macrom.hex                 Snow iBook ROM (not useful: Radeon GPU)
private/    git-ignored: pristine dumps, raw logs, photos (PII)
iBook_FWUpdate_4.1.7.smi.bin       Apple's iBook Firmware Update 4.1.7 (source for all updater packages)
osx commands results/              sanitized ioreg dumps + Tiger's original ATIDriver (MD5 e5cf6d9af4e495a04a1b7ba60f39d6fa)
out/
  clamshell_xga.bin (+ _build.log) current patched ROM (fix 8), SHA-1 3775ba22c44222834ce8e59f415d3412fe996edf
  xga_fix6_main_only/              fix 8 package = what is ON THE CHIP now (4.1.7f5, main image only)
  full_4.1.7_xga/                  one-step 3.1.2 -> 4.1.7+XGA package (genuine Apple flow), regenerated
  restore_stock_4.1.7/             Apple's stock 4.1.7 + patched app (same-version reinstall)
  osx_driver/ATIDriver             Tiger ATIDriver with the XGA patch, STOCK name (--keep-name), MD5 4d01ce8490cd4af9990c069ff843ac2b
tools/   romlib.py, build_xga_rom.py, verify_xga_rom.py, build_updater.py, predict_full_update.py,
         patch_osx_atidriver.py, macpkg.py, detok.py, ppcdis.py
README.md  HANDOFF.md  docs/WRITEUP.md  CONTEXT_DUMP.md (this file)
ibook_g3_clamshell_xga_resolution_upgrade_handoff.md   original brief (superseded)
Configblk_2.5.15-1.pdf   Apple sys-config doc
```

**Rebuild:**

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
python3 -I tools/predict_full_update.py "out/xga_fix6_main_only/iBook Firmware.bin" out/full_4.1.7_xga/expected_rom_after_update.bin out/xga_fix6_main_only/expected_rom_after_fix6.bin
```
```bash
python3 -I tools/patch_osx_atidriver.py "osx commands results/ATIDriver" out/osx_driver/ATIDriver --keep-name
```

`build_xga_rom.py` asserts that the input SHA-1 is the sanitized donor (`b93e79e1…`). Every edit asserts its old bytes. The scratchpad folder holds disassembly listings (`nd_code.asm` = ROM ndrv b32, `b58_code.asm` = Tiger's 1.0b58, `app_code.asm` = updater app). They're regenerable.

---

## 3. What is on the iBook now

| Region | Contents |
|---|---|
| Boot block `0x0–0x3F00` | Apple **4.1.7f4** (since the full update) |
| Sys-config `0x3F00` | Apple `P1` variant (differs from 3.1.2's only in the HID0 init word (`0xC010C084` → 0) and two RAM bytes); own MAC kept |
| NVRAM `0x4000–0x8000` | live; contains `ADMS` (saved display mode) written by OS 9/X |
| Recovery `0x8000` | **stock Apple 4.1.7f4** (800×600, driver dated 1904). Booted by holding **Command+Power until the long tone**. |
| Main `0x80000` | **fix 8** XGA build |

**OS X side:**
- Tiger's original `ATIDriver` restored. The backup is at `/ATIDriver.original`.
- `ATIRagePro.kext` is back in `/System/Library/Extensions` with ownership fixed (`root:wheel`, `go-w`). Before the fix, OS X showed "installed improperly".
- OS X boot-args: possibly `-v`, if the user set it in OF. Unknown.

---

## 4. How the ROM works (short; full detail in docs/WRITEUP.md §2)

- **Layout:** boot block / sys-config / MAC / NVRAM / recovery image A (`0x8000`) / main image B (`0x80000`) with the startup chime.
- **Checksums:** four Adler-32 regions, table at ROM+`0x28`.
- **Boot selection:** main image if its checksum is valid, else recovery. Command+Power (long tone) means recovery first, and unlocks flash writes.
- **Open Firmware image:** LZSS (Okumura, zero-filled ring at `0xFEE`). Decompressed `0x9F8F0` bytes; a Forth dictionary that must keep its exact size, so every edit is in place.
- **ATI FCode** at image `0x63840`: boot-time panel setup.
- **Mac OS ndrv** `RageMobility_L 1.0b32`: a PEF stored as FCode `b(")` chunks right after the FCode. Its data section is pidata, so edits use `romlib.repack_pidata()` (exact-size).
- **Panel selection in the ndrv:**
  1. Sense the panel-ID lines and map to key 0–8 (default 4 = Samsung 12.1").
  2. Pick the record at data+`0x1EB4` (`0x5C` each).
  3. Built-in EDID pointer at `+0x54`.
  4. **P1 per-panel mode lists:** ID table at data+`0xE18`, lists at `+0xE54`. `GetModeTiming` = code `0x7A7C` → `0x5AC8`.
- **Register access:** LCD via `LCD_INDEX 0xA4` / `LCD_DATA 0xA8`; PLL via `0x91` / `0x92`. Backlight brightness = LCD index `0x14` byte 1 (routine `0x8D00`, brightness taken from `ADMS[3]`).
- **Driver choice by the OS:**
  - **Mac OS 9:** highest `DriverDescription` version among drivers whose `nameInfoStr` matches the device name.
  - **Mac OS X:** `AppleNDRV/ATIDriver.bundle` (49 PEF ndrvs, matched by name). The ROM ndrv is rejected if its **PEF header `dateTimeStamp`** is "too old". Kernel log: `ROM ndrv for <name> is too old (0x...)`. It is probably compared against the disk driver's date (unconfirmed).
  - **Mac OS X IOGraphics** also keys a **Mach64 VRAM quirk on the device name**: `ATY,RageM_Lp` gives `vram [91800000:00400000]`; an unknown name gives the whole 16 MB BAR, which overlaps the registers at `+0x7FFC00`.
- **Apple updater:** OS 9 app plus `iBook Firmware` (Forth flasher + payload).
  - The app reads the current version from the **boot block**.
  - Main-only re-flashes on a 4.1.7f4 boot block need the **4.1.7f5 bump**.
  - After a main-only flash the relaunched app falsely says "firmware was not updated". Click **Cancel**. In practice no leftovers (Startup Items alias, System Folder file) ever remain on this machine, so there is nothing to clean up.
  - **Flash procedure:** OS 9.1–9.2.2 from the internal disk, AC power, run the updater, then hold Command+Power until the long tone.

---

## 5. Everything changed in the current ROM (fix 8)

**FCode** (decompressed-image offsets):

| Offset | Change |
|---|---|
| `0x63F2F`, `0x63F38` | panel size → 1024×768 |
| `0x63FA2–0x63FCC` | CRTC → VESA 1024×768@60 (`007F00A7`, `00110284`, `02FF0325`, `00060302`) |
| `0x63FD6`, `0x63FDC` | clock 40 → 65 MHz |
| `0x63FE6–F8` | mode sizes |
| `0x64002` | mode ID `0x2A`→`0x2B` |
| `0x64008` | mode 1 → `0xFFFF` |
| `0x6400E` | mode count 2→1 |
| `0x63F5C` | panel-control word `0x00830274`→`0x00030274` |
| `0x6552C` | `device-name` **stock** `ATY,RageM_Lp` (renamed `ATY,RageMXGA` in fixes 5–7, restored in fix 8) |
| header | FCode checksum recomputed |

**ndrv** (data-section offsets):

| Offset | Change |
|---|---|
| `0x5A1` | `nameInfoStr` stock `ATY,RageM_Lp` |
| `0x5C0` | version 1.0b32 → **9.9.9** (`09998000`) |
| records keys 3,4,5,6,8 | `+0x34` `0x2B`, `+0x38` 1024, `+0x3C` 768, `+0x40` 6500, `+0x48` `0x00030274`, `+0x50` `0x2F`. `+0x58` PLL-0x2A flag left at the 12.1" value |
| EDIDs `0x1CB4/1D34/1DB4/1E34` | XGA DTD + valid checksum |
| 12.1" mode lists | `{800:0x403, 1024:0x407 default}` (640×480 dropped) |
| loader | all **38 imports weak** |
| PEF header `+0x10` | **`dateTimeStamp` `0x000146C7` → `0xE72E7880`** (2026-11-27) |

**Container:** LZSS re-compressed, header `+0x24` length updated, Adler-32 recomputed. The boot block, sys-config, MAC and chime are untouched; only the main image is flashed.

---

## 6. Mac OS X debugging history (the open problem)

| State | Driver OS X used | Result |
|---|---|---|
| Stock 3.1.2 / 800×600 panel (before project) | Tiger 1.0b58 | worked, with acceleration |
| After flash 1 (mixed firmware), XGA panel | 1.0b58 (stock 800×600 tables) | booted, garbled |
| After full 4.1.7 flash, fixes 2–4 (name `ATY,RageM_Lp`) | 1.0b58 (ROM rejected "too old") | **shut down partway unless PRAM reset**; after reset, booted at 800×600 |
| Fix 5–6 (renamed `ATY,RageMXGA`) | none (ROM "too old", disk no match) → boot framebuffer | booted: 1024×768, 8-bit, dark greyscale, no brightness |
| Fix 7 (rename + 2026 timestamp) | ROM driver accepted | **hard power-off at "Login Window Application Started"**, even in Safe Mode |
| Fix 7 + patched 1.0b58 **renamed** | disk 1.0b58 (XGA tables) | **same power-off**; but this test was confounded by the wrong-VRAM rename |
| **Fix 8 (stock name + 2026 timestamp), original Tiger bundle, PRAM reset** | presumably the ROM driver | **still powers off** (latest, unanalysed) |

**Observations:**
- Logs from failed boots are lost: `/var/log/system.log` ends in NUL bytes because the machine dies before flushing.
- `/var/log/system.log` keeps lines from successful boots. Read it in single-user or Safe Mode.
- Verbose ⌘V output scrolls and the machine dies, so **film it**.
- The power-off is a real PMU-level shutdown. It isn't a kernel panic, which would freeze with text on screen.
- Moving `ATIRagePro.kext` out earlier changed nothing, but that was in the boot-framebuffer state, so it's not conclusive.
- Mac OS 9 drives the identical hardware state fine, including sleep/wake.

**Hypotheses still open, most likely first:**
1. **The ROM's 1.0b32 under Mac OS X** does something fatal when actually driving the chip. Mac OS X gives it a different environment: properties, `AAPL,address` mappings, power-state calls. It was never designed for OS X, which is why Apple shipped 1.0b58 for Tiger.
   - **Test:** the recovery-ROM + stock-name patched 1.0b58 test (§0 step 2).
   - **If confirmed:** fix the b32 OS X incompatibility (diff b32 vs b58 code paths for OS X services). Alternatively, ship the b58 bundle patch for Tiger (not ROM-only), or find a way to put b58 in ROM. b58 is `0x14430` bytes vs b32's `0x136D0`; the OF image can't grow, so that needs space found elsewhere.
2. **Something about XGA under OS X in general:** the mode, depth or memory-bandwidth setup, or `ATIRagePro.kext` acceleration at XGA with only 4 MB VRAM (1024×768 at 32-bit = 3 MB). Test the accelerator with `sudo mv /System/Library/Extensions/ATIRagePro.kext /System/Library/ATIRagePro.kext.disabled && sudo touch /System/Library/Extensions`; in ⌘S, no `sudo`, after `mount -uw /`.
3. **NVRAM / `ADMS` state.** The fix 2–4 era shutdowns needed a PRAM reset. Clear `ADMS` via an `nvramrc` script, or test with a PRAM reset immediately before every OS X boot.
4. **The fix 7 VRAM theory was right but isn't the only problem.** Confirm by reading the `vram [...]` log line on fix 8.

**Useful commands on the iBook (OS X):**

```bash
grep -iE 'ndrv|vram|RageM|ATIRage|PMU|shutdown' /var/log/system.log | tail -40
```
```bash
ioreg -l -w0 | grep -E '"(driver,AAPL,MacOS,PowerPC|ATY,Panel|ATY,CurMode|VCK1,VCK2|IOFBConfig|AAPL,vram-memory)"'
```
```bash
kextstat | grep -iE 'ati|graphics|ndrv'
```

- **Driver version inside `driver,AAPL,MacOS,PowerPC`:** `09998000` = ROM driver (9.9.9); `0100603a` = Tiger 1.0b58.
- **Framebuffer `.Display_boot` with only mode ID 100:** no driver loaded.

**Open Firmware** (⌘⌥OF): `dev /pci@f0000000/ATY,RageM_Lp@10`, then `.properties`; `setenv boot-args -v` for permanent verbose; `mac-boot` to continue.

---

## 7. Chronology of flashes (all via the patched Apple updater)

1. **Safe main-only, XGA v1, on the 3.1.2 machine** → mixed firmware. Discovered the donor dump was from another machine. The first app-patch bug caused a false "not updated" message.
2. **Full 3.1.2 → 4.1.7 + XGA** (driver version 9.9.9) → success, but noise, 800×600 only, OS X shutdowns.
3. **Fix 3:** panel-control word `0x030274` → OF clean; 4.1.7f5 bump introduced.
4. **Fix 4:** P1 mode lists → OS 9 offers 1024×768 default.
5. **Fix 5:** rename to `ATY,RageMXGA` + PLL flag restored → OS 9 runs the ROM driver; OS X has no driver.
6. **Wiring:** the hand-made harness was the cause of all the noise. A shielded harness made **OS 9 perfect**.
7. **Fix 6:** weak imports → no change in OS X (still boot framebuffer); found "ROM ndrv too old".
8. **Fix 7:** PEF timestamp 2026 → OS X powers off at login. Diagnosed as the rename breaking the VRAM quirk.
9. **Fix 8:** rename reverted, timestamp kept → **still powers off** (now).

---

## 8. Safety

- Only the main image is flashed. The recovery image (stock 4.1.7) and the boot block are untouched; Command+Power to the long tone always boots the recovery image.
- **Full restore:** `out/restore_stock_4.1.7/`.
- **Last resort:** an external programmer with the **pristine** `private/ibook_3.1.2f4_before_flash.bin`. Never use the sanitized dumps for flashing; their NVRAM checksums are broken.

---

## 9. Other ideas discussed (for later)

- **BGA G4 readiness:** the sys-config processor section (L2/L3, HID0, MSSCR0) and the hwinit code.
- **`nvramrc` scripts:** clear `ADMS`, USB-boot aliases.
- **A panel-switchable firmware pair:** an 800×600 build in the recovery image.
- **Custom startup chime:** main image `0xE3D20`, `0xE4C4` bytes.
- **Custom boot graphics.**
- **A reusable NewWorld ROM toolkit.**
