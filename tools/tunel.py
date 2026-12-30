# abre os pacotes do tunel (ProtoTunnel 1.1) entre os jogos. tunel.py GRAVACAO IP [chave...]; sem chave tenta todos os UUID da gravacao
import sys,re,struct,socket,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from le_gravacao import regs
class Rc4:
    def __init__(s,k,n=12):
        s.S=list(range(256)); s.i=s.j=0; j=0
        for i in range(256): j=(j+s.S[i]+k[i%len(k)])&255; s.S[i],s.S[j]=s.S[j],s.S[i]
        s.pula((n<<8) if n>1 else 0)
    def pula(s,n): s.usa(bytes(n))
    def usa(s,b):
        o=bytearray(b); S=s.S
        for x in range(len(o)):
            s.i=(s.i+1)&255; a=S[s.i]; s.j=(s.j+a)&255; c=S[s.j]; S[s.i]=c; S[s.j]=a; o[x]^=S[(a+c)&255]
        return bytes(o)
def abre(k,d,hm=0):
    h=11 if d[0]&128 else 4; r=Rc4(k); r.pula((struct.unpack_from('>H',d,2)[0]&0x7fff)*8); c=d[h:]; o=[]; p=0
    # tamanhos (2 bytes cada) e depois os dados
    t=b''; soma=0
    while p+2<=len(c):
        x=r.usa(c[p:p+2]); n=x[0]<<4|x[1]>>4; o.append((n,x[1]&15)); soma+=n; p+=2
        if p+soma+hm>=len(c): break
    return o,p+soma+hm-len(c),r.usa(c[p:])
def chave(sala,eu): return ('%s-%s-%s'%(sala,*sorted((sala,eu)))).encode()  # 6e9330 do eboot, ligacao 'hospedada'
if __name__=='__main__':
    f,ip=sys.argv[1:3]; R=[x for x in regs(f)]; al=socket.inet_aton(ip); u=[x.encode() for x in sys.argv[3:]]
    if not u: u=sorted(set(re.findall(rb'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',open(f,'rb').read())))
    P=[(q/1e6,'->' if t==10 else '<-',d) for t,q,w,o,ex,d in R if t in(10,11) and ex[4:8]==al and len(d)>11 and d[:2]==b'\x81\x01']
    for k in u:
        for hm in range(0,17):
            if all(abre(k,d,hm)[1]==0 for _,_,d in P[:6]): print('chave',k.decode(),'hmac',hm,'serve para os dois lados'); break
        else:
            for L in('->','<-'):
                for hm in range(0,17):
                    S=[d for _,l,d in P if l==L][:6]
                    if S and all(abre(k,d,hm)[1]==0 for d in S): print('chave',k.decode(),'hmac',hm,'so serve para',L)
    G={}
    for q,l,d in P:
        for k in u:
            for hm in(12,8,16,10,0):
                o,s,c=abre(k,d,hm)
                if s==0 and len(o)<9: print('%.3f %s %s'%(q,l,k.decode()[:4]),o,c.hex()[:260]); break
            else: continue
            break
        else: print('%.3f %s nao abriu'%(q,l),len(d))
