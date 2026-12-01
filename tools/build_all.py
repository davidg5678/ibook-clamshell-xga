#!/usr/bin/env python3
"""Build everything from Apple's "iBook Firmware Update 4.1.7" in one go.

    python3 -I tools/build_all.py input/iBook_FWUpdate_4.1.7.smi.bin [--diskdrv]

Writes to out/:
  stock_4.1.7f4.bin            Apple's stock ROM, rebuilt from the updater (reference)
  clamshell_xga.bin            the XGA ROM (+ _build.log), checked by verify_xga_rom.py
  clamshell_xga_v1.0_main.bin  its main image alone (0x80000-0xFFFFF, 512 KB), for external
                               programmers: tools/make_flash_image.py merges it into a dump
  xga_package/                 the flashable XGA updater (main image only, version 4.1.7f5)
  restore_stock_4.1.7/         Apple's stock 4.1.7 update, accepted as a reinstall (undo)
  clamshell_xga_diskdrv.bin    (--diskdrv) test ROM whose driver Mac OS X rejects, so it
                               uses the ATIDriver on disk; see docs/DEVELOPING.md

Then compares every output with SHA1SUMS in the repository root and exits non-zero
on any mismatch.
"""
import hashlib, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out')
BUMP = '000417F5'                      # main-only re-flash on a 4.1.7f4 boot block


def run(script, *args):
    cmd = [sys.executable, '-I', os.path.join(HERE, script), *args]
    print('\n$ ' + ' '.join(os.path.relpath(a, ROOT) if os.path.isabs(a) else a for a in cmd[2:]), flush=True)
    r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = r.stdout.strip().splitlines()
    print('\n'.join(tail[-6:]))
    if r.returncode:
        print(r.stdout)
        sys.exit(f'{script} failed')
    return r.stdout


def sha1(p):
    return hashlib.sha1(open(p, 'rb').read()).hexdigest()


def main(smi, diskdrv):
    os.makedirs(OUT, exist_ok=True)
    o = lambda *p: os.path.join(OUT, *p)
    run('base_rom.py', smi, o('stock_4.1.7f4.bin'))
    run('build_xga_rom.py', smi, o('clamshell_xga.bin'))
    run('verify_xga_rom.py', smi, o('clamshell_xga.bin'))
    open(o('clamshell_xga_v1.0_main.bin'), 'wb').write(open(o('clamshell_xga.bin'), 'rb').read()[0x80000:])
    # XGA: main image only, presented as 4.1.7f5.  Restore: Apple's genuine full
    # 4.1.7 update, with the app patched to accept a same-version reinstall.
    for name, rom, args in (('xga_package', 'clamshell_xga.bin', ('safe', 'patched', BUMP)),
                            ('restore_stock_4.1.7', 'stock_4.1.7f4.bin', ('full', 'patched'))):
        shutil.rmtree(o(name), ignore_errors=True)
        run('build_updater.py', smi, smi, o(rom), o(name), *args)
    os.rename(o('restore_stock_4.1.7', 'iBook Firmware Update XGA.img'),
              o('restore_stock_4.1.7', 'iBook Firmware Restore stock 4.1.7.img'))
    run('predict_full_update.py', o('xga_package', 'iBook Firmware.bin'), o('stock_4.1.7f4.bin'),
        o('xga_package', 'expected_rom.bin'))
    if diskdrv:
        run('build_xga_rom.py', smi, o('clamshell_xga_diskdrv.bin'), '--old-ndrv-date')

    print('\n== checksums (SHA1SUMS)')
    want = {}
    for line in open(os.path.join(ROOT, 'SHA1SUMS')):
        if line.strip() and not line.startswith('#'):
            h, p = line.split(None, 1)
            want[p.strip()] = h
    bad = 0
    for p, h in want.items():
        full = os.path.join(ROOT, p)
        if not os.path.exists(full):
            if p.startswith('out/') and 'diskdrv' in p and not diskdrv:
                continue
            got = 'missing'
        else:
            got = sha1(full)
        ok = got == h
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {p}" + ('' if ok else f'\n       want {h}\n       got  {got}'))
    if bad:
        sys.exit(f'{bad} checksum(s) differ')
    print('\nAll outputs match. Flash out/xga_package/ (see docs/FLASHING.md).')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    main(os.path.abspath(args[0]), '--diskdrv' in sys.argv)
