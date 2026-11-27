#!/usr/bin/env python3
"""Put the ROM's RageMobility_L ndrv (1.0b32, as patched in an XGA ROM build) into
Mac OS X's ATIDriver bundle file, in place of Apple's 1.0b58, so the ROM driver can
be tested from disk (with a ROM whose own ndrv Mac OS X rejects as "too old").

    python3 -I tools/make_b32_bundle.py <xga ROM .bin> <original ATIDriver> <output ATIDriver> [--disable-control=7,11,...]

--fix-regbase: use the logical BAR0 address from AAPL,address (Mac OS X fix).
--disable-control: make these Control csCodes return controlErr (-17) instead of
running the driver's handler (bisecting which call hangs Mac OS X).

The bundle file is 49 PEF containers laid end to end on 16-byte boundaries.  The b32
container is shorter than b58's, so its loader section is padded with zeros to make
the container exactly as long as b58's: every other driver keeps its offset.
"""
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R


def rom_ndrv(rom_path):
    rom = open(rom_path, 'rb').read()
    hdr = R.IMAGES['B']                                  # main image = what boots
    off, ln = struct.unpack('>II', rom[hdr + 0x20:hdr + 0x28])
    c = hdr + (off & ~1)
    img = R.lzss_decompress(rom, c, c + ln)
    st, en, ch = R.find_ndrv_blobs(img)[0]
    assert b'RageMobility_L' in img[st - 0x40:st]
    return bytes(img[o] for o in R.blob_offsets(ch))


# b32 Control dispatcher (code 0x4bf0): csCode -> (offset of the 'bl handler', handler)
CONTROL_CASES = {0: (0x4ce0, 0x6004), 2: (0x4cf8, 0x616c), 3: (0x4d10, 0x626c), 4: (0x4d28, 0x6470),
                 5: (0x4d40, 0x6620), 6: (0x4d58, 0x67b8), 7: (0x4d70, 0x67e0), 8: (0x4d88, 0x6894),
                 9: (0x4da0, 0x6998), 10: (0x4db8, 0x61e8), 11: (0x4dd0, 0x6c40), 16: (0x4de8, 0x6bc0),
                 22: (0x4e00, 0x6d7c), 23: (0x4e18, 0x6de4), 25: (0x4e90, 0xae78), 28: (0x4e78, 0x6c38),
                 0x80: (0x4e30, 0x6e84), 0x84: (0x4e48, 0x6e9c), 0xc0: (0x4e60, 0x6eec)}
LI_R3_CONTROLERR = 0x3860ffef                              # li r3,-17


def disable_controls(pef, codes):
    p = R.PEF(pef)
    cs = p.secs[0]
    assert cs['kind'] == 0
    out = bytearray(pef)
    for c in codes:
        at, target = CONTROL_CASES[c]
        o = cs['off'] + at
        w = struct.unpack('>I', out[o:o + 4])[0]
        disp = w & 0x03fffffc
        assert w >> 26 == 18 and w & 3 == 1 and at + disp == target, f'csCode {c}: unexpected insn {w:08x} at {at:#x}'
        struct.pack_into('>I', out, o, LI_R3_CONTROLERR)
        print(f'  control csCode {c:#x}: bl {target:#x} at code+{at:#x} -> li r3,-17')
    return bytes(out)


def _bl(at, target):
    return 0x48000001 | ((target - at) & 0x03fffffc)


def regbase_fix_words():
    """New body for b32's register-base routine (code 0x3634, 25 insns).

    Apple's b32 returns BAR0 read from PCI config space (a PHYSICAL address).  Mac OS 9
    maps I/O 1:1 so that works; Mac OS X does not map it, and the first register read
    (CONFIG_CHIP_ID at base+0x7FFCE0) takes a data-access fault -> kernel panic.
    Tiger's 1.0b58 instead returns the LOGICAL address from the AAPL,address property.
    New code: RegistryPropertyGet(entry, "AAPL,address", buf[0x28], &size); on success
    return buf[0] (BAR0's logical address), else fall back to the old config-space read.
    """
    A = 0x3634
    w = [0x7c0802a6,              # mflr  r0
         0x90010008,              # stw   r0,8(r1)
         0x9421ff70,              # stwu  r1,-0x90(r1)
         0x906100a8,              # stw   r3,0xa8(r1)        save RegEntryID*
         0x38000028,              # li    r0,0x28
         0x9001003c,              # stw   r0,0x3c(r1)        size = 0x28
         0x38820568,              # addi  r4,r2,0x568        "AAPL,address"
         0x38a10040,              # addi  r5,r1,0x40         buf
         0x38c1003c,              # addi  r6,r1,0x3c         &size
         None,                    # bl    RegistryPropertyGet (glue 0xfca8)
         0x80410014,              # lwz   r2,0x14(r1)
         0x2c030000,              # cmpwi r3,0
         None,                    # beq   load
         0x806100a8,              # lwz   r3,0xa8(r1)        fallback: config BAR0
         0x38800010,              # li    r4,0x10
         0x38a10040,              # addi  r5,r1,0x40
         None,                    # bl    ExpMgrConfigReadLong (glue 0xfc90)
         0x80410014,              # lwz   r2,0x14(r1)
         0x80610040,              # load: lwz r3,0x40(r1)
         0x80010098,              # lwz   r0,0x98(r1)
         0x38210090,              # addi  r1,r1,0x90
         0x7c0803a6,              # mtlr  r0
         0x4e800020,              # blr
         0x60000000, 0x60000000]  # nop (pad to the old 25 insns)
    w[9] = _bl(A + 9 * 4, 0xfca8)
    w[12] = 0x41820000 | ((A + 18 * 4) - (A + 12 * 4))        # beq +0x18 -> load
    w[16] = _bl(A + 16 * 4, 0xfc90)
    assert len(w) == 25
    return w


REGBASE_OLD_SHA = None


def fix_regbase(pef):
    p = R.PEF(pef)
    cs = p.secs[0]
    out = bytearray(pef)
    o = cs['off'] + 0x3634
    old = bytes(out[o:o + 100])
    # sanity: old body = config read of offset 0x10 via glue 0xfc90, and glues as expected
    assert struct.unpack('>I', old[0x28:0x2c])[0] == 0x38800010 and struct.unpack('>I', old[0x30:0x34])[0] == _bl(0x3664, 0xfc90), 'unexpected 0x3634 body'
    assert struct.unpack('>I', out[cs['off'] + 0x3070:cs['off'] + 0x3074])[0] == _bl(0x3070, 0xfca8), 'glue 0xfca8 is not the AAPL,address getter'
    assert pef[p.secs[1]['off']:] and b'AAPL,address' == R.PEF(pef).data(1)[0x568:0x574]
    for i, wd in enumerate(regbase_fix_words()):
        struct.pack_into('>I', out, o + 4 * i, wd)
    print('  register base routine (code+0x3634): BAR0 from config space -> AAPL,address[0] (logical)')
    return bytes(out)


def clen(pef):
    p = R.PEF(pef)
    return max(s['off'] + s['packed'] for s in p.secs)


def main(rom_path, src, dst, disable=(), regbase=False):
    b32 = rom_ndrv(rom_path)
    if regbase:
        b32 = fix_regbase(b32)
    if disable:
        b32 = disable_controls(b32, disable)
    L32 = clen(b32)
    b32 = b32[:L32]
    d = bytearray(open(src, 'rb').read())
    starts = [i for i in range(0, len(d) - 12, 0x10) if d[i:i + 12] == b'Joy!peffpwpc']
    slot = None
    for i, st in enumerate(starts):
        p = R.PEF(bytes(d[st:]))
        if any(s['kind'] == 2 and b'\x0cATY,RageM_Lp' in p.data(k) for k, s in enumerate(p.secs)):
            slot = (i, st)
    i, st = slot
    nxt = starts[i + 1] if i + 1 < len(starts) else len(d)
    L58 = clen(bytes(d[st:]))
    print(f'b58 slot at {st:#x}, container {L58:#x}, next container at {nxt:#x}')
    print(f'b32 container {L32:#x}')
    assert L32 <= L58
    # pad: grow the last section (the loader) so the container length equals b58's.
    # PEF section header (28 bytes): name, defaultAddress, totalLength, unpackedLength,
    # containerLength, containerOffset, kind, share, align, reserved.
    nsec = struct.unpack('>H', b32[32:34])[0]
    new = bytearray(b32)
    secs = []
    for k in range(nsec):
        so = 40 + 28 * k
        tot, unp, pk, coff = struct.unpack('>IIII', new[so + 8:so + 24])
        secs.append((coff, so, new[so + 24], tot, unp, pk))
    # Rebuild the container: sections in their current order except the loader moves
    # to the end and takes the padding.  Section contents are copied unchanged; the
    # loader refers to sections by index and to its own contents by relative offsets.
    order = sorted(secs)                                    # by container offset
    ld = [x for x in order if x[2] == 4]
    assert len(ld) == 1
    order = [x for x in order if x[2] != 4] + ld
    first = order[0][0]
    body = bytearray(new[:first])
    pos = first
    for coff, so, kind, tot, unp, pk in order:
        while len(body) % 16:
            body.append(0)
        noff = len(body)
        body += new[coff:coff + pk]
        struct.pack_into('>I', body, so + 20, noff)            # containerOffset
    pad = L58 - len(body)
    assert pad >= 0
    coff, so, kind, tot, unp, pk = ld[0]
    struct.pack_into('>III', body, so + 8, tot + pad, unp + pad, pk + pad)
    body += b'\0' * pad
    new = body
    assert clen(bytes(new)) == L58
    p_old, p_new = R.PEF(b32), R.PEF(bytes(new))
    for k in range(nsec):
        if p_old.secs[k]['kind'] != 4:
            assert p_old.raw(k) == p_new.raw(k)
    d[st:st + L58] = new
    assert all(d[s:s + 12] == b'Joy!peffpwpc' for s in starts)
    open(dst, 'wb').write(d)
    dd = R.PEF(bytes(d[st:])).data(1)
    i0 = dd.find(b'\x0cATY,RageM_Lp')
    print(f'  version in slot: {dd[i0 + 0x1f:i0 + 0x23].hex()}  PEF date {struct.unpack(">I", d[st + 0x10:st + 0x14])[0]:#010x}')
    print('output', dst, len(d), 'bytes, md5', hashlib.md5(d).hexdigest())


if __name__ == '__main__':
    dis = []
    for a in sys.argv[4:]:
        if a.startswith('--disable-control='):
            dis = [int(x, 0) for x in a.split('=', 1)[1].split(',')]
    main(*sys.argv[1:4], disable=dis, regbase='--fix-regbase' in sys.argv[4:])
