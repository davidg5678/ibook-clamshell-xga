#!/usr/bin/env python3
"""Independent verification of a patched clamshell XGA BootROM.

    python3 -I tools/verify_xga_rom.py input/iBook_FWUpdate_4.1.7.smi.bin out/clamshell_xga.bin

The first argument is the same input given to build_xga_rom.py (Apple's .smi or a
4.1.7f4 dump).

Re-derives everything from the two files only:
  * boot-block Adler-32 check re-implemented from the ROM's own routine (0x50C)
  * LZSS decoder re-implemented instruction-by-instruction from ROM 0x82D0
  * every byte that differs between original and patched ROM / OF image is
    accounted for; nothing outside the intended structures moved
  * FCode re-detokenized, PEF ndrv re-parsed, EDIDs re-validated
"""
import io, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R
import base_rom as B
import detok

fails = []


def check(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond:
        fails.append(msg)


def rom_adler(buf, start, length):
    """ROM 0x50C: r6/r7 sums, 5000-byte blocks of words then tail bytes, mod 65521."""
    s1, s2 = 1, 0
    p = start
    blocks, rem = divmod(length, 5000)
    for _ in range(blocks):
        for k in range(0, 5000, 4):
            w = buf[p:p + 4]; p += 4
            for b in w:
                s1 += b; s2 += s1
        s2 %= 65521; s1 %= 65521
    for _ in range(rem):
        s1 += buf[p]; s2 += s1; p += 1
    return ((s2 % 65521) << 16) | (s1 % 65521)


def rom_lzss(src, start, length):
    """Literal transcription of the ROM decoder at 0x82D0 (r3=src, r2=len)."""
    ring = bytearray(0x1000)          # 0x82E0..0x82F4: 0x400 words zeroed
    r5 = 0xfee
    r6 = 0
    r3 = start
    r2 = length
    out = bytearray()
    while True:
        cr2_ge = r6 >= 0x100
        cr1_lt = r2 < 1
        bit = r6 & 1
        r6 >>= 1
        if not cr2_ge:                   # need a new flag byte
            r6 = src[r3]; r3 += 1; r2 -= 1
            if cr1_lt:
                break
            bit = r6 & 1
            r6 = (r6 | 0xff00)
            cr1_lt = r2 < 1
            r6 >>= 1
        if bit:                          # literal
            c = src[r3]; r3 += 1; r2 -= 1
            ring[r5] = c; r5 = (r5 + 1) & 0xfff
            if cr1_lt:
                break
            out.append(c)
        else:                            # match
            hi = src[r3 + 1]; r7 = src[r3]; r3 += 2
            cr1_le = r2 <= 1
            r2 -= 2
            r7 |= (hi << 4) & 0xf00
            if cr1_le:
                break
            for _ in range((hi & 0xf) + 3):
                c = ring[r7]; r7 = (r7 + 1) & 0xfff
                out.append(c)
                ring[r5] = c; r5 = (r5 + 1) & 0xfff
    return bytes(out)


def ranges(idx, gap=16):
    out = []
    for x in idx:
        if out and x - out[-1][1] <= gap:
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


def main(orig_p, new_p):
    o, _ = B.load(orig_p)
    n = open(new_p, 'rb').read()
    print('== file')
    check(len(n) == 0x100000, f'size {len(n):#x}')

    print('== Adler-32 regions (ROM algorithm re-implementation)')
    for t, name in R.CSUM_TABLE.items():
        s, L = struct.unpack('>II', n[t:t + 8])
        stored = struct.unpack('>I', n[s + L - 4:s + L])[0]
        check(rom_adler(n, s, L - 4) == stored, f'{name:10s} {s:#07x}+{L:#x} = {stored:08x}')

    print('== images')
    imgs = {}
    for tag, base in R.IMAGES.items():
        off, ln = struct.unpack('>II', n[base + 0x20:base + 0x28])
        s = base + (off & ~1)
        imgs[tag] = rom_lzss(n, s, ln)
        old_end = base + 0x6c00 + 0x5d11b
        check(off & 1 == 1 and s + ln <= old_end and all(b == 0xff for b in n[s + ln:old_end]),
              f'image {tag}: stream {s:#x}+{ln:#x} ends {s + ln:#x} <= original end {old_end:#x}, gap FF-filled')
        check(R.lzss_decompress(n, s, s + ln) == imgs[tag], f'image {tag}: both LZSS decoders agree')
    check(imgs['A'] == imgs['B'], 'image A == image B')
    oo, ol = struct.unpack('>II', o[0x8020:0x8028])
    oimg = rom_lzss(o, 0x8000 + (oo & ~1), ol)
    img = imgs['A']
    check(len(img) == len(oimg) == 0x9f8f0, f'OF image size unchanged ({len(img):#x})')

    print('== ROM-level diff (outside compressed streams)')
    stream = set()
    for base in R.IMAGES.values():
        off = base + 0x6c00
        stream.update(range(off, off + ol))
    diffs = [i for i in range(0x100000) if o[i] != n[i] and i not in stream]
    allowed = {0x8024 + k for k in range(4)} | {0x80024 + k for k in range(4)} | \
              set(range(0x7fffc, 0x80000)) | set(range(0xffffc, 0x100000))
    check(set(diffs) <= allowed, f'only length fields + region checksums changed: {[hex(a) for a, b in ranges(diffs)]}')
    check(o[:0x8000] == n[:0x8000], 'boot block + sys-config (MAC/serial data) byte-identical')
    check(o[0x8000:0x8024] == n[0x8000:0x8024] and o[0x8028:0x8060] == n[0x8028:0x8060],
          'image A header identical apart from compressed length')

    print('== OF image diff')
    d = [i for i in range(len(img)) if img[i] != oimg[i]]
    blobs = R.find_ndrv_blobs(img)
    st, en, chunks = blobs[0]
    fc_lo, fc_hi = 0x63840, 0x63840 + 0x1d61
    outside = [i for i in d if not (fc_lo <= i < fc_hi or st <= i < en)]
    check(not outside, f'{len(d)} bytes changed, all inside ATI FCode [{fc_lo:#x},{fc_hi:#x}) or RageMobility_L ndrv [{st:#x},{en:#x})')
    fc = [i for i in d if fc_lo <= i < fc_hi]
    print('     FCode change runs:', ' '.join(f'{a:#x}-{b:#x}' for a, b in ranges(fc, 0)))

    print('== FCode')
    buf = io.StringIO()
    detok.detok(img, fc_lo, out=buf)
    first = buf.getvalue().splitlines()[0]
    hdr_chk, comp_chk = first.split('chk=')[1].split()[0], first.split('computed=')[1]
    check(hdr_chk == comp_chk, f'FCode header checksum valid ({first.strip()})')
    t = buf.getvalue()
    for needle in ('0x63f2f: lit 0x400', '0x63f38: lit 0x300', '0x63fa2: lit 0x7f00a7', '0x63fa8: lit 0x110284',
                   '0x63fae: lit 0x2ff0325', '0x63fb4: lit 0x60302', '0x63fd6: lit 0x1964', '0x63fe6: lit 0x400',
                   '0x63fec: lit 0x300', '0x64002: lit 0x2b', '0x64008: lit 0xffff', '0x6400e: 1', '0x63f5c: lit 0x30274'):
        check(needle in t, f'FCode: {needle}')
    check('tok_' not in t, 'FCode still detokenizes completely (no unknown tokens)')
    ob = io.StringIO(); detok.detok(oimg, fc_lo, out=ob)
    check(len(ob.getvalue().splitlines()) == len(t.splitlines()), 'FCode token count unchanged')

    print('== ndrv')
    omap = R.blob_offsets(chunks)
    pef_n = bytes(img[i] for i in omap)
    ost, oen, och = R.find_ndrv_blobs(oimg)[0]
    pef_o = bytes(oimg[i] for i in R.blob_offsets(och))
    check((st, en) == (ost, oen) and len(pef_n) == len(pef_o), f'ndrv blob position/length unchanged ({len(pef_n):#x})')
    pn, po = R.PEF(pef_n), R.PEF(pef_o)
    check(pn.secs == po.secs, 'PEF section headers identical')
    import make_b32_bundle as MB
    cn, co_ = pn.raw(0), po.raw(0)
    fixw = b''.join(struct.pack('>I', w) for w in MB.regbase_fix_words())
    check(cn[:0x3634] == co_[:0x3634] and cn[0x3698:] == co_[0x3698:] and cn[0x3634:0x3698] == fixw,
          'PEF code identical except the register-base routine at code+0x3634 (AAPL,address fix)')
    ln, lo_ = bytearray(pn.raw(2)), bytearray(po.raw(2))
    nl, ns = struct.unpack('>II', lo_[24:32]); so = 56 + 24 * nl
    weak_ok = all(ln[so + 4 * k] == lo_[so + 4 * k] | 0x80 for k in range(ns))
    for k in range(ns):
        ln[so + 4 * k] = lo_[so + 4 * k]
    check(weak_ok and ln == lo_, f'PEF loader section identical except all {ns} imports marked weak')
    check(pef_n[:0x10] + pef_n[0x14:pn.secs[2]['off']] == pef_o[:0x10] + pef_o[0x14:po.secs[2]['off']],
          'PEF container header + section table identical (except dateTimeStamp)')
    ts_n, ts_o = struct.unpack('>I', pef_n[0x10:0x14])[0], struct.unpack('>I', pef_o[0x10:0x14])[0]
    check(ts_o == 0x000146C7 and ts_n >= 0xBAF7BD88, f'PEF dateTimeStamp {ts_o:#010x} -> {ts_n:#010x} (passes Mac OS X ROM-ndrv age check)')
    dn, do = pn.data(1), po.data(1)
    check(len(dn) == pn.secs[1]['unpacked'], f'data section unpacks to {len(dn):#x}')
    dd = [i for i in range(len(dn)) if dn[i] != do[i]]
    print('     data-section change runs:', ' '.join(f'{a:#x}-{b:#x}' for a, b in ranges(dd, 0)))
    for k in range(12):
        r = 0x1eb4 + k * 0x5c
        nm = dn[r:r + 0x32].split(b'\0')[0].decode()
        key = dn[r + 0x32]
        mode, w, h, clk = struct.unpack('>IIII', dn[r + 0x34:r + 0x44])
        tid, ep = struct.unpack('>II', dn[r + 0x50:r + 0x58])
        reach = key in (0, 1, 2, 3, 4, 5, 6, 8)
        if reach:
            lcw = struct.unpack('>I', dn[r + 0x48:r + 0x4c])[0]
            lcw0 = struct.unpack('>I', do[r + 0x48:r + 0x4c])[0]   # panel-control word kept (fix 9)
            check((mode, w, h, clk, tid, lcw, dn[r + 0x58]) == (0x2b, 1024, 768, 6500, 0x2f, lcw0, do[r + 0x58]),
                  f'reachable panel key {key} {nm:22s} -> {w}x{h} {clk / 100:.2f} MHz mode {mode:#x} edid {ep:#x}')
    for e in (0x1b34, 0x1bb4, 0x1c34, 0x1cb4, 0x1d34, 0x1db4, 0x1e34):
        ed = dn[e:e + 128]
        check(sum(ed) % 256 == 0 and ' 1024x768 ' in R.edid_dtd_str(ed[54:72]),
              f'EDID@{e:#x} valid: {R.edid_dtd_str(ed[54:72])}')
    check(dn[0x5a0:0x5ad] == b'\x0cATY,RageM_Lp' and img[0x6552c:0x6553a] == b'\x12\x0cATY,RageM_Lp',
          'device name and driver nameInfoStr both stock ATY,RageM_Lp (keeps the Mac OS X VRAM quirk)')
    check(dn[0x598:0x59c] == b'mtej' and dn[0x5c0:0x5c4] == bytes.fromhex('09998000') and do[0x5c0:0x5c4] == bytes.fromhex('01006032'),
          'DriverDescription version raised 1.0b32 -> 9.9.9 final (outranks disk-based drivers)')
    ids = struct.unpack('>28H', dn[0xE18:0xE18 + 56]); pp, lists = 0xE54, []
    for i in range(28):
        n = struct.unpack('>I', dn[pp + 12:pp + 16])[0]; lists.append((pp, n)); pp += 16 + 8 * n
    for key in (0, 1, 2, 3, 4, 5, 6, 8):
        lp, n = lists[ids.index((key << 8) | 0xFF)]
        modes = dict(struct.unpack('>II', dn[lp + 16 + 8 * k:lp + 24 + 8 * k]) for k in range(n))
        check(modes.get(0x2B, 0) & 7 == 7, f'panel key {key}: mode list offers 1024x768 as valid/safe/default {{{", ".join(f"{m:#x}:{f:#x}" for m, f in modes.items())}}}')
    idmap = struct.unpack('>9H', dn[0x2646:0x2658])
    check(idmap == struct.unpack('>9H', do[0x2646:0x2658]), f'panel-ID sense map untouched {[hex(x) for x in idmap]}')

    print('\nRESULT:', 'ALL CHECKS PASSED' if not fails else f'{len(fails)} FAILURES')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
