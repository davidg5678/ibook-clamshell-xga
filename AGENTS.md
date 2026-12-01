# AGENTS.md

Orientation for AI coding agents, and anyone else, working on this repository: a patched BootROM that makes the iBook G3 clamshell drive a 1024×768 panel. Read [README.md](README.md) first, then [docs/DEVELOPING.md](docs/DEVELOPING.md). [docs/WRITEUP.md](docs/WRITEUP.md) is the technical reference: ROM layout, how the driver picks panels, and every change with its offset.

## Build and check

```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin --diskdrv
```

This needs Apple's *iBook Firmware Update 4.1.7* in `input/` (SHA-1 `a3c3ab82…`; see the README). It builds, runs the independent verifier, packages, and compares everything with `SHA1SUMS`. A firmware change you didn't intend shows up as a hash mismatch. A firmware change you did intend means updating `SHA1SUMS` and explaining it in the commit.

## Rules

- **Always `python3 -I`.** The tools use only the standard library; `tools/ppcdis.py` also needs capstone.
- **Every edit is same-size and in place, and asserts the old bytes** (`put()` in `build_xga_rom.py`). The Open Firmware image and the driver's PEF container must never change length. Don't add an edit without an old-bytes check and a log line.
- **Teach `verify_xga_rom.py` about any new change.** It must still prove that nothing else moved.
- **Packages flash only the main image** (`safe` mode). Never change that default: Apple's recovery image is every user's way back.
- **Never commit Apple binaries or personal data.** That means ROM dumps (they hold a MAC address and NVRAM), Apple's updater, Tiger's `ATIDriver`, built packages, photos and logs. `input/`, `out/` and `private/` are git-ignored for this reason.
- **Know which offsets you're in.** FCode offsets are in the *decompressed* OF image; ndrv data offsets are in the *unpacked* pidata section; ndrv code offsets are relative to the code section at container `+0x5C0`. See DEVELOPING.md.
- **Changes are tested on real hardware by a person.** When you propose a test, say exactly what to run on the iBook and what result tells what. Prefer scripts (`ibook/xga.sh`, `ibook/xga_check.sh`) to long typed commands, and prefer testing from disk (DEVELOPING.md, "Testing driver changes without reflashing") to a flash per experiment.

## Where things stand

- v1.0 ("fix 10") works: Open Firmware, Mac OS 9 and Mac OS X 10.4 run at 1024×768 from the ROM alone.
- The open problems, with what is already known and the next test for each, are in DEVELOPING.md under "Open problems". The main one is Mac OS X sleep/wake.
