# iBook G3 clamshell: XGA (1024×768) panel upgrade

Patches to the iBook G3 clamshell's NewWorld BootROM (`PowerBook2,1`, ATI Rage Mobility-L) so it drives a **Samsung LTN121X1-L02 12.1" XGA** panel natively. The patched firmware is installed with a modified copy of **Apple's own Mac OS 9 firmware updater**.

| | Status (2026-11-27) |
|---|---|
| Open Firmware / startup screen | ✅ 1024×768 |
| Mac OS 9 | ✅ 1024×768, millions of colours, acceleration |
| Mac OS X 10.4 | ❌ In progress. Fix 7 got the ROM driver accepted; the rename then broke Mac OS X's VRAM quirk (power-off at login). Fix 8 (stock name + 2026 timestamp) is flashed and **still powers off at login**; under investigation. |
| Panther / Leopard | Untested. The aim is a ROM-only fix that covers them. |

## Documents

- **[CONTEXT_DUMP.md](CONTEXT_DUMP.md):** complete context for resuming in a new chat. **Start here.**
- **[HANDOFF.md](HANDOFF.md):** current state, the next step, open questions and rebuild commands.
- **[docs/WRITEUP.md](docs/WRITEUP.md):** the full story and technical reference: ROM format, how the driver picks panels and modes, Apple's updater internals, every change made, mistakes and lessons.
- [ibook_g3_clamshell_xga_resolution_upgrade_handoff.md](ibook_g3_clamshell_xga_resolution_upgrade_handoff.md): the original brief. **Superseded**; most of its assumptions turned out not to apply (see the writeup, §3).
- `Configblk_2.5.15-1.pdf`: Apple's Sys-Config block reference.

## Layout

```
original/                          ROM dumps, SANITIZED (MAC + serials masked; see HANDOFF.md)
  clamshellmacrom.hex              4.1.7f4 dump from ANOTHER clamshell (patch base; matches Apple's 4.1.7 updater payload)
  ibook_3.1.2f4_before_flash.bin   this iBook as shipped (BootROM 3.1.2f4); joevt dump
  ibook_after_safe_flash.bin       after flash 1 (mixed 3.1.2/4.1.7); joevt dump
  snow41macrom.hex                 dual-USB "Snow" iBook ROM (not useful: different GPU)
private/                           (git-ignored) pristine dumps, raw logs, photo
iBook_FWUpdate_4.1.7.smi.bin       Apple's iBook Firmware Update 4.1.7 (source of the updater packages)
out/
  clamshell_xga.bin                current patched 1 MB ROM image (+ _build.log listing every byte edit)
  xga_fix6_main_only/              NEXT TO FLASH (fix 8): 4.1.7f5, main image only, stock device name + 2026 PEF timestamp
  full_4.1.7_xga/                  one-step 3.1.2 -> 4.1.7 + XGA (genuine Apple flow, all regions)
  restore_stock_4.1.7/             put Apple's stock 4.1.7 back (patched app accepts a same-version reinstall)
  osx_driver/ATIDriver             fallback: patched Mac OS X 10.4 ATIDriver bundle executable
osx commands results/              ioreg dumps (sanitized), Tiger's original ATIDriver
tools/                             build / verify / package scripts (see writeup §7)
docs/WRITEUP.md
HANDOFF.md
```

## Quick start

Build and verify the ROM image:

```bash
python3 -I tools/build_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin
```
```bash
python3 -I tools/verify_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin
```

To flash, follow the procedure in [HANDOFF.md](HANDOFF.md). The short version:
1. Boot Mac OS 9 from the internal disk and connect AC power.
2. Run the patched *iBook Firmware Updater* from a package in `out/`.
3. Start up holding **Command + Power** until the long tone, and let it finish.

The packages flash **only the main image**. If something goes wrong, Command + Power to the long tone boots Apple's untouched 4.1.7 recovery image.

## Hardware lesson

LVDS at 65 MHz (about 455 Mbit/s per pair) is far less forgiving than the stock 40 MHz. A hand-wired adapter harness produced speckle and horizontal streaks that looked like a driver bug. A **shielded harness with tightly twisted pairs** fixed it completely.
