#!/usr/bin/env python3
"""Turn Apple's "iBook Firmware Update 4.1.7" into an XGA firmware updater.

    python3 -I tools/build_updater.py input/iBook_FWUpdate_4.1.7.smi.bin \
        input/iBook_FWUpdate_4.1.7.smi.bin out/clamshell_xga.bin out/updater safe patched 000417F5

The second argument is the ROM the XGA build was made from (the same .smi, or a
4.1.7f4 dump); arguments after the output folder: safe|full, patched|stock, version bump.

How Apple's updater works (reverse-engineered from the .smi):
  * "iBook Firmware Updater" (Mac OS 9 app) validates the "iBook Firmware"
    file, copies it into the System Folder, points boot-device at it and
    restarts.  Open Firmware then loads that file, which is a Forth program
    followed by a binary payload, and the Forth flashes the ROM.
  * The Forth checks: whole-file Adler-32 (last 4 bytes), per-section Adler-32
    against the section table, ROM platform word, AC power.  Nothing else.
  * The app refuses when the file's version (000417F4) is not *newer* than the
    running ROM - and the clamshell already runs 4.1.7f4.

Changes made here:
  1. "iBook Firmware" data fork: main image (ROM 0x80000) payload replaced by
     the XGA build, its section checksum and the file checksum recomputed.
     In the Forth, the boot-block / NVRAM / recovery-image flash calls are
     commented out (same length), so only the main image is ever erased.
     The resource fork (vers, ftag) is untouched.
  2. "iBook Firmware Updater": CompareWithCurrentVersion's "equal" result
     the pre-flash dispatch in main (code 0x76E8) sends "same version" (6) down
     the "newer, go update" path instead of "already up-to-date".  One branch.
     CompareWithCurrentVersion itself is untouched, so the post-flash check
     (code 0x761C, run from Startup Items after the reboot) still sees "equal"
     and reports success.  (v1 patched CompareWithCurrentVersion directly,
     which made that post-flash check report "firmware was not updated".)

Output: MacBinary II files (decode with StuffIt Expander on Mac OS 9) plus a
patched copy of the original HFS volume as a raw disk image.
"""
import binascii, hashlib, os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import macpkg as M
import base_rom as B

SECTION_NAMES = ['boot block', 'recovery image (0x8000)', 'main image (0x80000)',
                 'sys-config', 'test data', 'nvram']
APP_PATCH_OFF = 0x80 + 0x76e8        # data fork offset: code section @0x80 + 0x76e8
# Safe mode: Open Firmware only rewrites the main image (0x80000).  The boot
# block, NVRAM and the recovery image (0x8000, booted by Cmd+Power long tone or
# whenever the main image's checksum is bad) are never erased.
FORTH_EDITS = [(b'\rsbb >s.offset l@ bbsz flash-BootROM\r', b'\r\\ b >s.offset l@ bbsz flash-BootROM\r'),
               (b'\rsnv >s.offset l@ snv >s.size l@ flash-BootROM\r', b'\r\\ v >s.offset l@ snv >s.size l@ flash-BootROM\r'),
               (b'\rsrec >s.offset l@ srec >s.size l@ flash-BootROM\r', b'\r\\ ec >s.offset l@ srec >s.size l@ flash-BootROM\r')]
APP_OLD, APP_NEW = bytes.fromhex('419a0080'), bytes.fromhex('419a000c')   # beq cr6,0x7768 -> beq cr6,0x76f4


def adler(b, seed=1):
    return zlib.adler32(bytes(b), seed) & 0xffffffff


def find_header(fw):
    i = 0
    while 32 <= fw[i] < 127 or fw[i] in (9, 10, 13):
        i += 1
    return i                               # binary header follows the Forth text


def parse_fw(fw):
    P = find_header(fw)
    fsize, romsz, hsz, bver, bdate, model, fill, nsec = struct.unpack('>IHHIIHBB', fw[P:P + 20])
    secs = []
    for i in range(nsec):
        o = P + 20 + 24 * i
        typ, fl, _r, pos, off, size, act, ck = struct.unpack('>BBHIIIII', fw[o:o + 24])
        secs.append(dict(i=i, hdr=o, type=typ, flags=fl, pos=pos, off=off, size=size, actual=act, chk=ck))
    return P, dict(fsize=fsize, bver=bver, bdate=bdate, fill=fill), secs


def forth_build(fw, secs, fill, rom_for_copy):
    """Emulate the Forth 'check-file' + the sections of 'build-image' we touch."""
    assert struct.unpack('>I', fw[-4:])[0] == adler(fw[:-4]), 'file checksum (check-file) fails'
    t = bytearray([fill]) * 0x100000
    for s in secs[:3]:                     # boot block, recovery, main: flags 0x81 = exists+checksum
        assert s['flags'] == 0x81
        t[s['off']:s['off'] + s['actual']] = fw[s['pos']:s['pos'] + s['actual']]
        calc = adler(t[s['off']:s['off'] + s['size'] - 4])
        assert calc == s['chk'], f"section {s['i']} checksum error"
        t[s['off'] + s['size'] - 4:s['off'] + s['size']] = struct.pack('>I', calc)
    return t


def macbinary(name, ftype, creator, fflags, data, rsrc):
    h = bytearray(128)
    nb = name.encode('mac_roman')
    h[1] = len(nb); h[2:2 + len(nb)] = nb
    h[65:69] = ftype; h[69:73] = creator
    h[73] = fflags >> 8
    struct.pack_into('>II', h, 83, len(data), len(rsrc))
    h[101] = fflags & 0xff
    h[122] = h[123] = 129
    struct.pack_into('>H', h, 124, binascii.crc_hqx(bytes(h[:124]), 0))
    pad = lambda b: b + bytes((-len(b)) % 128)
    return bytes(h) + pad(data) + pad(rsrc)


def main(smi_p, orig_p, xga_p, outdir, mode='safe', app_mode='patched', bump=None):
    assert mode in ('safe', 'full') and app_mode in ('patched', 'stock')
    print(f'mode: {mode} (flash {"main image only" if mode == "safe" else "everything, like a genuine Apple update"}), app: {app_mode}')
    os.makedirs(outdir, exist_ok=True)
    smi = open(smi_p, 'rb').read()
    print('updater', smi_p, 'sha1', hashlib.sha1(smi).hexdigest())
    orig, _ = B.load(orig_p)
    xga = open(xga_p, 'rb').read()
    assert len(orig) == len(xga) == 0x100000

    # ---- unpack MacBinary -> NDIF -> HFS
    dl, rl = struct.unpack('>II', smi[83:91])
    data = smi[128:128 + dl]
    ro = 128 + ((dl + 127) // 128) * 128
    res = M.parse_rsrc(smi[ro:ro + rl])
    vol, _ = M.ndif_extract(data, res[('bcem', 128)][1])
    vol = bytearray(vol)
    h = M.HFS(bytes(vol))
    assert h.vname == 'iBook Firmware Update'
    files = {f['name']: f for f in h.files() if not f.get('dir')}
    fwf, appf = files['iBook Firmware'], files['iBook Firmware Updater']
    fw = bytearray(h.fork(fwf, 'd'))
    fw_rsrc = h.fork(fwf, 'r')
    app = bytearray(h.fork(appf, 'd'))
    app_rsrc = h.fork(appf, 'r')

    # ---- understand + sanity-check the firmware file against the user's ROM
    P, hdr, secs = parse_fw(fw)
    text = fw[:P].decode('latin1')
    assert '\\ 000417F4 20010320' in text and text.rstrip().endswith('doit')
    assert hdr['fsize'] == len(fw) and hdr['bver'] == 0x000417f4
    print(f'firmware file: Forth {P:#x} bytes, payload header @{P:#x}, build {hdr["bver"]:#010x} {hdr["bdate"]:#x}')
    for s in secs:
        print(f"  [{s['i']}] {SECTION_NAMES[s['i']]:24s} flags {s['flags']:#04x} rom {s['off']:#07x}+{s['size']:#07x} "
              f"file {s['pos'] & 0xffffffff:#x}+{s['actual']:#x} chk {s['chk']:08x}")
    for s in secs[:3]:
        assert fw[s['pos']:s['pos'] + s['actual']] == orig[s['off']:s['off'] + s['actual']], \
            f"{SECTION_NAMES[s['i']]} in updater differs from your ROM dump"
    print('  updater payload is byte-identical to the base ROM')
    t = forth_build(bytes(fw), secs, hdr['fill'], orig)
    for s in secs[:3]:
        assert t[s['off']:s['off'] + s['size']] == orig[s['off']:s['off'] + s['size']]

    # ---- 1. firmware file
    for s in secs[2:3]:                    # main image only; recovery stays Apple's original
        a = s['actual']
        new = xga[s['off']:s['off'] + a]
        assert all(b == 0xff for b in xga[s['off'] + a:s['off'] + s['size'] - 4]), 'XGA data beyond section actual size'
        fw[s['pos']:s['pos'] + a] = new
        chk = struct.unpack('>I', xga[s['off'] + s['size'] - 4:s['off'] + s['size']])[0]
        struct.pack_into('>I', fw, s['hdr'] + 20, chk)
        print(f"  replaced {SECTION_NAMES[s['i']]}: {sum(1 for k in range(a) if new[k] != orig[s['off'] + k])} bytes differ, "
              f"section checksum {s['chk']:08x} -> {chk:08x}")
    for old, new in (FORTH_EDITS if mode == 'safe' else []):
        assert len(old) == len(new) and fw[:P].count(old) == 1, old
        k = fw.index(old)
        fw[k:k + len(old)] = new
        print(f'  Forth: {old.decode()!r} -> {new.decode()!r}')
    if bump:                               # e.g. '000417F5': present the file as a newer build
        nv = int(bump, 16)
        assert nv >> 16 == 0x0004 and nv > 0x000417f4
        old_line, new_line = b'\\ 000417F4 20010320', b'\\ ' + bump.upper().encode() + b' 20010320'
        assert fw[:P].count(old_line) == 1 and len(old_line) == len(new_line)
        k = fw.index(old_line); fw[k:k + len(old_line)] = new_line
        assert struct.unpack('>I', fw[P + 8:P + 12])[0] == 0x000417f4
        struct.pack_into('>I', fw, P + 8, nv)
        print(f'  version bump: Forth header line + binary header build-version 000417F4 -> {bump.upper()}')
    struct.pack_into('>I', fw, len(fw) - 4, adler(fw[:-4]))
    print(f'  file checksum -> {struct.unpack(">I", fw[-4:])[0]:08x}')
    _, hdr2, secs2 = parse_fw(fw)
    t2 = forth_build(bytes(fw), secs2, hdr2['fill'], orig)
    s = secs2[2]
    assert t2[s['off']:s['off'] + s['size']] == xga[s['off']:s['off'] + s['size']], 'main image would not be the XGA image'
    for s in secs2[:2]:
        assert t2[s['off']:s['off'] + s['size']] == orig[s['off']:s['off'] + s['size']]
    t_orig = h.fork(fwf, 'd')[:P]
    diff = [k for k in range(P) if fw[k] != t_orig[k]]
    assert len(diff) == (6 if mode == 'safe' else 0) + (sum(a != b for a, b in zip(b'000417F4', bump.upper().encode())) if bump else 0), diff
    flashed = [l for l in fw[:P].decode('latin1').split('\r') if l.rstrip().endswith('flash-BootROM') and not l.startswith(('\\', ':'))]
    if mode == 'safe':
        assert flashed == ['sboot >s.offset l@ sboot >s.size l@ flash-BootROM'], flashed
        print('  emulated Forth check-file/build-image: OK; update-firmware flashes ONLY the main image')
    else:
        assert [l.split()[0] for l in flashed] == ['sboot', 'sbb', 'snv', 'srec'], flashed
        print('  emulated Forth check-file/build-image: OK; Apple\'s Forth unchanged: main, boot block, NVRAM, recovery')
        print('  boot block + recovery = Apple stock 4.1.7f4; main = ' + os.path.basename(xga_p))

    # ---- 2. updater app
    assert app[:12] == b'Joy!peffpwpc'
    cur = bytes(app[APP_PATCH_OFF:APP_PATCH_OFF + 4])
    assert cur == APP_OLD, f'unexpected app bytes {cur.hex()}'
    if bump:
        lo = int(bump, 16) & 0xffff
        for code_off, reg in ((0x5f50, 5), (0x7614, 3)):     # isValid file check, startup "up-to-date" check
            o = 0x80 + code_off
            old = struct.pack('>I', 0x38000000 | (reg << 21) | 0x17f4)
            assert bytes(app[o:o + 4]) == old, (hex(code_off), app[o:o + 4].hex())
            app[o:o + 4] = struct.pack('>I', 0x38000000 | (reg << 21) | lo)
            print(f'  app: version constant at code {code_off:#x}: li r{reg},0x17f4 -> li r{reg},{lo:#x}')
    if app_mode == 'stock':
        print('  app: unmodified Apple updater')
    else:
      app[APP_PATCH_OFF:APP_PATCH_OFF + 4] = APP_NEW
      print(f'  app: pre-flash dispatch: equal version -> update path, at data fork {APP_PATCH_OFF:#x}: {APP_OLD.hex()} -> {APP_NEW.hex()}')

    # ---- outputs: MacBinary files
    mbflags = lambda f: f['fflags'] & ~0x0101          # drop onDesk / inited, per MacBinary
    print(f"  Finder flags: firmware {fwf['fflags']:#06x}, app {appf['fflags']:#06x}")
    mb_fw = macbinary('iBook Firmware', fwf['type'], fwf['creator'], mbflags(fwf), bytes(fw), fw_rsrc)
    mb_app = macbinary('iBook Firmware Updater', appf['type'], appf['creator'], mbflags(appf), bytes(app), app_rsrc)
    open(os.path.join(outdir, 'iBook Firmware.bin'), 'wb').write(mb_fw)
    open(os.path.join(outdir, 'iBook Firmware Updater.bin'), 'wb').write(mb_app)

    # ---- outputs: patched HFS volume (files are contiguous and keep their size)
    def write_fork(f, which, content):
        exts = f['dext' if which == 'd' else 'rext']
        (st, cnt), = [e for e in exts if e[1]]
        o = h.alst * 512 + st * h.blk
        assert cnt * h.blk >= len(content)
        vol[o:o + len(content)] = content
    write_fork(fwf, 'd', fw)
    write_fork(appf, 'd', app)
    h2 = M.HFS(bytes(vol))
    f2 = {f['name']: f for f in h2.files() if not f.get('dir')}
    assert h2.fork(f2['iBook Firmware'], 'd') == bytes(fw) and h2.fork(f2['iBook Firmware Updater'], 'd') == bytes(app)
    open(os.path.join(outdir, 'iBook Firmware Update XGA.img'), 'wb').write(vol)
    for fn in sorted(os.listdir(outdir)):
        p = os.path.join(outdir, fn)
        print(f'  wrote {p}  ({os.path.getsize(p)} bytes, sha1 {hashlib.sha1(open(p, "rb").read()).hexdigest()[:12]})')


if __name__ == '__main__':
    main(*sys.argv[1:8])
