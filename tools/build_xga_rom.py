#!/usr/bin/env python3
"""Build an XGA (1024x768) BootROM for the iBook G3 clamshell (Rage Mobility, 4 MB).

    python3 -I tools/build_xga_rom.py original/clamshellmacrom.hex out/clamshell_xga.bin

What it changes (all same-size, in place; every edit asserts the old bytes):

 1. Open Firmware ATI FCode (node ATY,RageM_Lp, FCode 1.69) -- boot-time panel
    setup used for the boot screen / OF console / early OS X boot:
      panel native size 800x600 -> 1024x768, mode table entry 0 -> VESA
      1024x768@60 CRTC values, pixel clock 40.00 -> 65.00 MHz, mode ID
      0x2a -> 0x2b, the 640x480 secondary entry disabled (ID 0xFFFF, count 1).
      FCode header checksum recomputed.

 2. Mac OS ndrv "RageMobility_L 1.0b32" (used by Mac OS 9 and Mac OS X):
      every 12.1" panel record the driver can select from the panel-ID lines
      (Sharp/Samsung/Sanyo/IBM/LG 12.1") becomes a 1024x768 / 65 MHz panel
      (mode 0x2b, timing ID 0x2f), matching Apple's own 14.1" XGA records.
      Their built-in EDIDs get a VESA 1024x768@60 detailed timing and a valid
      checksum.  The 14.1" XGA records are already correct and untouched.

 3. LZSS-recompresses the OF image, writes it to both image A and B, updates
    the compressed length, and recomputes the Adler-32 region checksums.
"""
import hashlib, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib as R

ORIG_SHA1 = 'b93e79e1a56e694fee9c8516781436c829d56a40'   # 4.1.7f4 donor dump, MAC masked (pristine: 13fcfba5...0254)
log_lines = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s)
    log_lines.append(s)


def put(buf, off, old, new, what):
    old = bytes.fromhex(old) if isinstance(old, str) else old
    new = bytes.fromhex(new) if isinstance(new, str) else new
    assert len(old) == len(new), what
    cur = bytes(buf[off:off + len(old)])
    assert cur == old, f'{what}: expected {old.hex()} at {off:#x}, found {cur.hex()}'
    buf[off:off + len(new)] = new
    log(f'    {off:#07x}  {old.hex():>12} -> {new.hex():<12} {what}')


def lit(v):            # FCode b(lit) <32-bit>
    return bytes([0x10]) + struct.pack('>I', v)


# --------------------------------------------------------------------------
# 1. Open Firmware ATI FCode
# --------------------------------------------------------------------------
FCODE_HDR = 0x63840          # start1 header of the ATY,RageM_Lp FCode

# VESA 1024x768@60: 65 MHz, htotal 1344 (hfp 24, hsync 136), vtotal 806 (vfp 3, vsync 6)
# Mach64 CRTC encodings, using the same conventions as Apple's 800x600 entry
# (h sync start +10 px pipeline compensation: char 0x84 + 2 px delay):
H_TOTAL_DISP = ((1024 // 8 - 1) << 16) | (1344 // 8 - 1)       # 0x007f00a7
H_SYNC_STRT_WID = (136 // 8) << 16 | (2 << 8) | 0x84           # 0x00110284
V_TOTAL_DISP = ((768 - 1) << 16) | (806 - 1)                   # 0x02ff0325
V_SYNC_STRT_WID = (6 << 16) | (768 + 3 - 1)                    # 0x00060302


def patch_fcode(img):
    log('\n[1] OF ATI FCode @ %#x' % FCODE_HDR)
    hdr = img[FCODE_HDR:FCODE_HDR + 8]
    assert hdr[0] == 0xf1
    chk, ln = struct.unpack('>HI', hdr[2:8])
    assert sum(img[FCODE_HDR + 8:FCODE_HDR + ln]) & 0xffff == chk, 'FCode checksum mismatch before patch'
    P = lambda off, old, new, what: put(img, off, old, new, what)
    P(0x63f2f, lit(0x320), lit(0x400), 'panel native width   (value t89f)')
    P(0x63f38, lit(0x258), lit(0x300), 'panel native height  (value t8a0)')
    crtc_old = [0x00630083, 0x0010026a, 0x02570273, 0x00040258,      # 800x600 native
                0x004f006f, 0x00100256, 0x01df01fb, 0x000401e0]      # 640x480 expanded
    crtc_new = [H_TOTAL_DISP, H_SYNC_STRT_WID, V_TOTAL_DISP, V_SYNC_STRT_WID] * 2
    names = ['H_TOTAL_DISP', 'H_SYNC_STRT_WID', 'V_TOTAL_DISP', 'V_SYNC_STRT_WID']
    for k in range(8):
        P(0x63fa2 + 6 * k, lit(crtc_old[k]), lit(crtc_new[k]), f'CRTC mode{k // 4} {names[k % 4]} (t8ab)')
    P(0x63fd6, lit(0x0fa0), lit(0x1964), 'pixel clock mode0 40.00->65.00 MHz (t8ac)')
    P(0x63fdc, lit(0x0fa0), lit(0x1964), 'pixel clock mode1 (t8ac)')
    P(0x63fe6, lit(0x320), lit(0x400), 'mode0 width  (t8ad)')
    P(0x63fec, lit(0x258), lit(0x300), 'mode0 height (t8ad)')
    P(0x63ff2, lit(0x280), lit(0x400), 'mode1 width  (t8ad)')
    P(0x63ff8, lit(0x1e0), lit(0x300), 'mode1 height (t8ad)')
    P(0x64002, lit(0x2a), lit(0x2b), 'mode0 display-mode ID 800x600 -> 1024x768 (t8ae)')
    P(0x64008, lit(0x29), lit(0xffff), 'mode1 ID -> 0xFFFF (skipped by mode lookup)')
    P(0x6400e, 'a7', 'a6', 'mode count 2 -> 1 (value t8af)')
    # panel-control word: the 12.1" SVGA value 0x00830274 -> 0x00030274, the value
    # every XGA-class panel record in Apple's own ndrv uses (bit 23 clear)
    P(0x63f5c, lit(0x00830274), lit(0x00030274), 'LCD panel-control word 0x00830274 -> 0x00030274 (t8a5, Apple XGA value)')
    # device name: Mac OS X's AppleNDRV/ATIDriver.bundle (and any Mac OS 9 disk driver)
    # claims the chip by this name and replaces the ROM driver; a name nobody else
    # claims forces both OSes to use the patched ROM driver.
    if NEW_DEVICE_NAME != b'ATY,RageM_Lp':
        P(0x6552c, b'\x12\x0c' + b'ATY,RageM_Lp', b'\x12\x0c' + NEW_DEVICE_NAME, 'device-name ATY,RageM_Lp -> ' + NEW_DEVICE_NAME.decode())
    new_chk = sum(img[FCODE_HDR + 8:FCODE_HDR + ln]) & 0xffff
    put(img, FCODE_HDR + 2, struct.pack('>H', chk), struct.pack('>H', new_chk), 'FCode header checksum')


# --------------------------------------------------------------------------
# 2. ndrv RageMobility_L panel table + built-in EDIDs
# --------------------------------------------------------------------------
REC_BASE, REC_SIZE = 0x1eb4, 0x5c       # panel records in ndrv data section
EDID_SPAN = (0x1693, 0x18b7)            # packed pidata bytes holding the 12.1" EDIDs
EDIDS_121 = (0x1cb4, 0x1d34, 0x1db4, 0x1e34)
# Device name.  Fix 5 renamed it to ATY,RageMXGA so no AppleNDRV driver could claim
# the chip -- but Mac OS X's IOGraphics also keys a Mach64 VRAM quirk on the name:
# with the rename it took the whole 16 MB BAR as VRAM ("vram [91000000:01000000]",
# overlapping the register block at +0x7FFC00) and the machine powered off at login.
# Back to the stock name; the 2026 PEF timestamp makes the ROM driver newer than
# any AppleNDRV copy instead.
NEW_DEVICE_NAME = b'ATY,RageM_Lp'
PEF_TIMESTAMP = 0xe72e7880                # 2026-11-27 00:00 UTC (Mac epoch); was 0x000146C7
DRIVER_VERSION = '09998000'             # NumVersion 9.9.9 final (was 01 00 60 32 = 1.0b32)
XGA_DTD = bytes.fromhex('641900404100263018883600')   # first 12 bytes, VESA 1024x768@60


def patch_ndrv(img):
    log('\n[2] Mac OS ndrv RageMobility_L')
    blobs = R.find_ndrv_blobs(img)
    st, en, chunks = blobs[0]
    omap = R.blob_offsets(chunks)
    pef = bytes(img[o] for o in omap)
    assert b'RageMobility_L 1.0b32' in img[st - 0x40:st], 'unexpected ndrv'
    p = R.PEF(pef)
    ds = p.secs[1]
    assert ds['kind'] == 2 and ds['packed'] == 0x26f0 and ds['unpacked'] == 0x307c
    raw = bytearray(p.raw(1))
    data, ops = R.pidata_decode(bytes(raw), trace=True)
    newdata = bytearray(data)

    # ---- panel records
    log('  panel records (key = index returned by panel-ID sensing):')
    for k in range(12):
        r = REC_BASE + k * REC_SIZE
        name = data[r:r + 0x32].split(b'\0')[0].decode()
        key = data[r + 0x32]
        mode, w, h, clk = struct.unpack('>IIII', data[r + 0x34:r + 0x44])
        tid, eptr = struct.unpack('>II', data[r + 0x50:r + 0x58])
        log(f'    key {key:#04x} {name:22s} mode {mode:#04x} {w}x{h} {clk / 100:.2f} MHz timing {tid:#04x} edid {eptr:#06x}')
    for key in (3, 4, 5, 6, 8):
        r = REC_BASE + key * REC_SIZE
        assert data[r + 0x32] == key and data[r + 0x33] == 0xff
        nm = data[r:r + 0x32].split(b'\0')[0].decode()
        for fo, old, new, what in ((0x34, 0x2a, 0x2b, 'mode ID'), (0x38, 800, 1024, 'width'),
                                    (0x3c, 600, 768, 'height'), (0x40, 4000, 6500, 'pixel clock'),
                                    (0x50, 0x2e, 0x2f, 'timing ID')):
            put(newdata, r + fo, struct.pack('>I', old), struct.pack('>I', new), f'{nm} {what}')
        # record +0x48 (panel-control word) stays at the 12.1" value 0x00830274 (fix 9):
        # with the XGA value 0x00030274 the driver hard-hangs Mac OS X as it starts
        # (bisected with Tiger 1.0b58 variants: everything but this change boots at
        # 1024x768 millions).  The FCode keeps 0x00030274 for the firmware's own setup.
        # record +0x58 (sets PLL reg 0x2A bit 7, code 0x84FC) is left at this board's
        # 12.1" value: the firmware never touches PLL 0x2A and gives a clean picture,
        # while clearing it (fix 3) left the driver's picture noisy.

    # ---- per-panel mode lists (P1 clamshell): GetModeTiming (code 0x5AC8) takes the
    # sensed panel key, finds (key<<8)|0xFF in the ID table at data+0xE18 and uses the
    # mode list with the same index (lists start at data+0xE54).  The 12.1" panels'
    # lists offer only 640x480 / 800x600(default); Apple's XGA panels' lists offer
    # 640/800/1024(default).  Rewrite the 2-entry 12.1" lists in place as
    # 800x600 (valid) + 1024x768 (valid|safe|default).
    ids = struct.unpack('>28H', data[0xE18:0xE18 + 56])
    p, lists = 0xE54, []
    for i in range(28):
        n = struct.unpack('>I', data[p + 12:p + 16])[0]
        lists.append((p, n))
        p += 16 + 8 * n
    for key in (3, 4, 5, 6, 8):
        idx = ids.index((key << 8) | 0xFF)
        lp, n = lists[idx]
        assert n == 2, (key, idx, n)
        put(newdata, lp + 0x10, struct.pack('>IIII', 0x29, 0x403, 0x2A, 0x407),
            struct.pack('>IIII', 0x2A, 0x403, 0x2B, 0x407),
            f'panel key {key} mode list #{idx}: 640/800(default) -> 800/1024x768(default)')

    # ---- driver version: make the ROM ndrv outrank any disk-based copy.
    # Mac OS 9 (Expansion Manager) and Mac OS X (IONDRVSupport) load the
    # highest-versioned driver whose nameInfoStr matches the device; a newer
    # "ATY,RageM_Lp" on disk would replace this patched ROM driver.
    dd = 0x598
    assert data[dd:dd + 4] == b'mtej' and data[dd + 8:dd + 21] == b'\x0cATY,RageM_Lp'
    if NEW_DEVICE_NAME != b'ATY,RageM_Lp':
        put(newdata, dd + 9, b'ATY,RageM_Lp', NEW_DEVICE_NAME, 'TheDriverDescription nameInfoStr -> ' + NEW_DEVICE_NAME.decode())
    put(newdata, dd + 0x28, bytes.fromhex('01006032'), bytes.fromhex(DRIVER_VERSION),
        'TheDriverDescription version 1.0b32 -> 9.9.9 final')

    # ---- 12.1" EDIDs: VESA XGA detailed timing, valid checksum
    for e in EDIDS_121:
        ed = newdata[e:e + 128]
        assert ed[:8] == bytes.fromhex('00ffffffffffff00')
        old_dtd = R.edid_dtd_str(ed[54:72])
        put(newdata, e + 54, ed[54:66], XGA_DTD, f'EDID@{e:#x} DTD1 -> 1024x768@60 65 MHz')
        csum = (-sum(newdata[e:e + 127])) & 0xff
        put(newdata, e + 127, ed[127:128], bytes([csum]), f'EDID@{e:#x} checksum (orig invalid)')
        log(f'      was: {old_dtd}\n      now: {R.edid_dtd_str(newdata[e + 54:e + 72])}')
        assert sum(newdata[e:e + 128]) % 256 == 0

    # ---- re-pack, keeping the packed data section exactly the same length:
    #   * changed bytes inside literal runs are patched in place;
    #   * every other change (and the EDID span) gets its surrounding pidata
    #     opcodes re-encoded to exactly their original packed size, widening
    #     the window op by op until an exact-size encoding exists.
    # unpacked offset -> packed offset for every byte stored verbatim exactly once:
    # op1 literals, and the per-repeat "custom" bytes of op3/op4 (op3's shared
    # common block is excluded because it is reused for every repeat)
    lit_map = {}
    for (ps, pe, u0, u1, op) in ops:
        i = ps + 1
        cnt = raw[ps] & 0x1f
        if cnt == 0:
            cnt, i = R._varint(raw, i)
        if op == 1:
            for k in range(cnt):
                lit_map[u0 + k] = i + k
        elif op in (3, 4):
            custom, i = R._varint(raw, i)
            rc, i = R._varint(raw, i)
            u = u0
            if op == 3:
                i += cnt                       # skip the stored common block
            for _ in range(rc):
                u += cnt                       # common block or zero run
                for k in range(custom):
                    lit_map[u + k] = i + k
                u += custom
                i += custom
    op_of = {}
    for k, (ps, pe, u0, u1, op) in enumerate(ops):
        for u in range(u0, u1):
            op_of[u] = k
    e0 = next(k for k, o in enumerate(ops) if o[0] == EDID_SPAN[0])
    e1 = next(k for k, o in enumerate(ops) if o[1] == EDID_SPAN[1])
    spans = [(e0, e1)]
    changed = [u for u in range(len(data)) if newdata[u] != data[u]]
    in_span = lambda u: any(ops[a][2] <= u < ops[b][3] for a, b in spans)
    for u in changed:
        if in_span(u) or u in lit_map:
            continue
        k = op_of[u]
        a, b = k, k
        for step in range(80):
            try:
                R.pidata_encode_exact(newdata[ops[a][2]:ops[b][3]], ops[b][1] - ops[a][0])
                break
            except ValueError:
                if step % 2 == 0 and a > 0:
                    a -= 1
                elif b < len(ops) - 1:
                    b += 1
        else:
            raise SystemExit(f'cannot repack change at data+{u:#x}')
        spans.append((a, b))
        log(f'    pidata: re-encoded ops {a}-{b} (packed {ops[a][0]:#x}-{ops[b][1]:#x}) for change at data+{u:#x}')
    # merge overlapping spans
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    for u in changed:
        if not any(ops[a][2] <= u < ops[b][3] for a, b in merged):
            raw[lit_map[u]] = newdata[u]
    for a, b in merged:
        ps, pe = ops[a][0], ops[b][1]
        raw[ps:pe] = R.pidata_encode_exact(newdata[ops[a][2]:ops[b][3]], pe - ps)
    assert R.pidata_decode(bytes(raw)) == bytes(newdata), 'pidata round-trip failed'
    assert len(raw) == ds['packed']

    newpef = bytearray(pef)
    # Mark every imported symbol weak (class |= 0x80), as Apple did in the Mac OS X
    # build of this driver (1.0b58).  Mac OS X's ndrv loader does not provide all
    # of the old Mac OS imports; with strong imports the ROM driver fails to load
    # there and Mac OS X falls back to the boot framebuffer.  Mac OS 9 resolves
    # them all either way.
    ls = R.PEF(pef).secs[2]['off']
    nlib, nsym = struct.unpack('>II', newpef[ls + 24:ls + 32])
    so = ls + 56 + 24 * nlib
    for k in range(nsym):
        o = so + 4 * k
        if not newpef[o] & 0x80:
            newpef[o] |= 0x80
    log(f'  loader: {nsym} imported symbols marked weak (Mac OS X loader compatibility)')
    # PEF container dateTimeStamp: Apple's ROM build has a bogus 0x000146C7 (1904).
    # Mac OS X's IONDRV rejects it ("ROM ndrv for <name> is too old (0x000146c7)")
    # and falls back to the boot framebuffer.  Give it a 2026 timestamp, newer
    # than any driver Apple shipped for this chip (Tiger's 1.0b58 = 0xBAF7BD88).
    assert struct.unpack('>I', newpef[0x10:0x14])[0] == 0x000146C7
    newpef[0x10:0x14] = struct.pack('>I', PEF_TIMESTAMP)
    log(f'  PEF dateTimeStamp 0x000146C7 -> {PEF_TIMESTAMP:#010x} (Mac OS X "ROM ndrv too old" check)')
    newpef[ds['off']:ds['off'] + ds['packed']] = raw
    # Register base (fix 10): the routine at code 0x3634 returned BAR0 read from PCI
    # config space, a PHYSICAL address.  Mac OS 9 maps I/O 1:1 so that works; Mac OS X
    # doesn't map it, and the driver's first register read (CONFIG_CHIP_ID at
    # 0x917FFCE0) took a data-access fault -> kernel panic in kInitialize.  Tiger's
    # 1.0b58 uses the logical address from AAPL,address instead; so does this now,
    # falling back to the config read if the property is missing.
    import make_b32_bundle as MB
    newpef[:] = MB.fix_regbase(bytes(newpef))
    log('  code+0x3634: register base = AAPL,address[0] (logical BAR0) instead of physical config BAR0')
    nchg = 0
    for co, b in enumerate(newpef):
        if b != pef[co]:
            img[omap[co]] = b
            nchg += 1
    log(f'  ndrv container bytes changed: {nchg} (container size unchanged, {len(pef):#x})')
    return newdata


# --------------------------------------------------------------------------
def main(src, dst):
    rom = bytearray(open(src, 'rb').read())
    assert len(rom) == R.ROM_SIZE
    sha = hashlib.sha1(rom).hexdigest()
    log(f'input  {src}\n  sha1 {sha}')
    assert sha == ORIG_SHA1, 'not the expected clamshell BootROM 4.1.7f4 dump'
    for name, t, s, L, stored, calc in R.adler_regions(rom):
        log(f'  adler32 {name:10s} {s:#07x}+{L:#07x} stored {stored:08x} calc {calc:08x}')
        assert stored == calc

    hdrA, hdrB = R.IMAGES['A'], R.IMAGES['B']
    offA, lenA = struct.unpack('>II', rom[hdrA + 0x20:hdrA + 0x28])
    offB, lenB = struct.unpack('>II', rom[hdrB + 0x20:hdrB + 0x28])
    assert (offA, lenA) == (offB, lenB) and offA & 1
    cA = hdrA + (offA & ~1)
    cB = hdrB + (offB & ~1)
    assert rom[cA:cA + lenA] == rom[cB:cB + lenB], 'A/B images differ'
    img = bytearray(R.lzss_decompress(rom, cA, cA + lenA))
    log(f'  OF image: {lenA:#x} compressed -> {len(img):#x} bytes')
    orig_img = bytes(img)

    patch_fcode(img)
    patch_ndrv(img)
    assert len(img) == len(orig_img)

    log('\n[3] recompress + rebuild')
    comp = R.lzss_compress(bytes(img))
    assert R.lzss_decompress(comp) == bytes(img), 'LZSS round trip failed'
    log(f'  compressed {len(comp):#x} bytes (original {lenA:#x}, budget A {0x7f000 - cA:#x})')
    assert len(comp) <= lenA, 'new stream longer than the original; refusing'
    for hdr, cs, end in ((hdrA, cA, 0x7f000), (hdrB, cB, None)):
        old_end = cs + lenA
        rom[cs:cs + len(comp)] = comp
        rom[cs + len(comp):old_end] = b'\xff' * (old_end - cs - len(comp))
        rom[hdr + 0x24:hdr + 0x28] = struct.pack('>I', len(comp))
    R.fix_adlers(rom)
    for name, t, s, L, stored, calc in R.adler_regions(rom):
        log(f'  adler32 {name:10s} {calc:08x}')
        assert stored == calc
    assert len(rom) == R.ROM_SIZE
    open(dst, 'wb').write(rom)
    log(f'\noutput {dst}\n  sha1 {hashlib.sha1(rom).hexdigest()}  size {len(rom):#x}')
    with open(os.path.splitext(dst)[0] + '_build.log', 'w') as f:
        f.write('\n'.join(log_lines) + '\n')


if __name__ == '__main__':
    # --old-ndrv-date: keep Apple's 1904 PEF timestamp so Mac OS X rejects the ROM
    # driver ("too old") and uses the ATIDriver.bundle on disk instead (driver testing).
    if '--old-ndrv-date' in sys.argv[3:]:
        PEF_TIMESTAMP = 0x000146C7
    main(sys.argv[1], sys.argv[2])
