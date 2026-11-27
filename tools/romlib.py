"""Helpers for Apple NewWorld (Core99) 1 MB Boot ROM images.

Everything here was derived from (and is verified against) the iBook
clamshell / Snow BootROM dumps in ../original:

  * ROM layout: boot block 0x0-0x8000 (sys-config at 0x3F00), image A at
    0x8000 (0x78000 bytes), image B at 0x80000 (0x80000 bytes).
  * Four Adler-32 region checksums, table at ROM+0x28/0x30/0x38/0x40
    (start,len); checksum stored in the last 4 bytes of each region.
  * Each image has a header; +0x20 = (offset | 1=compressed), +0x24 = length
    of the LZSS-compressed Open Firmware image.
  * LZSS = Okumura: 4096-byte ring, zero-filled, r starts at 0xFEE,
    flag byte LSB-first (1 = literal), match = 12-bit pos / 4-bit len (+3).
  * Mac OS ndrv drivers are PEF containers embedded in the OF image as
    FCode  b(") <<=252 bytes>  encode-bytes [encode+]  chunk sequences;
    their data sections use PEF pattern-initialized data ("pidata").
"""
import struct, zlib

ROM_SIZE = 0x100000
CSUM_TABLE = {0x28: 'boot block', 0x30: 'image A', 0x38: 'image B', 0x40: 'sys-config'}
IMAGES = {'A': 0x8000, 'B': 0x80000}


# ----------------------------------------------------------------- checksums
def adler_regions(rom):
    out = []
    for t, name in CSUM_TABLE.items():
        s, L = struct.unpack('>II', rom[t:t + 8])
        stored = struct.unpack('>I', rom[s + L - 4:s + L])[0]
        calc = zlib.adler32(bytes(rom[s:s + L - 4])) & 0xffffffff
        out.append((name, t, s, L, stored, calc))
    return out


def fix_adlers(rom):
    for name, t, s, L, stored, calc in adler_regions(rom):
        rom[s + L - 4:s + L] = struct.pack('>I', calc)


# ---------------------------------------------------------------------- LZSS
N, F, THRESH = 4096, 18, 2


def lzss_decompress(src, start=0, end=None):
    end = len(src) if end is None else end
    buf = bytearray(N)                 # ROM decoder zero-fills the ring
    r = N - F
    out = bytearray()
    i = start
    flags = 0
    while i < end:
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xff00
            i += 1
            if i >= end:
                break
        if flags & 1:
            c = src[i]; i += 1
            out.append(c); buf[r] = c; r = (r + 1) & (N - 1)
        else:
            if i + 1 >= end:
                break
            a, b = src[i], src[i + 1]; i += 2
            pos = a | ((b & 0xf0) << 4)
            for k in range((b & 0x0f) + THRESH + 1):
                c = buf[(pos + k) & (N - 1)]
                out.append(c); buf[r] = c; r = (r + 1) & (N - 1)
    return bytes(out)


def lzss_compress(data, max_dist=N - F, chain=256):
    """Optimal-parse LZSS encoder for the ROM's Okumura decoder.

    Only references bytes actually produced earlier (never the zero-filled
    ring prehistory), so the result is independent of the ring fill value.
    """
    n = len(data)
    # longest match (len, dist) at every position, via 3-byte hash chains
    best_len = [0] * n
    best_dist = [0] * n
    head = {}
    prev = [-1] * n
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            j = head.get(key, -1)
            prev[i] = j
            head[key] = i
            bl, bd, tries = 0, 0, 0
            lim = min(F, n - i)
            while j >= 0 and i - j <= max_dist and tries < chain:
                if data[j + bl:j + bl + 1] == data[i + bl:i + bl + 1] if bl < lim else False:
                    L = 3
                    while L < lim and data[j + L] == data[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, i - j
                        if L == lim:
                            break
                j = prev[j]
                tries += 1
            if bl >= THRESH + 1:
                best_len[i], best_dist[i] = bl, bd
    # DP backward: literal 9 bits, match 17 bits
    INF = 1 << 62
    cost = [INF] * (n + 1)
    choice = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        ch = 0
        bl = best_len[i]
        for L in range(THRESH + 1, bl + 1):
            cc = cost[i + L] + 17
            if cc < c:
                c, ch = cc, L
        cost[i] = c
        choice[i] = ch
    # emit
    out = bytearray()
    i = 0
    r = N - F
    while i < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if i >= n:
                break
            L = choice[i]
            if L == 0:
                flags |= 1 << bit
                out.append(data[i])
                i += 1
            else:
                pos = (r + i - best_dist[i]) & (N - 1)
                out.append(pos & 0xff)
                out.append(((pos >> 4) & 0xf0) | (L - THRESH - 1))
                i += L
        out[flag_pos] = flags
    return bytes(out)


# ------------------------------------------------------------ ndrv blob map
def find_ndrv_blobs(img):
    """Return list of (fcode_start, fcode_end, [(s,e),...]) for PEF ndrvs."""
    blobs = []
    i = 0
    n = len(img)
    while i < n - 6:
        if img[i] == 0x12 and img[i + 2:i + 6] == b'Joy!':
            chunks = []
            j = i
            while j < n - 2 and img[j] == 0x12:
                L = img[j + 1]
                s, e = j + 2, j + 2 + L
                chunks.append((s, e))
                if img[e:e + 2] != b'\x01\x15':        # encode-bytes
                    break
                j = e + 2
                if img[j:j + 2] == b'\x01\x12':         # encode+
                    j += 2
                if L != 0xfc:
                    break
            blobs.append((i, j, chunks))
            i = j
            continue
        i += 1
    return blobs


def blob_offsets(chunks):
    """container offset -> image offset table"""
    m = []
    for s, e in chunks:
        m.extend(range(s, e))
    return m


# ----------------------------------------------------------------------- PEF
def _varint(b, i):
    v = 0
    while True:
        c = b[i]; i += 1
        v = (v << 7) | (c & 0x7f)
        if not c & 0x80:
            return v, i


def _varint_enc(v):
    out = [v & 0x7f]
    v >>= 7
    while v:
        out.append(0x80 | (v & 0x7f)); v >>= 7
    return bytes(reversed(out))


def _op(opc, cnt):
    if 1 <= cnt <= 31:
        return bytes([(opc << 5) | cnt])
    return bytes([opc << 5]) + _varint_enc(cnt)


def pidata_decode(b, trace=False):
    out = bytearray(); i = 0; ops = []
    while i < len(b):
        op0 = i; c = b[i]; i += 1
        op, cnt = c >> 5, c & 0x1f
        if cnt == 0:
            cnt, i = _varint(b, i)
        o0 = len(out)
        if op == 0:
            out += bytes(cnt)
        elif op == 1:
            out += b[i:i + cnt]; i += cnt
        elif op == 2:
            rc, i = _varint(b, i); blk = b[i:i + cnt]; i += cnt; out += blk * (rc + 1)
        elif op == 3:
            custom, i = _varint(b, i); rc, i = _varint(b, i)
            common = b[i:i + cnt]; i += cnt
            for _ in range(rc):
                out += common; out += b[i:i + custom]; i += custom
            out += common
        elif op == 4:
            custom, i = _varint(b, i); rc, i = _varint(b, i)
            for _ in range(rc):
                out += bytes(cnt); out += b[i:i + custom]; i += custom
            out += bytes(cnt)
        else:
            raise ValueError(f'bad pidata opcode {op} at {op0:#x}')
        ops.append((op0, i, o0, len(out), op))
    return (bytes(out), ops) if trace else bytes(out)


def pidata_encode_exact(buf, target):
    """Encode buf with zero-run/literal ops into exactly `target` bytes."""
    n = len(buf)
    zr = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        zr[i] = zr[i + 1] + 1 if buf[i] == 0 else 0
    reach = [0] * (n + 1)          # bitset of achievable encoded sizes
    reach[0] = 1
    MAXL = 64
    for i in range(n):
        if not reach[i]:
            continue
        ri = reach[i]
        for L in range(1, min(zr[i], MAXL) + 1):
            reach[i + L] |= ri << len(_op(0, L))
        for L in range(1, min(MAXL, n - i) + 1):
            reach[i + L] |= ri << (len(_op(1, L)) + L)
    if not (reach[n] >> target) & 1:
        raise ValueError('cannot hit exact pidata size')
    # backtrack
    parts = []
    j, size = n, target
    while j > 0:
        found = False
        for L in range(1, min(MAXL, j) + 1):
            i = j - L
            if all(buf[i + k] == 0 for k in range(L)):
                c = len(_op(0, L))
                if size - c >= 0 and (reach[i] >> (size - c)) & 1:
                    parts.append(_op(0, L)); j, size = i, size - c; found = True; break
            c = len(_op(1, L)) + L
            if size - c >= 0 and (reach[i] >> (size - c)) & 1:
                parts.append(_op(1, L) + bytes(buf[i:j])); j, size = i, size - c; found = True; break
        assert found
    enc = b''.join(reversed(parts))
    assert len(enc) == target and pidata_decode(enc) == bytes(buf)
    return enc


class PEF:
    def __init__(self, b):
        assert b[:12] == b'Joy!peffpwpc', 'not a PowerPC PEF container'
        self.b = b
        nsec = struct.unpack('>H', b[32:34])[0]
        self.secs = []
        for k in range(nsec):
            o = 40 + 28 * k
            (name, addr, tot, unp, pk, coff, kind, share, align, _r) = struct.unpack('>iIIIIIBBBB', b[o:o + 28])
            self.secs.append(dict(name=name, addr=addr, total=tot, unpacked=unp, packed=pk,
                                  off=coff, kind=kind))

    def raw(self, k):
        s = self.secs[k]
        return self.b[s['off']:s['off'] + s['packed']]

    def data(self, k):
        s = self.secs[k]
        r = self.raw(k)
        return pidata_decode(r) if s['kind'] == 2 else r


# ---------------------------------------------------------------------- EDID
def edid_dtd_str(b):
    clk = b[0] | b[1] << 8
    if clk == 0:
        return f'descriptor tag {b[3]:02x} {bytes(b[5:18])!r}'
    ha = b[2] | (b[4] >> 4) << 8; hb = b[3] | (b[4] & 15) << 8
    va = b[5] | (b[7] >> 4) << 8; vb = b[6] | (b[7] & 15) << 8
    hso = b[8] | ((b[11] >> 6) & 3) << 8; hsw = b[9] | ((b[11] >> 4) & 3) << 8
    vso = (b[10] >> 4) | ((b[11] >> 2) & 3) << 4; vsw = (b[10] & 15) | (b[11] & 3) << 4
    return (f'{clk / 100:.2f} MHz {ha}x{va} htotal {ha + hb} vtotal {va + vb} '
            f'hfp {hso} hsync {hsw} vfp {vso} vsync {vsw} '
            f'refresh {clk * 10000 / ((ha + hb) * (va + vb)):.2f} Hz')


def repack_pidata(raw, data, newdata, extra_spans=(), log=print, max_steps=200):
    """Re-pack a PEF pidata section so it decodes to `newdata` while keeping
    exactly the original packed length.  Bytes stored verbatim exactly once
    (op1 literals, op3/op4 custom bytes) are patched in place; every other
    change gets its surrounding ops re-encoded to their exact original size.
    extra_spans: (packed_start, packed_end) regions to re-encode regardless."""
    raw = bytearray(raw)
    data_chk, ops = pidata_decode(bytes(raw), trace=True)
    assert data_chk == bytes(data) and len(newdata) == len(data)
    lit_map = {}
    for (ps, pe, u0, u1, op) in ops:
        i = ps + 1
        cnt = raw[ps] & 0x1f
        if cnt == 0:
            cnt, i = _varint(raw, i)
        if op == 1:
            for k in range(cnt):
                lit_map[u0 + k] = i + k
        elif op in (3, 4):
            custom, i = _varint(raw, i)
            rc, i = _varint(raw, i)
            u = u0
            if op == 3:
                i += cnt
            for _ in range(rc):
                u += cnt
                for k in range(custom):
                    lit_map[u + k] = i + k
                u += custom
                i += custom
    op_of = {}
    for k, (ps, pe, u0, u1, op) in enumerate(ops):
        for u in range(u0, u1):
            op_of[u] = k
    spans = []
    for a0, a1 in extra_spans:
        spans.append((next(k for k, o in enumerate(ops) if o[0] == a0), next(k for k, o in enumerate(ops) if o[1] == a1)))
    changed = [u for u in range(len(data)) if newdata[u] != data[u]]
    in_span = lambda u: any(ops[a][2] <= u < ops[b][3] for a, b in spans)
    for u in changed:
        if in_span(u) or u in lit_map:
            continue
        a = b = op_of[u]
        for step in range(max_steps):
            try:
                pidata_encode_exact(newdata[ops[a][2]:ops[b][3]], ops[b][1] - ops[a][0])
                break
            except ValueError:
                if step % 2 == 0 and a > 0:
                    a -= 1
                elif b < len(ops) - 1:
                    b += 1
        else:
            raise SystemExit(f'cannot repack change at data+{u:#x}')
        spans.append((a, b))
        log(f'    pidata: re-encoded ops {a}-{b} for change at data+{u:#x}')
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
        raw[ps:pe] = pidata_encode_exact(newdata[ops[a][2]:ops[b][3]], pe - ps)
    assert pidata_decode(bytes(raw)) == bytes(newdata), 'pidata round-trip failed'
    return bytes(raw)
