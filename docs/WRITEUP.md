# Writeup: putting a 1024×768 screen in an iBook G3 Clamshell

This is the long version: what the firmware changes, how Apple's boot ROM is put together, and the whole story of getting there, dead ends included. If you just want to flash an iBook, [FLASHING.md](FLASHING.md) is all you need. If you want to work on the code, see [DEVELOPING.md](DEVELOPING.md).

Where it ended up: the startup screen, Mac OS 9 and Mac OS X 10.4 all run the new panel at 1024×768, with nothing but the patched ROM. Mac OS 9 gets millions of colors and 3D acceleration (Bugdom runs nicely). Mac OS X gets millions of colors and 2D acceleration, with no changes to the system at all. Mac OS 9 sleeps and wakes fine. My iBook won't wake from sleep under Mac OS X, but I think that's my machine rather than the ROM (§5.17).

---

## 1. The setup

The machine is an original iBook G3 Clamshell (`PowerBook2,1`, codename P1). It has an ATI Rage Mobility-L with 4 MB of video memory, which shows up in the device tree as `ATY,RageM_Lp`. It runs Mac OS 9 and Mac OS X 10.4.11 Tiger, and I'd like Panther and Leopard to work too, eventually, after a G4 upgrade.

The goal was to swap the stock 12.1" 800×600 screen for a 1024×768 one, and have everything use it natively, not just stretch 800×600 across it. The hardware side is the usual iBook XGA mod: an iBook lid with an XGA panel cable and a Samsung LTN121X1-L02 (single-channel 18-bit LVDS, 65 MHz). See [HARDWARE.md](HARDWARE.md).

I started from a brief that suggested comparing the Clamshell's ROM with the later "Snow" iBook's, searching the ROM for resolution tables, and flashing with flashrom. Almost none of that turned out to apply (§4).

---

## 2. What the firmware changes

The release is Apple's Boot ROM 4.1.7f4 with the changes below, all in the main firmware image. Every change replaces some bytes with the same number of bytes, and the build checks the original bytes before touching anything. `out/clamshell_xga_build.log` lists every edit. §3 explains how the pieces fit together, and §5 tells how each change was found.

### 2.1 The startup-screen code

The ATI FCode (a small Forth program in the ROM, version 1.69) sets up the panel at power-on. It's what draws the startup screen and the Open Firmware console, and it's what Mac OS X sees before its own driver loads. Offsets here are into the decompressed Open Firmware image.

| Offset | Now | Why |
|---|---|---|
| `0x63F2F`, `0x63F38` | panel size 1024×768 (was 800×600) | |
| `0x63FA2…0x63FCC` | CRTC values: `H_TOTAL_DISP 0x007F00A7`, `H_SYNC_STRT_WID 0x00110284`, `V_TOTAL_DISP 0x02FF0325`, `V_SYNC_STRT_WID 0x00060302` (twice) | standard VESA 1024×768 at 60 Hz |
| `0x63FD6`, `0x63FDC` | pixel clock 65 MHz (was 40) | same |
| `0x63FE6…0x63FF8` | mode sizes 1024×768 | |
| `0x64002`, `0x64008`, `0x6400E` | first mode ID `0x2B` (was `0x2A`); second mode switched off (`0xFFFF`); mode count 1 | just one boot mode, 1024×768 |
| `0x63F5C` | panel-control word `0x00030274` (was `0x00830274`) | what Apple's own XGA panels use; the firmware's fine with either |
| `0x63842` | FCode checksum | recalculated |

### 2.2 The display driver

The ROM also carries the Mac OS display driver (an "ndrv", `RageMobility_L`, packaged as a PEF file). Both Mac OS 9 and Mac OS X use it. Data offsets are into its unpacked data section; code offsets count from its code section, which starts 0x5C0 bytes in.

**Panel profiles.** The driver reads ID pins on the panel connector and picks one of its built-in panel profiles (§3.3). I made every 12.1" profile (keys 3, 4, 5, 6 and 8, at data `0x1EB4 + key × 0x5C`) describe the same 1024×768 panel, copying Apple's own 14.1" XGA profiles:

| Field | Now (was) |
|---|---|
| `+0x34` mode ID | `0x2B` (`0x2A`) |
| `+0x38` / `+0x3C` width / height | 1024 / 768 (800 / 600) |
| `+0x40` pixel clock | 6500, i.e. 65 MHz (4000) |
| `+0x50` timing ID | `0x2F` (`0x2E`) |
| `+0x48` panel-control word | left at Apple's `0x00830274`. The XGA value hangs Mac OS X at 1024×768 (§5.13) |
| `+0x58` PLL flag | left alone |

**Everything else in the data:**

| Offset | Now | Why |
|---|---|---|
| EDIDs at `0x1CB4`, `0x1D34`, `0x1DB4`, `0x1E34` | describe 1024×768 at 60 Hz | the driver hands these to the OS instead of asking the panel |
| resolution lists for keys 3, 4, 5, 6, 8 | 800×600 and 1024×768, with 1024×768 the default (was 640×480 and 800×600) | these lists decide what the OS is allowed to offer. 640×480 had to go because the lists can't get longer |
| `0x5C0` | version 9.9.9 (was 1.0b32) | Mac OS 9 picks the highest version it finds, so this beats any driver on disk |
| PEF header `+0x10` | date `0xE72E7880`, i.e. 2026 (was `0x000146C7`, a day after the 1904 epoch) | Mac OS X ignores ROM drivers it thinks are older than its own. With a 2026 date, it uses this one |
| imports | all marked "weak" | like Apple's own Mac OS X build of this driver. Mac OS X won't load a driver with a missing non-weak import |

**And one code fix:**

| Offset | Change | Why |
|---|---|---|
| `0x3634…0x3697` | The routine that finds the graphics chip's registers now asks for the *logical* address (from the `AAPL,address` property) instead of reading the *physical* address out of PCI config space. If the property's missing, it falls back to the old way. | Mac OS 9 maps hardware 1:1, so the physical address happens to work there. Mac OS X doesn't, and the driver crashed the moment it touched the chip (§5.14). Apple's later Tiger build of this driver does the same lookup. |

The device keeps Apple's name, `ATY,RageM_Lp`. Mac OS X has a workaround tied to that exact name that maps the right amount of video memory (§5.11).

### 2.3 Packing it back up

- The Open Firmware image gets recompressed. It comes out a bit smaller than the original, so it fits, and the length in the image header is updated.
- The ROM's checksums are recalculated.
- The boot block, system config, Ethernet address, settings (NVRAM) and startup chime aren't touched. The updater only writes the main image, so Apple's recovery image stays exactly as it was.

### 2.4 Updater package

The updater is Apple's *iBook Firmware Update 4.1.7* with a few small changes (how it works is in §3.4):
- **In the firmware file** (a Forth program plus the ROM data):
  - the main image is swapped for ours and its checksum updated;
  - the lines that would flash the boot block, NVRAM and recovery image are commented out, so only the main image gets written;
  - the version says 4.1.7f5;
  - the file's checksum is updated.
- **In the updater app:**
  - one branch is changed so "same version" counts as "go ahead";
  - two version constants say 4.1.7f5.
- **Afterward,** the app's after-flash check still sees the same version as before, so it says "firmware was not updated". That's harmless.

### 2.5 Test builds

These aren't part of the release, but they made development much faster:
- **`--old-ndrv-date`** builds a ROM whose driver keeps the original 1904 date. Mac OS X then ignores it and loads whatever driver is on disk, so drivers can be tested without reflashing.
- **`tools/patch_osx_atidriver.py`** applies the panel changes to Tiger's own driver instead. Leaving out the panel-control word (`--skip=ctrl`) gives a working Tiger-only alternative to the ROM.
- **`tools/make_b32_bundle.py`** copies the ROM's driver into Tiger's driver bundle, for testing from disk.
- [DEVELOPING.md](DEVELOPING.md#testing-without-reflashing-every-time) has the details.

---

## 3. How the boot ROM works

All of this was worked out from ROM dumps and checked against them. The scripts in `tools/` implement it.

### 3.1 Layout

The ROM is 1 MB, mapped at `0xFFF00000`:

| Range | What's there |
|---|---|
| `0x00000–0x03F00` | **Boot block**: the startup code, which picks an image to boot; also the checksum routine (`0x50C`) and the decompressor (`0x82D0`) |
| `0x03F00–0x03F80` | **System config**: model ID, clocks, RAM setup. Apple documents it in its *Boot Flash System Configuration Block* spec |
| `0x03F80–0x04000` | Test data, including the **Ethernet address** |
| `0x04000–0x08000` | **NVRAM** (settings) |
| `0x08000–0x80000` | **Recovery image** ("image A") |
| `0x80000–0x100000` | **Main image** ("image B"), plus the startup chime |

Four regions have Adler-32 checksums, listed in a table at `0x28`. Each checksum sits in the last 4 bytes of its region:

| Region | Covers | Checksum at |
|---|---|---|
| boot block | `0x0`, `0x3F00` bytes | `0x3EFC` |
| recovery image | `0x8000`, `0x78000` bytes | `0x7FFFC` |
| main image | `0x80000`, `0x80000` bytes | `0xFFFFC` |
| system config | `0x3F00`, `0x80` bytes | `0x3F7C` |

At power-on, the boot block starts the main image if its checksum is good, and the recovery image otherwise. Holding Command + Power until the long tone starts the recovery image instead. That mode also unlocks the flash for writing, which is why the updater needs it.

Each image starts with a header. `+0x20` and `+0x24` give the offset (with the low bit set to mean "compressed") and length of the compressed Open Firmware image. `+0x48` and `+0x4C` point at the startup chime; the recovery image borrows the main image's chime.

### 3.2 The Open Firmware image

It's compressed with LZSS: the classic Okumura variant, with a 4 KB ring buffer that starts zero-filled. Decompressed, 4.1.7f4's is `0x9F8F0` bytes: Open Firmware itself (PowerPC code and a big FCode image), followed by smaller FCode images for individual devices.

I kept every edit the same size, which avoids having to move anything. It isn't a hard limit, though: the device images can be resized if you update the links between them (see below).

Two pieces inside it matter here:
- **The ATI FCode** at `0x63840`, which sets up the screen at power-on.
- **The display driver**, a `0x136D0`-byte PEF file. It lives in a second FCode image right after the first one, at `0x655B8`, stored as a series of strings of up to 252 bytes. Its code section is stored as is. Its data section is "pattern-initialized": a compact list of runs and repeats that gets expanded at load time, which makes editing it fiddly. Its loader section holds the imports.

#### The FCode list

[joevt](https://github.com/joevt) explained how these images are organized, and it checks out against both ROMs I have. A structure called `@startvec` sits at the start of the decompressed image. Two of its fields matter here:

| Field | Points to | Offset in 3.1.2f4 | Offset in 4.1.7f4 |
|---|---|---|---|
| `>fcimage` | the main Open Firmware FCode image | `0x90` | `0x94` |
| `>fcfiles` | the first entry in the list of device images | `0x94` | `0x98` |

Each entry in the list is a 16-byte header:

| Offset | Field | Meaning |
|---|---|---|
| `+0x00` | `>of.next` | relative offset to the next entry, or 0 at the end of the list |
| `+0x04` | `>of.dev-ven` | PCI device and vendor ID, or -1 for "any" |
| `+0x08` | `>of.class` | PCI class code or an image number, or -1 for "any" |
| `+0x0C` | `>of.offset` | 0 if the FCode follows this header; otherwise the relative offset to the entry whose FCode this one shares |
| `+0x10` | `>of.fcode` | where the FCode starts |

Open Firmware walks the list and loads the first entry that matches. The Clamshell's chip is `4C4E1002`. Its startup code is the entry with class -1, and its driver is the one with class 1.

Because the links are relative, an image can change size as long as the links, `>fcfiles` and the image's own length and checksum are updated to match. Apple did it between versions: this chip's startup code went from 7,503 bytes in 3.1.2f4 to 7,521 in 4.1.7f4. I haven't tried it myself.

### 3.3 How the ndrv chooses the panel and modes

I found all of this by disassembling the driver.

1. **Which panel?** `0xE840` reads the panel-ID pins. `0xE8CC` turns the result into a key from 0 to 8, using the table at data `0x2646`. Anything unrecognized, and key 7, falls back to key 4 (Samsung 12.1").
2. **Its profile.** The key picks one of 12 profiles at data `0x1EB4`, each `0x5C` bytes:

   | Offset | Field |
   |---|---|
   | `+0x00` | name |
   | `+0x32` | key |
   | `+0x34` | mode ID |
   | `+0x38` / `+0x3C` | width / height |
   | `+0x40` | pixel clock (in 10 kHz) |
   | `+0x44` | LVDS PLL reset flag |
   | `+0x48` | panel-control word |
   | `+0x4C` | `LCD_GEN_CNTL` base |
   | `+0x50` | timing ID |
   | `+0x54` | pointer to a built-in EDID |
   | `+0x58` | a PLL flag |

   Keys 0–2 are Apple's 14.1" XGA panels, 3–6 and 8 are 12.1" 800×600 panels, and 7 is something called `Apple_2`.
3. **EDID.** When a profile has a built-in EDID, the driver hands that to the OS rather than asking the panel.
4. **Which resolutions are allowed.** This part is specific to the iBook. `GetModeTiming` (`0x7A7C`) looks up the panel's key in a table at data `0xE18` and uses the matching resolution list (from data `0xE54`). The 12.1" lists only had 640×480 and 800×600. That's why making the profiles 1024×768 wasn't enough on its own: the OS still wasn't allowed to pick it.
5. **Timings.** `GetNextResolution` walks a timing table at data `0x778`. The only other check (`0xD070`) is whether there's enough video memory and bandwidth, and 1024×768 in millions of colors passes.
6. **Registers.** LCD registers are reached through an index/data pair (`0xA4` / `0xA8`), and PLL registers through `0x91` / `0x92`. The FCode does the same.
7. **Which driver the OS uses.** Mac OS 9 takes the highest-versioned driver whose name matches the device. Mac OS X has a bundle of 49 drivers on disk (`AppleNDRV/ATIDriver.bundle`). If one matches by name, it replaces the ROM driver no matter what the version is, *unless* the ROM driver's date is newer than the bundle's.

### 3.4 Apple's firmware updater

*iBook Firmware Update 4.1.7* comes as a MacBinary-wrapped, self-mounting disk image. Inside are two files:

- **`iBook Firmware Updater`**, the Mac OS 9 app. It checks the firmware file's version line (`\ 000417F4 20010320`) and compares it with the version in the ROM's boot block, refusing if they're the same. Then it copies the firmware file into the System Folder, tells Open Firmware to boot from it, and leaves an item in Startup Items to check the result afterward.
- **`iBook Firmware`**, which is a plain-text Forth program followed by the ROM data. When Open Firmware boots it, it checks the file's checksums, the model, that the power adapter is connected, and that flash writing is unlocked. Then it writes the main image, boot block, NVRAM and recovery image, in that order. It carries system-config entries for every model and picks the right one, and it keeps the machine's own Ethernet address and NVRAM.

The "same version" refusal is only in the Mac OS 9 app, not in the Forth program. So loading `iBook Firmware` straight from Open Firmware, which joevt suggested, should skip that check and Mac OS 9 altogether. The flash would still need unlocking with Command + Power, and the power adapter would still have to be connected. I haven't tested this.

The images inside are byte-for-byte what an iBook Clamshell on 4.1.7f4 has, which is why the build can start from the updater and doesn't need anyone's ROM dump.

---

## 4. What the original brief got wrong

| The brief said | Actually |
|---|---|
| Search the ROM for resolution tables like `03 20 02 58` | The Open Firmware image is compressed, so you won't find anything by searching the raw ROM. |
| The Snow iBook's ROM would show how XGA is done | Its Rage driver is identical, and its startup code is 800×600 too. The Snow does XGA with a completely different chip (a Mobility Radeon). |
| You'll need a tool to fix the checksums | The checksums are simple Adler-32, and my scripts handle them. |
| Flash with `flashrom -p anymem` | `anymem` is a read-only option in joevt's fork of flashrom. It's good for dumping the ROM, but it can't write. I flashed with Apple's own updater, modified, and used joevt's Mac OS X build of flashrom to dump the ROM. |
| The Clamshell doesn't support XGA | The driver already had XGA profiles, timings and resolution lists, for Apple's 14.1" panels. |

---

## 5. How it went

I numbered each firmware build as a "fix". Flashes 1 and 2 were fixes 1 and 2, and fix 10 is what's released as v1.0.

### 5.1 First build, from the wrong ROM

My starting dump was Boot ROM 4.1.7f4. I patched the startup code and the driver's panel profiles for 1024×768, gave the 12.1" EDIDs an XGA timing, and wrote a verifier with its own decompressor and checksum code to double-check everything.

### 5.2 How to flash it

Writing with flashrom wasn't an option, though joevt's Mac OS X build of it was great for dumping the ROM, and I used it before and after every flash. An external programmer would have been the safest way to write, but I didn't have one. In the end I went with Apple's own Mac OS 9 updater, with two changes: comment out the lines that write anything but the main image, so the recovery image is always there to fall back on, and let it install the same version over itself.

### 5.3 Flash 1, and the wrong ROM

The flash went fine. But a dump afterward (with joevt's flashrom build) showed the iBook had actually been running Boot ROM **3.1.2f4**, from 1999. The 4.1.7 dump I'd been working from came from a different iBook. Now the chip was a mix: a 3.1.2 boot block and recovery image, with a 4.1.7-based XGA main image.

The updater had also said "firmware was not updated". That turned out to be my own bug: my patch to accept the same version also broke the check it runs afterward. Patching the decision before the flash instead fixed it.

I decided to move the machine properly to 4.1.7 rather than rebuild everything on 3.1.2.

### 5.4 Flash 2: a full 4.1.7 update, with XGA

This was Apple's genuine 3.1.2 to 4.1.7 update, just with the XGA main image inside. I simulated it first, to be sure it would keep the Ethernet address and NVRAM. I also bumped the driver version to 9.9.9 so Mac OS 9 would prefer it.

The update worked. But the picture was noisy everywhere, only 800×600 was on offer, and Mac OS X shut down partway through starting up.

### 5.5 Fix 3: the panel-control word

Apple's XGA profiles all use a panel-control word starting `0x0003…`, while the 12.1" ones use `0x00830274`. I switched the 12.1" profiles and the startup code over to `0x00030274`, hoping it would help with the noise. (From here on, the updater needed a version bump to 4.1.7f5 to run on a 4.1.7f4 machine.)

The boot picker came out clean, but Mac OS 9 still fell apart at the desktop.

### 5.6 Fix 4: the resolution lists

This is when I found the iBook-specific resolution lists (§3.3) and changed the 12.1" ones to 800×600 plus 1024×768. That meant teaching the repacker to edit the driver's compact data format in place.

Mac OS 9 now came up at 1024×768 by default, but the picture was still noisy.

### 5.7 Fix 5: renaming the device

It turned out Mac OS X wasn't using the ROM driver at all. It loaded its own copy from disk (version 1.0b58), which knew nothing about XGA. So I renamed the device in the ROM, so that nothing on disk would match.

That backfired: Mac OS X ended up with no driver at all, just a dim, 256-color startup framebuffer with no brightness control. And Mac OS 9 was still noisy.

### 5.8 The noise was the cable

A photo of that bare framebuffer was the clue. The geometry was perfect, but it had the same speckle and streaks. At that point no OS driver was involved at all, so it had to be the signal. My first attempt had used a DIY cable, so I switched to an off-the-shelf XGA cable.

**Mac OS 9 was perfect from then on**: 1024×768, millions of colors, acceleration.

### 5.9 Fix 6: weak imports

Apple's Mac OS X build of the driver marks all its imports "weak". The ROM's version doesn't, and Mac OS X refuses drivers with missing non-weak imports. So I made them all weak.

Startup got a little better, but Mac OS X still ran without a driver.

### 5.10 Fix 7: the driver's date

Then I spotted this line in Mac OS X's log:

```
ROM ndrv for ATY,RageMXGA is too old (0x000146c7)
```

It had been logging that on every boot, even before I'd changed anything. Mac OS X looks at the date in the driver's PEF header and ignores ROM drivers that are too old. Apple's ROM build has a nonsense date about a day after the 1904 Mac epoch. Real drivers have real dates; Tiger's is from 2003. Mac OS 9 doesn't care.

I set the date to 2026. The driver loaded, and then Mac OS X switched itself off at "Login Window Application Started".

### 5.11 Fix 8: undoing the rename

Mac OS X has a workaround for this family of ATI chips that's tied to the device name. With the real name it mapped the actual 4 MB of video memory. With my new name it mapped the whole 16 MB address window, registers included. That looked like a good explanation for the crash, so I put the original name back and relied on the 2026 date instead.

The log now showed the ROM driver loading. But Mac OS X still died at the same point, so the name wasn't the whole story.

### 5.12 Narrowing it down

It looked like a power failure: no error, the disk spun down, and the log ended in garbage. So I started ruling things out:

| What I tried | What happened | So... |
|---|---|---|
| Stock recovery ROM, with my patched Tiger driver on disk | same | not just the ROM's driver |
| Backlight board unplugged | same | not the backlight |
| Text-only console instead of the login window | the `login:` prompt appeared, then it **froze with the screen on** | not the window server, and actually a freeze, not a power problem |
| Accelerator driver removed | same | not the accelerator |
| Ethernet driver removed | same | not the network |
| A logger in single-user mode, then normal startup | single-user mode doesn't load the graphics drivers at all, and the freeze came right after they loaded | it's the display driver starting up |

That explained why single-user mode had always been fine. I also set up a remote kernel debugger, but this iBook just wouldn't drop into it.

### 5.13 Narrowing it down further, from disk

To stop reflashing for every experiment, I built ROMs that kept the driver's old date (fixes 8b and 9b). Mac OS X then ignored the ROM driver and used whatever was on disk. Then I tried Tiger's own driver with different subsets of my changes, one per boot:

| Variant | Changes | Result |
|---|---|---|
| A | none | 800×600, fine |
| J | resolution and clock | 800×600 (1024×768 not offered, since the lists weren't changed) |
| **F** | **everything except the panel-control word** | **1024×768, works** |
| C | only the panel-control word | 800×600, fine |
| B | everything | hangs |

So the XGA panel-control word hangs Mac OS X, but only together with the 1024×768 mode. Apple's original 12.1" value works fine. I'd only changed it while chasing the noise that turned out to be the cable. The startup code keeps the XGA value, since the firmware and Mac OS 9 don't mind either way.

Fix 9 put Apple's value back in the ROM driver. Mac OS X still stopped at the same point, but now with a black rectangle on screen instead of switching off. To test the ROM's driver itself from disk, I wrote a script that copies it into Tiger's driver bundle. Tested that way (variant K), it failed the same way. So the ROM driver had a second problem.

### 5.14 The panic log

That black rectangle turned out to be Mac OS X's kernel panic message, drawn while the screen was in a state it didn't expect. All the "freezes" had been panics. After the next successful boot, `/Library/Logs/panic.log` had the details:

```
Unresolved kernel trap(cpu 0): 0x300 - Data access DAR=0x917FFCE0 PC=0x0404DDC0
Kernel loadable modules in backtrace: com.apple.driver.ndrv.ATY,RageM_Lp.0x40507bc(9.9.9)@0x404c000
```

Working back from that:
- **Where:** the crash was in the driver's register-read helper (code `0x17E4`), called while the driver was initializing.
- **The address:** `0x917FFCE0` is the chip's base address (`0x91000000`), plus the register block (`0x7FFC00`), plus the chip-ID register (`0xE0`). It's a *physical* address, and Mac OS X has nothing mapped there.
- **Where it came from:** the routine at code `0x3634`, which reads the base address straight out of PCI config space. That works in Mac OS 9, where hardware is mapped 1:1. It doesn't in Mac OS X.
- **How Apple fixed it:** Tiger's own build of the driver replaced that routine with a lookup of the *logical* address in the `AAPL,address` property. That explained a big chunk of code I'd seen differ between the two versions.

### 5.15 The fix

I rewrote the routine at `0x3634` to read `AAPL,address` and return its first entry, falling back to the old way if that fails. It reuses glue code the driver already had for reading that property elsewhere. On this machine the entries come in the same order as the chip's address ranges, so the first one is the registers.

Tested from disk (variant N), Mac OS X booted to the desktop at 1024×768.

### 5.16 Fix 10: done, from the ROM alone

Fix 10 is fix 9 plus the register fix, with the 2026 date, and its driver is identical to variant N's. I flashed it with Apple's untouched driver on disk, and Mac OS X 10.4 came up at 1024×768 using the ROM driver alone. That's the v1.0 release.

### 5.17 Still to do

- **Waking from sleep in Mac OS X.** On my iBook it goes to sleep fine, but on wake it ends up off. That happens with variants F and N and with the release, with or without a battery fitted, and nothing gets logged. Mac OS 9 sleeps and wakes fine, so I think it's my machine rather than the ROM. To settle it, someone could try sleep on the stock recovery ROM with Apple's driver, or on another XGA iBook.
- **Power-off after a crash.** After a crashed boot, the next Mac OS X start sometimes showed the Apple logo and a black rectangle, then switched off; a PRAM reset fixed it. It hasn't happened since the crashes were fixed. If it comes back, dump the ROM *before* resetting PRAM, and look for saved panic info in NVRAM.
- **No OpenGL in Tiger.** That's not the firmware: Tiger simply has no OpenGL driver for this chip, only 2D acceleration.
- **Panther and Leopard** are untried. Since the fix is all in the ROM, they should be fine, as long as their drivers don't outrank it.
- The driver now reports the panel as an LG instead of a Samsung. It doesn't matter, since every 12.1" profile is the same.

---

## 6. Things I learned

- **Look for existing tools first.** joevt's [OpenBIOSStuff](https://github.com/joevt/OpenBIOSStuff) already handled Mac ROM FCode, and I didn't find it until after v1.0.
- **Check the ROM dump came from your machine.** My first build used a dump from a different iBook. A dump of my own chip before flashing would have caught it straight away.
- **Patch where the decision is made.** My first updater patch changed a shared helper, and broke the after-flash check too.
- **Read FCode carefully.** `b(constant)` takes its value *before* the token. Getting that backwards briefly made it look like the firmware and the driver disagreed about the register layout.
- **Simulate exactly.** My updater simulator had a bug that picked the wrong model's system config in one case. It needed to follow Apple's Forth line by line.
- **Rule out the hardware early.** A lot of time went into chasing "noise" in the firmware that was really my DIY cable.
- **A power-off isn't always a power problem.** The Mac OS X "power-offs" and "freezes" were kernel panics with a broken-looking message. `panic.log` had the exact faulting instruction all along. Look there first.
- **Old Mac drivers assume Mac OS 9's memory map.** Anything that reads a hardware address from PCI config and uses it directly will crash under Mac OS X. Use `AAPL,address`.
- **Make experiments cheap.** Testing drivers from disk turned a flash per experiment into a file copy.
- **Don't change values without a reason.** The panel-control word change was a guess made while chasing the cable noise, and it ended up hanging Mac OS X.
- **Keep a way back.** After the 4.1.7 upgrade, every flash only touched the main image, so Apple's recovery image was always there. Along with dumps before and after, that made all the experimenting safe.

---

## 7. Tools

The scripts are described in [DEVELOPING.md](DEVELOPING.md#where-things-live).
