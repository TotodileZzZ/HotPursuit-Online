"""Mostra uma gravacao gNNN.bin: le_gravacao.py arquivo [--tudo]"""
import sys,struct
N={1:'INICIO',2:'CONECTA',3:'ENVIA',4:'RECEBE',5:'HTTP-URL',6:'HTTP-ENVIA',7:'HTTP-RECEBE',8:'NAVEGADOR',9:'PSN-CODIGO',10:'UDP-ENVIA',11:'UDP-RECEBE',12:'PERDIDOS'}
def regs(p):
    b=open(p,'rb').read(); o=0
    while o+48<=len(b):
        m,t,n,orig,q,quem=struct.unpack_from('<IIIIQQ',b,o); assert m==0x31475048,hex(o)
        yield t,q,quem,orig,b[o+32:o+48],b[o+48:o+48+n]; o+=48+n
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8',errors='replace'); host={}; tudo='--tudo' in sys.argv; c={}
    for t,q,w,orig,ex,d in regs(sys.argv[1]):
        c[N[t]]=c.get(N[t],0)+1
        if t==2: s,ip,po=struct.unpack_from('<III',ex); host[w]='%s:%d'%(d.decode('latin1'),po); print('%9.3f CONECTA %s tls=%d ip=%08x'%(q/1e6,host[w],s,ip))
        elif t in(3,4): print('%9.3f %-7s %s %d B %s'%(q/1e6,N[t],host.get(w,hex(w)),orig,d if tudo else d[:60]))
        elif t in(5,8,9): print('%9.3f %s %s'%(q/1e6,N[t],d.decode('latin1')[:300]))
    print(c)
