#!/usr/bin/env python3
"""Emulate Apple's Forth build-image/update-firmware for a (modified) 4.1.7
"iBook Firmware" file against a dump of the iBook's current ROM, and write the
ROM image the chip will hold afterwards.

    python3 -I tools/predict_full_update.py "out/full_4.1.7_xga/iBook Firmware.bin" \
        original/ibook_after_safe_flash.bin out/full_4.1.7_xga/expected_rom_after_update.bin [safe|full]
"""
import hashlib, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R


def main(fwbin, cur_p, out_p, mode='full'):
    d = open(fwbin, 'rb').read()
    fw = d[128:128 + struct.unpack('>I', d[83:87])[0]]
    cur = open(cur_p, 'rb').read()
    assert zlib.adler32(fw[:-4], 1) & 0xffffffff == struct.unpack('>I', fw[-4:])[0], 'file checksum'
    P = 0
    while 32 <= fw[P] < 127 or fw[P] in (9, 10, 13):
        P += 1
    fill = fw[P + 18]
    secs = [struct.unpack('>BBHIIIII', fw[P + 20 + 24 * i:P + 44 + 24 * i]) for i in range(fw[P + 19])]
    pid, pidx, rev = struct.unpack('>H', cur[0x3f02:0x3f04])[0], struct.unpack('>H', cur[0x3f06:0x3f08])[0], cur[0x3f13]

    def pick(pos):
        res, p = None, pos
        while True:
            mo = struct.unpack('>H', fw[p:p + 2])[0]
            if not mo:
                return res
            dd = fw[p + 16:p + mo]
            vp = struct.unpack('>H', dd[2:4])[0]          # Forth: m-sz+2 w@ dup prod-id = swap prod-idx = or
            if (vp == pid or vp == pidx) and dd[0x13] == rev:
                res = (p + 16, fw[p + 4:p + 16].rstrip(b'\0').decode())
            p += mo
    t = bytearray([fill]) * 0x100000
    good = True
    for i, (typ, fl, _r, pos, off, size, act, ck) in enumerate(secs):
        r = None
        if fl & 0x80 and fl & 2:
            r = pick(pos)
            print('  sys-config variant:', r[1] if r else 'none (keep current)')
            fl &= ~0x84 if r else ~0x82
        if fl & 2:
            t[off:off + size] = fw[r[0]:r[0] + size]
            ck = struct.unpack('>I', t[off + size - 4:off + size])[0]
        if fl & 0x80:
            t[off:off + act] = fw[pos:pos + act]
        if fl & 4:
            t[off:off + size] = cur[off:off + size]
            ck = struct.unpack('>I', t[off + size - 4:off + size])[0]
        if fl & 1:
            c = zlib.adler32(bytes(t[off:off + size - 4])) & 0xffffffff
            t[off + size - 4:off + size] = struct.pack('>I', c)
            good &= (c == ck)
    assert good, 'good-image? would be false'
    text = fw[:P].decode('latin1')
    plan = [l.split()[0] for l in text.split('\r') if l.rstrip().endswith('flash-BootROM') and not l.startswith(('\\', ':'))]
    where = {'sboot': (0x80000, 0x80000), 'sbb': (0, 0x4000), 'snv': (0x4000, 0x4000), 'srec': (0x8000, 0x78000)}
    final = bytearray(cur)
    for name in plan:
        o, n = where[name]
        final[o:o + n] = t[o:o + n]
    print('  flashes:', ', '.join(plan))
    for n, _t, s, L, st, calc in R.adler_regions(final):
        print(f'  adler32 {n:10s} {"ok" if st == calc else "BAD"}')
        assert st == calc
    print('  MAC kept:', final[0x3f80:0x3f88] == cur[0x3f80:0x3f88], ' NVRAM kept:', final[0x4000:0x8000] == cur[0x4000:0x8000])
    print('  boot block build', final[4:8].hex(), ' recovery build', final[0x8004:0x8008].hex(), ' main build', final[0x80004:0x80008].hex())
    open(out_p, 'wb').write(final)
    print('  wrote', out_p, 'sha1', hashlib.sha1(final).hexdigest())
    return final


if __name__ == '__main__':
    main(*sys.argv[1:5])
