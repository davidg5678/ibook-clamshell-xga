#!/usr/bin/env python3
"""Make a full 1 MB flash image for an external programmer: your own ROM dump with the
XGA main image dropped in.

    python3 -I tools/make_flash_image.py my_dump.bin clamshell_xga_v1.0_main.bin my_xga_flash.bin

The second argument is the XGA main image (the 512 KB release file) or any full XGA
ROM build (out/clamshell_xga.bin); only 0x80000-0xFFFFF is taken from it.  Everything
else (boot block, sys-config, your MAC address, NVRAM, recovery image) stays exactly
as in your dump.  The main image carries its own Adler-32, so nothing else changes.

The dump must have a 4.1.7f4 boot block: the XGA main image is built against it.
Programming the result is the same as what the XGA updater package does, without
Mac OS 9.
"""
import hashlib, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R

MAIN = (0x80000, 0x100000)


def main(dump_p, xga_p, out_p):
    dump = bytearray(open(dump_p, 'rb').read())
    assert len(dump) == R.ROM_SIZE, f'{dump_p}: {len(dump):#x} bytes, expected a 1 MB dump'
    assert dump[4:8].hex() == '000417f4', f'{dump_p}: boot block {dump[4:8].hex()}, not 4.1.7f4 (install Apple\'s 4.1.7 update first)'
    x = open(xga_p, 'rb').read()
    a, b = MAIN
    if len(x) == R.ROM_SIZE:
        x = x[a:b]
    assert len(x) == b - a, f'{xga_p}: {len(x):#x} bytes, expected the 512 KB main image or a 1 MB ROM'
    dump[a:b] = x
    for name, t, s, L, stored, calc in R.adler_regions(dump):
        assert stored == calc, f'{name} checksum bad in the result'
    open(out_p, 'wb').write(dump)
    print(f'wrote {out_p}: your dump with main image sha1 {hashlib.sha1(x).hexdigest()}; checksums ok')
    print(f'  image sha1 {hashlib.sha1(dump).hexdigest()}')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
