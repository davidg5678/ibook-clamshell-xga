# AGENTS.md

Notes for AI coding agents (and anyone else) working on this repo. It's a patched boot ROM that lets the iBook G3 Clamshell drive a 1024×768 panel. Start with [README.md](README.md), then [docs/DEVELOPING.md](docs/DEVELOPING.md). [docs/WRITEUP.md](docs/WRITEUP.md) has the deep detail: the ROM layout, how the driver picks a panel, and every change with its offset.

## Building

```bash
python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin --diskdrv
```

You need Apple's *iBook Firmware Update 4.1.7* in `input/` (see the README for where to get it). The script builds everything, runs the verifier, and checks the results against `SHA1SUMS`. If a hash changes and you didn't mean to change the firmware, something's wrong. If you did mean to, update `SHA1SUMS` and explain why in the commit.

## Things to keep in mind

- Run Python as `python3 -I`. Only the standard library is needed (plus capstone for `tools/ppcdis.py`).
- Keep ROM edits the same size by default. Resizing an FCode image is possible but untried here, and it means fixing up links, lengths and checksums (see DEVELOPING.md), so ask before doing it. Every edit checks the old bytes first (`put()` in `build_xga_rom.py`). Keep it that way, and log each edit.
- If you add a change, teach `verify_xga_rom.py` about it, so it can still prove nothing else moved.
- Packages only ever flash the main image. Don't change that: Apple's recovery image is everyone's way back.
- Don't commit Apple's files or anything personal: ROM dumps (they contain a MAC address), Apple's updater, Tiger's `ATIDriver`, built packages, photos, logs. That's why `input/`, `out/` and `private/` are ignored.
- Watch which kind of offset you're looking at. FCode offsets are into the decompressed Open Firmware image, and driver offsets are into the unpacked data or the code section. DEVELOPING.md explains this.
- Testing happens on real hardware, done by a person. When you suggest a test, say exactly what to run on the iBook and what each result would tell you. Prefer the scripts in `ibook/` over long typed commands, and prefer testing drivers from disk over reflashing (DEVELOPING.md covers how).

## Where things stand

v1.0 works: the startup screen, Mac OS 9 and Mac OS X 10.4 all run at 1024×768 from the ROM alone. Mac OS X sleep doesn't wake on the test machine, which is probably that machine rather than the ROM. The list of what's left, with what's known and the next test for each, is in DEVELOPING.md under "What's left".
