#!/usr/bin/env python3
"""Pack a folder into a classic StuffIt (SIT!) archive, uncompressed ("none" method),
keeping resource forks and Finder type/creator. Readable by StuffIt Expander on Mac OS 9.
Usage: mksit.py FOLDER OUT.sit"""
import os, struct, subprocess, sys

def crc16(data, crc=0):
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc

MAC_EPOCH = 2082844800
def macdate(t): return (int(t) + MAC_EPOCH) & 0xFFFFFFFF

def xattr(path, name):
    if name == 'com.apple.ResourceFork' and os.path.isfile(path):
        try:
            with open(path + '/..namedfork/rsrc', 'rb') as f: return f.read()
        except FileNotFoundError: return b''
    r = subprocess.run(['xattr', '-px', name, path], capture_output=True, text=True)
    return bytes.fromhex(r.stdout.replace(' ', '').replace('\n', '')) if r.returncode == 0 else b''

def macname(n):
    b = n.replace(':', '/').encode('mac_roman', 'replace')
    return b[:31] if len(b) > 31 else b

def header(rmeth, dmeth, name, ftype, creator, flags, ctime, mtime, rlen, dlen, rcrc, dcrc):
    h = struct.pack('>BBB63s4s4sHIIIIIIHH6x', rmeth, dmeth, len(name), name, ftype, creator,
                    flags, ctime, mtime, rlen, dlen, rlen, dlen, rcrc, dcrc)
    return h + struct.pack('>H', crc16(h))

def pack(path, out):
    name = macname(os.path.basename(path))
    st = os.stat(path)
    if os.path.isdir(path):
        fi = xattr(path, 'com.apple.FinderInfo')
        flags = struct.unpack('>H', fi[8:10])[0] if len(fi) >= 10 else 0
        out.append(header(32, 32, name, b'\0'*4, b'\0'*4, flags, macdate(st.st_birthtime), macdate(st.st_mtime), 0, 0, 0, 0))
        n = 0
        for child in sorted(os.listdir(path)):
            if child in ('.DS_Store',) or child.startswith('._'): continue
            pack(os.path.join(path, child), out); n += 1
        out.append(header(33, 33, b'', b'\0'*4, b'\0'*4, 0, 0, 0, 0, 0, 0, 0))
    else:
        fi = xattr(path, 'com.apple.FinderInfo').ljust(32, b'\0')
        rsrc = xattr(path, 'com.apple.ResourceFork')
        data = open(path, 'rb').read()
        flags = struct.unpack('>H', fi[8:10])[0] & ~0x0100   # clear "inited"
        out.append(header(0, 0, name, fi[0:4], fi[4:8], flags, macdate(st.st_birthtime), macdate(st.st_mtime),
                          len(rsrc), len(data), crc16(rsrc), crc16(data)))
        out.append(rsrc); out.append(data)

def main():
    src, dst = sys.argv[1].rstrip('/'), sys.argv[2]
    body = []
    pack(src, body)
    body = b''.join(body)
    total = 22 + len(body)
    arc = struct.pack('>4sHI4sB7x', b'SIT!', 1, total, b'rLau', 1) + body
    with open(dst, 'wb') as f: f.write(arc)
    # Finder type/creator so it opens in StuffIt Expander
    subprocess.run(['xattr', '-wx', 'com.apple.FinderInfo', (b'SIT!SIT!' + b'\0'*24).hex(), dst], check=True)
    print(f'{dst}: {total} bytes')

main()
