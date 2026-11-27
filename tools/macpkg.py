"""Classic Mac container helpers: MacBinary, resource forks, NDIF (.smi/.img), HFS."""
import struct
def parse_rsrc(r):
    doff,moff,dlen,mlen=struct.unpack('>IIII',r[:16])
    m=r[moff:moff+mlen]
    toff,noff=struct.unpack('>HH',m[24:28])
    tl=m[toff:]
    nt=struct.unpack('>H',tl[:2])[0]+1
    res={}
    for i in range(nt):
        typ,cnt,refoff=struct.unpack('>4sHH',tl[2+8*i:10+8*i])
        for j in range(cnt+1):
            rid,nof,attr_off=struct.unpack('>hHI',tl[refoff+12*j:refoff+12*j+8])
            off=attr_off&0xffffff
            L=struct.unpack('>I',r[doff+off:doff+off+4])[0]
            data=r[doff+off+4:doff+off+4+L]
            name=None
            if nof!=0xffff:
                nl=m[noff+nof]; name=m[noff+nof+1:noff+nof+1+nl].decode('mac_roman')
            res[(typ.decode('mac_roman'),rid)]=(name,data)
    return res

def adc_decompress(src):
    out=bytearray(); i=0; n=len(src)
    while i<n:
        b=src[i]; i+=1
        if b&0x80:
            L=(b&0x7f)+1; out+=src[i:i+L]; i+=L
        elif b&0x40:
            L=(b&0x3f)+4; off=(src[i]<<8)|src[i+1]; i+=2
            for _ in range(L): out.append(out[-off-1])
        else:
            L=((b>>2)&0xf)+3; off=((b&3)<<8)|src[i]; i+=1
            for _ in range(L): out.append(out[-off-1])
    return bytes(out)
def ndif_extract(data,bcem):
    n=struct.unpack('>I',bcem[0x7c:0x80])[0]
    ents=[]
    for k in range(n):
        e=bcem[0x80+12*k:0x80+12*k+12]
        sec=int.from_bytes(e[0:3],'big'); typ=e[3]; off,ln=struct.unpack('>II',e[4:12])
        ents.append((sec,typ,off,ln))
    total=ents[-1][0]
    img=bytearray(total*512)
    for k,(sec,typ,off,ln) in enumerate(ents[:-1]):
        nsec=ents[k+1][0]-sec
        if typ==0: chunk=bytes(nsec*512)
        elif typ==2: chunk=data[off:off+ln]
        elif typ==0x83: chunk=adc_decompress(data[off:off+ln])
        else: raise ValueError(hex(typ))
        assert len(chunk)==nsec*512,(hex(sec),typ,len(chunk),nsec*512)
        img[sec*512:(sec+nsec)*512]=chunk
    return bytes(img),ents

class HFS:
    def __init__(s,img):
        s.img=img; m=img[1024:1024+512]; assert m[:2]==b'BD'
        s.blk=struct.unpack('>I',m[0x14:0x18])[0]; s.alst=struct.unpack('>H',m[0x1c:0x1e])[0]
        s.vname=m[0x24:0x24+1+m[0x24]][1:].decode('mac_roman')
        s.xt_ext=[struct.unpack('>HH',m[0x86+4*i:0x8a+4*i]) for i in range(3)]
        s.ct_size=struct.unpack('>I',m[0x92:0x96])[0]
        s.ct_ext=[struct.unpack('>HH',m[0x96+4*i:0x9a+4*i]) for i in range(3)]
        s.cat=s.read_ext(s.ct_ext,s.ct_size)
    def read_ext(s,exts,size):
        out=bytearray()
        for st,cnt in exts:
            if cnt==0: continue
            o=s.alst*512+st*s.blk; out+=s.img[o:o+cnt*s.blk]
        assert len(out)>=size, 'extents overflow file needed'
        return bytes(out[:size])
    def files(s):
        c=s.cat; ns=512
        hdr=c[14:14+106]; first_leaf=struct.unpack('>I',hdr[10:14])[0]
        node=first_leaf; res=[]
        while node:
            nd=c[node*ns:(node+1)*ns]
            flink,blink,kind,height,nrec=struct.unpack('>IIbbH',nd[:12])
            offs=[struct.unpack('>H',nd[ns-2-2*i:ns-2*i])[0] for i in range(nrec)]
            for o in offs:
                kl=nd[o]; key=nd[o:o+1+kl]
                parent=struct.unpack('>I',key[2:6])[0]; name=key[7:7+key[6]].decode('mac_roman')
                ro=o+1+kl; ro+=ro&1; rec=nd[ro:]
                t=rec[0]
                if t==2:
                    f=dict(parent=parent,name=name,type=rec[4:8],creator=rec[8:12],fflags=struct.unpack('>H',rec[12:14])[0],id=struct.unpack('>I',rec[0x14:0x18])[0],
                           dlen=struct.unpack('>I',rec[0x1a:0x1e])[0],rlen=struct.unpack('>I',rec[0x24:0x28])[0],
                           dext=[struct.unpack('>HH',rec[0x4a+4*i:0x4e+4*i]) for i in range(3)],
                           rext=[struct.unpack('>HH',rec[0x56+4*i:0x5a+4*i]) for i in range(3)])
                    res.append(f)
                elif t==1:
                    res.append(dict(parent=parent,name=name,dir=True,id=struct.unpack('>I',rec[6:10])[0]))
            node=flink
        return res
    def fork(s,f,which):
        return s.read_ext(f['dext' if which=='d' else 'rext'], f['dlen' if which=='d' else 'rlen'])

