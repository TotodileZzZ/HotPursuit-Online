"""Abre um executavel de Switch (NSO0): nso.py ARQUIVO SAIDA  grava a imagem descomprimida, ja com os enderecos da memoria"""
import struct,sys,hashlib
def lz4(b,n):
    o=bytearray(); i=0; L=len(b)
    while i<L:
        t=b[i]; i+=1; k=t>>4
        if k==15:
            while True:
                x=b[i]; i+=1; k+=x
                if x!=255: break
        o+=b[i:i+k]; i+=k
        if i>=L: break
        d=b[i]|b[i+1]<<8; i+=2; k=(t&15)
        if k==15:
            while True:
                x=b[i]; i+=1; k+=x
                if x!=255: break
        k+=4; s=len(o)-d
        if d>=k: o+=o[s:s+k]
        else:
            p=bytes(o[s:]); o+=(p*(k//d+1))[:k]
    assert len(o)==n,(len(o),n); return bytes(o)
def abre(arq):
    d=open(arq,'rb').read(); assert d[:4]==b'NSO0'; fl=struct.unpack_from('<I',d,0xc)[0]; img=bytearray(); seg=[]
    for i in range(3):
        fo,mo,sz=struct.unpack_from('<III',d,0x10+16*i); c=struct.unpack_from('<I',d,0x60+4*i)[0]; b=d[fo:fo+c]
        if fl>>i&1: b=lz4(b,sz)
        if fl>>(i+3)&1: assert hashlib.sha256(b).digest()==d[0xa0+32*i:0xc0+32*i],'segmento %d nao confere'%i
        img=img.ljust(mo,b'\0')+b; seg.append((mo,sz))
    return bytes(img),seg,d[0x40:0x54].hex().upper()
if __name__=='__main__':
    m,s,b=abre(sys.argv[1]); open(sys.argv[2],'wb').write(m); print('build id',b,'segmentos',[(hex(a),hex(n)) for a,n in s],'total',hex(len(m)))
