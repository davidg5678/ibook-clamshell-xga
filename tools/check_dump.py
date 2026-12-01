#!/usr/bin/env python3
"""Say what an iBook G3 Clamshell's BootROM holds, from a 1 MB dump (e.g. made with flashrom).

    python3 -I tools/check_dump.py my_ibook_rom.bin

Reports the boot block, recovery image and main image builds, whether each is
Apple's stock 4.1.7f4 or this project's XGA image, and whether the Adler-32
checksums are valid.  Use it before flashing (is the machine on 4.1.7f4?) and
after (did the main image become the XGA image?).  Reads only; changes nothing.
"""
import hashlib, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R

KNOWN = {
    'boot block': (0x0, 0x3F00, {'b5e90f07a815ec36dc8b23148fd575ca424645e5': 'Apple stock 4.1.7f4'}),
    'recovery image': (0x8000, 0x80000, {'f67e2e56270cc795f53ebb0658791673a2f29cce': 'Apple stock 4.1.7f4'}),
    'main image': (0x80000, 0x100000, {'d488866819bacaf8c332a7cab688cc5020c163c8': 'Apple stock 4.1.7f4',
                                       '230b5f3ffe677d09bde208cd2f61effa6e079cb0': 'XGA 1024x768 (v1.0, fix 10)'}),
}
BUILD_AT = {'boot block': 0x4, 'recovery image': 0x8004, 'main image': 0x80004}


def main(path):
    rom = open(path, 'rb').read()
    if len(rom) != R.ROM_SIZE:
        sys.exit(f'{path}: {len(rom):#x} bytes, expected a 1 MB (0x100000) dump')
    ok = True
    for name, (a, b, known) in KNOWN.items():
        build = rom[BUILD_AT[name]:BUILD_AT[name] + 4].hex()
        what = known.get(hashlib.sha1(rom[a:b]).hexdigest(), 'unknown / modified')
        print(f'{name:15s} build {int(build[2:4], 16)}.{build[4]}.{build[5]}f{build[7]}  ->  {what}')
    for name, t, s, L, stored, calc in R.adler_regions(rom):
        good = stored == calc
        ok &= good
        print(f'checksum {name:10s} {"ok" if good else "BAD (stored %08x, calc %08x)" % (stored, calc)}')
    bb = rom[0x4:0x8].hex()
    if bb != '000417f4':
        print('\nThe boot block is not 4.1.7f4: install Apple\'s iBook Firmware Update 4.1.7 first (docs/FLASHING.md, step 1).')
    return 0 if ok else 1


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
