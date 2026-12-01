#!/usr/bin/env python3
"""Patch Mac OS X's ATI display-driver bundle for the XGA clamshell.

    python3 -I tools/patch_osx_atidriver.py <original ATIDriver> <patched ATIDriver> [--keep-name]

The file is /System/Library/Extensions/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver
(Mac OS X 10.4): 49 concatenated PEF ndrvs, each matched to a device by its
DriverDescription nameInfoStr.

This applies the ROM driver's panel changes (panel records, built-in EDIDs, P1
per-panel mode lists) to the bundle's RageMobility_L 1.0b58 ndrv, for testing
from disk.  Use --keep-name: the released firmware keeps the stock device name
ATY,RageM_Lp.  Without it the ndrv is renamed ATY,RageMXGA, as fixes 5-7 did.
Every PEF keeps its exact size and offset.  Not needed with the released firmware.

Bisection switches (for finding which change hangs Mac OS X):
    --skip=GROUPS   leave these change groups at Apple's values
    --only=GROUPS   apply only these groups
  groups: geom (mode ID, width, height, timing ID), clock (pixel clock),
          ctrl (panel-control word +0x48), edid (built-in EDID DTDs), lists (P1 mode lists)
"""
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R

OLD, NEW = b'ATY,RageM_Lp', b'ATY,RageMXGA'
XGA_DTD = bytes.fromhex('641900404100263018883600')


def put(buf, off, old, new, what):
    assert bytes(buf[off:off + len(old)]) == old, f'{what}: expected {old.hex()} at {off:#x}, found {bytes(buf[off:off+len(old)]).hex()}'
    buf[off:off + len(new)] = new
    print(f'    data+{off:#06x}  {old.hex():>16} -> {new.hex():<16} {what}')


GROUPS = ('geom', 'clock', 'ctrl', 'edid', 'lists')
FIELD_GROUP = {0x34: 'geom', 0x38: 'geom', 0x3c: 'geom', 0x40: 'clock', 0x50: 'geom', 0x48: 'ctrl'}


def main(src, dst, keep_name=False, skip=frozenset()):
    print('applying groups:', ', '.join(g for g in GROUPS if g not in skip) or '(none)')
    d = bytearray(open(src, 'rb').read())
    print('input', src, len(d), 'bytes, sha1', hashlib.sha1(d).hexdigest())
    starts = [i for i in range(0, len(d) - 12, 0x10) if d[i:i + 12] == b'Joy!peffpwpc']
    target = None
    for st in starts:
        p = R.PEF(bytes(d[st:]))
        for k, s in enumerate(p.secs):
            if s['kind'] == 2 and b'mtej\x00\x00\x00\x00\x0c' + OLD in p.data(k):
                target = (st, p, k)
    assert target, 'RageM_Lp ndrv not found'
    st, p, k = target
    sec = p.secs[k]
    data = p.data(k)
    print(f'RageM_Lp ndrv at file {st:#x}, data section packed {sec["packed"]:#x} -> {sec["unpacked"]:#x}')
    new = bytearray(data)

    dd = data.find(b'mtej\x00\x00\x00\x00\x0c' + OLD)
    print('  version', data[dd + 0x28:dd + 0x2c].hex())
    if not keep_name:
        put(new, dd + 9, OLD, NEW, 'nameInfoStr')
    else:
        print('  keeping nameInfoStr ATY,RageM_Lp (stock device name)')

    rb = data.find(b'Sharp 14.1",LVDS')
    for key in (3, 4, 5, 6, 8):
        r = rb + key * 0x5c
        assert data[r + 0x32] == key and data[r + 0x33] == 0xff
        nm = data[r:r + 0x32].split(b'\0')[0].decode()
        for fo, old, nv, what in ((0x34, 0x2a, 0x2b, 'mode ID'), (0x38, 800, 1024, 'width'), (0x3c, 600, 768, 'height'),
                                  (0x40, 4000, 6500, 'pixel clock'), (0x50, 0x2e, 0x2f, 'timing ID'),
                                  (0x48, 0x00830274, 0x00030274, 'panel-control word')):
            if FIELD_GROUP[fo] not in skip:
                put(new, r + fo, struct.pack('>I', old), struct.pack('>I', nv), f'{nm} {what}')
        ep = struct.unpack('>I', data[r + 0x54:r + 0x58])[0]
        if ep and 'edid' not in skip:
            assert data[ep:ep + 8] == bytes.fromhex('00ffffffffffff00')
            put(new, ep + 54, data[ep + 54:ep + 66], XGA_DTD, f'EDID@{ep:#x} DTD -> 1024x768@60')
            cs = (-sum(new[ep:ep + 127])) & 0xff
            put(new, ep + 127, data[ep + 127:ep + 128], bytes([cs]), f'EDID@{ep:#x} checksum')

    # P1 per-panel mode lists: ID table (28 halfwords) then lists 4 bytes later
    idt = data.find(struct.pack('>4H', 0x0221, 0x062b, 0x051e, 0x0114))
    ids = struct.unpack('>28H', data[idt:idt + 56])
    lp, lists = idt + 0x3c, []
    for i in range(28):
        n = struct.unpack('>I', data[lp + 12:lp + 16])[0]
        lists.append((lp, n)); lp += 16 + 8 * n
    for key in (3, 4, 5, 6, 8):
        idx = ids.index((key << 8) | 0xff)
        l0, n = lists[idx]
        assert n == 2
        if 'lists' in skip:
            continue
        put(new, l0 + 0x10, struct.pack('>IIII', 0x29, 0x403, 0x2a, 0x407), struct.pack('>IIII', 0x2a, 0x403, 0x2b, 0x407),
            f'panel key {key} mode list #{idx} -> 800/1024x768(default)')

    raw = R.repack_pidata(p.raw(k), data, new)
    assert len(raw) == sec['packed']
    o = st + sec['off']
    d[o:o + len(raw)] = raw
    # verify
    p2 = R.PEF(bytes(d[st:]))
    assert p2.data(k) == bytes(new) and p2.raw(0) == p.raw(0) and p2.secs == p.secs
    others_ok = all(d[s:s + 12] == b'Joy!peffpwpc' for s in starts)
    assert others_ok and len(d) == os.path.getsize(src)
    open(dst, 'wb').write(d)
    print('output', dst, 'sha1', hashlib.sha1(d).hexdigest(), '(same size, only the RageM_Lp data section changed)')


if __name__ == '__main__':
    opts = sys.argv[3:]
    skip = set()
    for o in opts:
        if o.startswith('--skip='):
            skip |= set(o[7:].split(','))
        elif o.startswith('--only='):
            skip |= set(GROUPS) - set(o[7:].split(','))
    assert skip <= set(GROUPS), f'unknown group in {skip}'
    main(sys.argv[1], sys.argv[2], keep_name='--keep-name' in opts, skip=frozenset(skip))
