#!/usr/bin/env python3
"""The stock iBook G3 clamshell BootROM 4.1.7f4, rebuilt from Apple's updater.

Every tool that needs "the original ROM" accepts either Apple's
"iBook Firmware Update 4.1.7" (the MacBinary .smi as downloaded) or a 1 MB dump
of a clamshell already running 4.1.7f4.  Both give byte-identical code regions:

    0x00000-0x03F00  boot block
    0x08000-0x100000 recovery image + main image

Outside those regions (test data, MAC address, NVRAM) a dump holds one machine's
data, which the XGA build never reads or changes; the updater-derived ROM has
0xFF there.

    python3 -I tools/base_rom.py iBook_FWUpdate_4.1.7.smi.bin out/stock_4.1.7f4.bin
"""
import hashlib, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import macpkg as M
import romlib as R

UPDATER_SHA1 = 'a3c3ab825a778cca322a93d3887d844cfcb37143'   # iBook Firmware Update 4.1.7 (.smi, MacBinary)
CODE_REGIONS = ((0x0, 0x3F00), (0x8000, 0x100000))
CODE_SHA1 = '421e68bbd9f61e8e32f6536f51f593cd0646dea0'      # sha1 over CODE_REGIONS of stock 4.1.7f4
SYSCONFIG = (0x3F00, 0x80)
SYSCONFIG_VARIANT = b'P1_05'


def code_sha1(rom):
    h = hashlib.sha1()
    for a, b in CODE_REGIONS:
        h.update(rom[a:b])
    return h.hexdigest()


def open_updater(smi):
    """MacBinary .smi -> (HFS volume bytes, HFS reader, {name: file record})."""
    dl, rl = struct.unpack('>II', smi[83:91])
    data = smi[128:128 + dl]
    ro = 128 + ((dl + 127) // 128) * 128
    res = M.parse_rsrc(smi[ro:ro + rl])
    vol, _ = M.ndif_extract(data, res[('bcem', 128)][1])
    h = M.HFS(bytes(vol))
    assert h.vname == 'iBook Firmware Update', h.vname
    return vol, h, {f['name']: f for f in h.files() if not f.get('dir')}


def rom_from_updater(smi):
    import build_updater as U
    _, h, files = open_updater(smi)
    fw = bytes(h.fork(files['iBook Firmware'], 'd'))
    P, hdr, secs = U.parse_fw(fw)
    assert hdr['bver'] == 0x000417f4, f"updater build {hdr['bver']:#x}, expected 4.1.7f4"
    rom = U.forth_build(fw, secs, hdr['fill'], None)       # boot block, recovery, main
    p = secs[3]['pos']                                     # sys-config variants: len, ?, name[12], data
    while True:
        mo = struct.unpack('>H', fw[p:p + 2])[0]
        assert mo, 'sys-config variant P1_05 not found'
        if fw[p + 4:p + 16].rstrip(b'\0') == SYSCONFIG_VARIANT:
            o, n = SYSCONFIG
            rom[o:o + n] = fw[p + 16:p + 16 + n]
            break
        p += mo
    return bytes(rom)


def load(path):
    """Path to Apple's .smi or to a 4.1.7f4 dump -> 1 MB stock ROM (checked)."""
    b = open(path, 'rb').read()
    if len(b) == R.ROM_SIZE:
        kind = 'ROM dump'
        rom = b
    else:
        kind = 'Apple updater'
        sha = hashlib.sha1(b).hexdigest()
        assert sha == UPDATER_SHA1, f'{path}: sha1 {sha}, not "iBook Firmware Update 4.1.7" (.smi, {UPDATER_SHA1})'
        rom = rom_from_updater(b)
    cs = code_sha1(rom)
    assert cs == CODE_SHA1, f'{path} ({kind}): code regions sha1 {cs}, not stock clamshell BootROM 4.1.7f4'
    for name, t, s, L, stored, calc in R.adler_regions(rom):
        assert stored == calc, f'{path}: {name} checksum bad'
    return rom, kind


if __name__ == '__main__':
    rom, kind = load(sys.argv[1])
    print(f'{sys.argv[1]}: {kind}, stock 4.1.7f4 code regions OK ({CODE_SHA1})')
    if len(sys.argv) > 2:
        open(sys.argv[2], 'wb').write(rom)
        print('wrote', sys.argv[2], 'sha1', hashlib.sha1(rom).hexdigest())
