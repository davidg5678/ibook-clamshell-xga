import ctypes,sys
cs=ctypes.CDLL('/opt/homebrew/opt/capstone/lib/libcapstone.dylib')
class Insn(ctypes.Structure):
    _fields_=[('id',ctypes.c_uint),('address',ctypes.c_uint64),('size',ctypes.c_uint16),('bytes',ctypes.c_ubyte*24),('mnemonic',ctypes.c_char*32),('op_str',ctypes.c_char*160),('detail',ctypes.c_void_p)]
CS_ARCH_PPC=4; CS_MODE_BIG_ENDIAN=1<<31; CS_MODE_32=1<<2
def disasm(code, base=0):
    h=ctypes.c_size_t()
    assert cs.cs_open(CS_ARCH_PPC, CS_MODE_32|CS_MODE_BIG_ENDIAN, ctypes.byref(h))==0
    cs.cs_disasm.restype=ctypes.c_size_t
    out=[]
    for off in range(0,len(code),4):
        w=code[off:off+4]
        ins=ctypes.POINTER(Insn)()
        n=cs.cs_disasm(h, w, 4, base+off, 1, ctypes.byref(ins))
        if n: out.append((base+off, w.hex(), ins[0].mnemonic.decode(), ins[0].op_str.decode())); cs.cs_free(ins,n)
        else: out.append((base+off, w.hex(), '.long', '0x'+w.hex()))
    return out
if __name__=='__main__':
    code=open(sys.argv[1],'rb').read()
    for a,hx,m,o in disasm(code): print(f"{a:6x}  {hx}  {m:8s} {o}")
