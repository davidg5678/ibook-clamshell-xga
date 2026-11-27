#!/usr/bin/env python3
"""Minimal KDP (Kernel Debugging Protocol) client for a PowerPC Mac OS X kernel.

Talks to a 10.4 PPC kernel that has entered the debugger (boot-args debug=0x14e,
then an NMI / panic), over UDP port 41139.  Modern lldb has no PPC KDP support and
Apple's gdb needs an old Mac, so this speaks the protocol directly.

    python3 -I tools/kdp_client.py <ip> info
    python3 -I tools/kdp_client.py <ip> regs
    python3 -I tools/kdp_client.py <ip> bt   [--kextstat dm.txt]
    python3 -I tools/kdp_client.py <ip> mem  <addr> <len>
    python3 -I tools/kdp_client.py <ip> dump <addr> <len> <outfile>
    python3 -I tools/kdp_client.py <ip> all  <outdir> [--kextstat dm.txt]   (regs + bt + stack + code around PC)

Everything is read-only.  The session is never disconnected (a disconnect would
let the frozen kernel continue), so the iBook stays stopped for repeated reads.
"""
import os, re, socket, struct, sys, time

KDP_PORT = 41139
CONNECT, DISCONNECT, HOSTINFO, VERSION, MAXBYTES, READMEM, WRITEMEM, READREGS = range(8)
EXCEPTION = 13
KERNELVERSION = 24
PPC_THREAD_STATE, PPC_EXCEPTION_STATE = 1, 3
ERRS = {0: 'ok', 1: 'already connected', 2: 'bad nbytes', 3: 'bad access', 4: 'max breakpoints',
        5: 'breakpoint not found', 6: 'unimplemented/bad flavor'}


class KDP:
    def __init__(self, ip, local_port=0, timeout=1.0, little=False):
        self.ip = ip
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind(('', local_port))
        self.s.settimeout(timeout)
        self.port = self.s.getsockname()[1]
        self.seq = 0
        self.key = 0x58474131          # 'XGA1', our session key
        self.little = little            # header bit-field layout; PPC target = big-endian

    def _hdr(self, req, length, seq, reply=False):
        b0 = ((req & 0x7f) | (0x80 if reply else 0)) if self.little else (((req & 0x7f) << 1) | (1 if reply else 0))
        return bytes([b0, seq & 0xff]) + struct.pack('>HI', length, self.key)

    def _parse(self, pkt):
        b0 = pkt[0]
        req, rep = ((b0 & 0x7f), b0 >> 7) if self.little else ((b0 >> 1), b0 & 1)
        seq = pkt[1]
        length, key = struct.unpack('>HI', pkt[2:8])
        return req, rep, seq, length, key

    def request(self, req, body=b'', tries=8):
        seq = self.seq
        pkt = self._hdr(req, 8 + len(body), seq) + body
        for _ in range(tries):
            self.s.sendto(pkt, (self.ip, KDP_PORT))
            t_end = time.time() + self.s.gettimeout()
            while time.time() < t_end:
                try:
                    data, addr = self.s.recvfrom(2048)
                except socket.timeout:
                    break
                if len(data) < 8:
                    continue
                r, rep, rseq, ln, key = self._parse(data)
                if not rep:                      # target-initiated (exception notice): ack it
                    if r == EXCEPTION:
                        self.s.sendto(self._hdr(r, 8, rseq, reply=True), addr)
                    continue
                if r == req and rseq == seq:
                    self.seq = (self.seq + 1) & 0xff
                    return data[8:ln]
        raise TimeoutError(f'no reply to request {req} from {self.ip}')

    @staticmethod
    def _err(body):
        e = struct.unpack('>I', body[:4])[0]
        if e:
            raise RuntimeError(f'KDP error {e} ({ERRS.get(e, "?")})')
        return body[4:]

    def connect(self):
        body = struct.pack('>HH', self.port, self.port) + b'xga-kdp\0'
        try:
            r = self.request(CONNECT, body, tries=4)
        except TimeoutError:
            self.little = not self.little       # try the other header layout once
            r = self.request(CONNECT, body, tries=4)
        e = struct.unpack('>I', r[:4])[0]
        if e not in (0, 1):
            raise RuntimeError(f'connect refused: {e} ({ERRS.get(e, "?")})')
        return e

    def hostinfo(self):
        return struct.unpack('>III', self.request(HOSTINFO)[:12])

    def version(self):
        return struct.unpack('>II', self.request(VERSION)[:8])

    def kernelversion(self):
        try:
            return self.request(KERNELVERSION, tries=2).split(b'\0')[0].decode('ascii', 'replace')
        except Exception as ex:
            return f'(n/a: {ex})'

    def regs(self, flavor=PPC_THREAD_STATE, cpu=0):
        d = self._err(self.request(READREGS, struct.pack('>HH', cpu, flavor)))
        return struct.unpack('>%dI' % (len(d) // 4), d[:len(d) // 4 * 4])

    def read(self, addr, n, chunk=512):
        out = b''
        while n > 0:
            k = min(n, chunk)
            out += self._err(self.request(READMEM, struct.pack('>II', addr, k)))[:k]
            addr += k; n -= k
        return out

    def word(self, addr):
        return struct.unpack('>I', self.read(addr, 4))[0]


THREAD_NAMES = ['srr0(PC)', 'srr1(MSR)'] + [f'r{i}' for i in range(32)] + ['cr', 'xer', 'lr', 'ctr', 'mq', 'vrsave']


def load_kexts(path):
    """Parse kextstat output (e.g. the logger's dm.txt) -> [(start, end, name)]."""
    ks = []
    if not path:
        return ks
    for line in open(path, errors='replace'):
        m = re.match(r'\s*\d+\s+\d+\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+0x[0-9a-f]+\s+(\S+)', line)
        if m and int(m.group(1), 16):
            a, sz = int(m.group(1), 16), int(m.group(2), 16)
            ks.append((a, a + sz, m.group(3)))
    return ks


def where(addr, ks):
    for a, e, n in ks:
        if a <= addr < e:
            return f'{n}+{addr - a:#x}'
    return 'kernel?' if addr < 0x400000 else ''


def backtrace(k, regs, ks, depth=24):
    pc, lr, sp = regs[0], regs[36], regs[3]
    lines = [f'  #0  pc {pc:#010x}  {where(pc, ks)}', f'      lr {lr:#010x}  {where(lr, ks)}  (valid if leaf)']
    seen = set()
    for i in range(1, depth):
        if sp in seen or sp == 0 or sp & 3:
            break
        seen.add(sp)
        try:
            nsp = k.word(sp)
            ret = k.word(nsp + 8) if nsp else 0
        except Exception as ex:
            lines.append(f'  stop: {ex}'); break
        if not nsp:
            break
        lines.append(f'  #{i:<2} ret {ret:#010x}  sp {nsp:#010x}  {where(ret, ks)}')
        sp = nsp
    return lines


def hexdump(base, data):
    out = []
    for i in range(0, len(data), 16):
        row = data[i:i + 16]
        out.append(f'{base + i:08x}  ' + ' '.join(row[j:j + 4].hex() for j in range(0, len(row), 4)))
    return '\n'.join(out)


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 1
    ip, cmd, rest = argv[0], argv[1], argv[2:]
    kpath = None
    if '--kextstat' in rest:
        i = rest.index('--kextstat'); kpath = rest[i + 1]; del rest[i:i + 2]
    ks = load_kexts(kpath)
    k = KDP(ip)
    e = k.connect()
    print(f'connected to {ip} (header layout {"LE" if k.little else "BE"}){" [was already connected]" if e == 1 else ""}')
    if cmd == 'info':
        print('hostinfo (cpus_mask, cpu_type, cpu_subtype):', k.hostinfo())
        print('version (version, feature):', k.version())
        print('kernel:', k.kernelversion())
    elif cmd == 'regs':
        r = k.regs()
        for n, v in zip(THREAD_NAMES, r):
            print(f'  {n:>10} = {v:#010x}  {where(v, ks) if n in ("srr0(PC)", "lr", "ctr") else ""}')
        try:
            x = k.regs(PPC_EXCEPTION_STATE)
            print(f'  dar={x[0]:#010x} dsisr={x[1]:#010x} exception={x[2]:#x}')
        except Exception as ex:
            print('  (exception state n/a:', ex, ')')
    elif cmd == 'bt':
        print('\n'.join(backtrace(k, k.regs(), ks)))
    elif cmd == 'mem':
        a, n = int(rest[0], 0), int(rest[1], 0)
        print(hexdump(a, k.read(a, n)))
    elif cmd == 'dump':
        a, n, f = int(rest[0], 0), int(rest[1], 0), rest[2]
        open(f, 'wb').write(k.read(a, n)); print(f'wrote {n} bytes from {a:#x} to {f}')
    elif cmd == 'all':
        od = rest[0]; os.makedirs(od, exist_ok=True)
        r = k.regs()
        rep = ['== registers'] + [f'  {n:>10} = {v:#010x}  {where(v, ks) if n in ("srr0(PC)", "lr", "ctr") else ""}' for n, v in zip(THREAD_NAMES, r)]
        try:
            x = k.regs(PPC_EXCEPTION_STATE); rep.append(f'  dar={x[0]:#010x} dsisr={x[1]:#010x} exception={x[2]:#x}')
        except Exception as ex:
            rep.append(f'  (exception state n/a: {ex})')
        rep += ['', '== backtrace'] + backtrace(k, r, ks)
        pc, sp = r[0], r[3]
        for name, a, n in (('code_at_pc', (pc & ~3) - 0x200, 0x400), ('stack', sp, 0x800)):
            try:
                d = k.read(a, n); open(os.path.join(od, f'{name}_{a:08x}.bin'), 'wb').write(d)
                rep += ['', f'== {name} @ {a:#x}', hexdump(a, d)]
            except Exception as ex:
                rep += ['', f'== {name}: {ex}']
        for a, e, n in ks:                        # whole ndrv image, to map PC -> ROM driver code
            if 'ndrv' in n:
                try:
                    open(os.path.join(od, f'ndrv_{a:08x}.bin'), 'wb').write(k.read(a, e - a)); rep.append(f'saved {n} image')
                except Exception as ex:
                    rep.append(f'ndrv image read failed: {ex}')
        txt = '\n'.join(rep); open(os.path.join(od, 'report.txt'), 'w').write(txt + '\n'); print(txt)
    else:
        print(__doc__); return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
