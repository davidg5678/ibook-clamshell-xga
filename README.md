# iBook G3 clamshell: native 1024×768 (XGA) panel

A patched BootROM that makes the original iBook G3 clamshell (`PowerBook2,1`, ATI Rage Mobility-L) drive a **12.1" 1024×768 LVDS panel** natively, in Open Firmware, Mac OS 9 and Mac OS X. It's installed with a modified copy of **Apple's own Mac OS 9 firmware updater**, and only the main firmware image is rewritten: Apple's recovery image stays as a fallback.

| | Status (v1.0, "fix 10") |
|---|---|
| Startup screen / Open Firmware | ✅ 1024×768 |
| Mac OS 9.1–9.2.2 | ✅ 1024×768, millions of colours, QuickDraw 3D/RAVE acceleration |
| Mac OS X 10.4 Tiger | ✅ 1024×768, 32-bit, 2D acceleration, from the ROM driver alone (Apple's stock drivers on disk) |
| Mac OS X sleep/wake | ❌ **the machine doesn't wake** (it ends up off). Turn sleep off; see [known issues](#known-issues) |
| Panther / Leopard | Untested; the fix is ROM-only, so it should carry over |

Tested on one machine: an original iBook (BootROM 3.1.2f4 as shipped, updated to 4.1.7f4) with a Samsung **LTN121X1-L02** panel. Use it at your own risk (see [License](#license)).

## Documentation

- **[docs/FLASHING.md](docs/FLASHING.md):** step by step, from a stock iBook to 1024×768, including how to undo it.
- **[docs/HARDWARE.md](docs/HARDWARE.md):** the panel, the LVDS wiring, and why the harness matters at 65 MHz.
- **[docs/WRITEUP.md](docs/WRITEUP.md):** the full story and technical reference: how the NewWorld BootROM and the Rage driver work, every change and why, the Mac OS X debugging, mistakes and lessons.
- **[docs/DEVELOPING.md](docs/DEVELOPING.md):** building, verifying, testing drivers without reflashing, and the open problems.
- **[docs/SSH_TO_OLD_MACS.md](docs/SSH_TO_OLD_MACS.md):** SSH from a current Mac into Tiger.
- **[AGENTS.md](AGENTS.md):** a short orientation for AI coding agents (and people) working on the code.

## Quick start

**Get the package.** Either download it from this repository's [Releases](../../releases), or build it. Building needs Python 3 and Apple's *iBook Firmware Update 4.1.7* (`iBook_FWUpdate_4.1.7.smi.bin`, SHA-1 `a3c3ab825a778cca322a93d3887d844cfcb37143`; one copy is at [Macintosh Repository](https://www.macintoshrepository.org/34363-ibook-firmware-update-4-1-7)):

```bash
mkdir -p input && cp ~/Downloads/iBook_FWUpdate_4.1.7.smi.bin input/
```
```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin
```

The build is deterministic. It checks every output against [SHA1SUMS](SHA1SUMS) and writes the flashable package to `out/xga_package/`.

**Flash it** from Mac OS 9 on AC power, on a machine already running BootROM 4.1.7f4. The short version is below; read [FLASHING.md](docs/FLASHING.md) before doing it:
1. Run the patched *iBook Firmware Updater* from the package.
2. Shut down. Start up holding **Command + Power** until the long tone, and let the progress bar finish.
3. When the updater says "firmware was not updated", click **Cancel**. That message is expected.

## What it changes

All edits are same-size, in place, and checked against the original bytes. Details are in [WRITEUP.md §2](docs/WRITEUP.md#2-what-the-firmware-changes).

- **Open Firmware display FCode:** the panel is 1024×768 with VESA timing at 65 MHz, so the startup screen and early boot run at XGA.
- **Mac OS display driver** (`RageMobility_L` in ROM):
  - every 12.1" panel record and built-in EDID is 1024×768;
  - the 12.1" mode lists offer 800×600 and 1024×768 (default);
  - the driver version is 9.9.9 with a 2026 date, so both Mac OS 9 and Mac OS X prefer it over the drivers on disk;
  - the register base comes from the logical address, so the driver works under Mac OS X.
- **Updater:** flashes only the main image. It accepts a same-version update and is presented as 4.1.7f5.

## Repository layout

```
tools/        build, verify, package and analysis scripts (Python 3, standard library)
ibook/        scripts that run on the iBook (Mac OS X health check, single-user test helper)
docs/         flashing guide, hardware notes, writeup, developer guide
SHA1SUMS      expected hashes of the input and every build output
input/        (git-ignored) Apple files you supply
out/          (git-ignored) build output
```

## Known issues

- **Mac OS X sleep doesn't wake.** After Sleep the machine ends up off. Set Energy Saver to never sleep, and avoid Apple menu → Sleep. It isn't yet known whether the XGA changes cause this or whether this machine never woke under Mac OS X. Help is welcome: see [DEVELOPING.md](docs/DEVELOPING.md#open-problems).
- **First Mac OS X start after flashing** may need a PRAM reset (Command-Option-P-R at the chime).
- **OpenGL under Tiger is software-only.** Tiger has no OpenGL driver for this chip; 2D acceleration works.
- **Mac OS 9 on v1.0** was last fully verified on the build before it (fix 8). The two Mac OS X fixes also change the Mac OS 9 driver, so a recheck is pending.

## Credits

- Apple, for the firmware, the updater and the drivers this builds on. None of Apple's code is in this repository.
- joevt, for the Mac OS 9 ROM dumping tool used throughout.
- The reverse engineering, tools and documentation were done with Claude (Anthropic) working alongside the project's owner.

## License

The code and documentation in this repository are under the [MIT License](LICENSE). Apple's firmware, updater and drivers are Apple's and aren't covered by it; the build reads them from the copy of Apple's updater you supply. Flashing firmware can leave a machine unbootable. The procedure here keeps Apple's recovery image intact, but you use it at your own risk.
