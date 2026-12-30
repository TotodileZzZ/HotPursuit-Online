"""
TDF do Blaze 15: le e escreve. Cada estrutura vira um dicionario {"TAG:tipo": valor}:
  i inteiro   s texto   b bytes (hex)   t estrutura   f decimal (4 bytes, hex)   T tempo
  l<x> lista de x   m<k><v> mapa   u uniao [n, {campo}] ou None   g generico [id, {campo}] ou None
  o tipo de objeto [a,b]   d objeto [a,b,c]   v valor solto [id do tipo, valor] ou None
"""
import struct
NUM = "isbtlmugodfTv"            # posicao = codigo do tipo no fio
COD = {c: i for i, c in enumerate(NUM)}

def le_int(b, o):
    x = b[o]; o += 1; v = x & 0x3f; s = 6; neg = x & 0x40
    while x & 0x80: x = b[o]; o += 1; v |= (x & 0x7f) << s; s += 7
    return (-v if neg else v), o
def es_int(v):
    n = -v if v < 0 else v; x = (n & 0x3f) | (0x40 if v < 0 else 0); n >>= 6; r = bytearray()
    while n: r.append(x | 0x80); x = n & 0x7f; n >>= 7
    r.append(x); return bytes(r)
def le_tag(b, o): v = int.from_bytes(b[o:o+3], "big"); return "".join(chr(((v >> s) & 63) + 32) for s in (18, 12, 6, 0)).rstrip()
def es_tag(t): v = 0; t = t.ljust(4); v = sum((ord(c) - 32) << s for c, s in zip(t, (18, 12, 6, 0))); return v.to_bytes(3, "big")

def le_val(c, b, o):
    """devolve (tipo completo, valor, posicao)"""
    t = NUM[c]
    if t in "iT": v, o = le_int(b, o); return t, v, o
    if t == "s": n, o = le_int(b, o); return t, b[o:o+n-1].decode("utf8", "surrogateescape"), o + n
    if t == "b": n, o = le_int(b, o); return t, b[o:o+n].hex(), o + n
    if t == "t": v, o = le(b, o); return t, v, o
    if t == "f": return t, b[o:o+4].hex(), o + 4
    if t == "l":
        s = b[o]; n, o = le_int(b, o + 1); r = []; k = NUM[s]
        for _ in range(n):
            q, v, o = le_val(s, b, o); r.append(v if len(q) == 1 else {":" + q: v})
        return "l" + k, r, o
    if t == "m":
        a, w = b[o], b[o+1]; n, o = le_int(b, o + 2); r = []
        for _ in range(n):
            _, x, o = le_val(a, b, o); q, v, o = le_val(w, b, o); r.append([x, v if len(q) == 1 else {":" + q: v}])
        return "m" + NUM[a] + NUM[w], ({x: y for x, y in r} if NUM[a] == "s" else r), o
    if t == "u":
        k = b[o]; o += 1
        if k == 0x7f: return t, None, o
        g = le_tag(b, o); q, v, o = le_val(b[o+3], b, o + 4); return t, [k, {g + ":" + q: v}], o
    if t == "g":
        p = b[o]; o += 1
        if not p: return t, None, o
        i, o = le_int(b, o); g = le_tag(b, o); q, v, o = le_val(b[o+3], b, o + 4)
        if b[o]: raise ValueError("generico sem fim em %x" % o)
        return t, [i, {g + ":" + q: v}], o + 1
    if t == "o": x, o = le_int(b, o); y, o = le_int(b, o); return t, [x, y], o
    if t == "d": x, o = le_int(b, o); y, o = le_int(b, o); z, o = le_int(b, o); return t, [x, y, z], o
    p = b[o]; o += 1                                         # v
    if not p: return t, None, o
    i, o = le_int(b, o); _, v, o = le_val(1 if i == 6 else 0, b, o)
    if b[o]: raise ValueError("valor solto tipo %x em %x" % (i, o))
    return t, [i, v], o + 1

def le(b, o=0, topo=False):
    r = {}
    while o < len(b):
        if b[o] == 0 and not topo: return r, o + 1
        g = le_tag(b, o); q, v, o = le_val(b[o+3], b, o + 4); r[g + ":" + q] = v
    return r, o

def es_val(q, v):
    t = q[0]
    if t in "iT": return es_int(int(v))
    if t == "s": x = v.encode("utf8", "surrogateescape") + b"\0"; return es_int(len(x)) + x
    if t == "b": x = bytes.fromhex(v); return es_int(len(x)) + x
    if t == "t": return es(v) + b"\0"
    if t == "f": return bytes.fromhex(v) if isinstance(v, str) else struct.pack(">f", v)
    el = lambda k, x: es_val(next(iter(x))[1:], next(iter(x.values()))) if k in "lm" and isinstance(x, dict) else es_val(k, x)
    if t == "l": return bytes([COD[q[1]]]) + es_int(len(v)) + b"".join(el(q[1], x) for x in v)
    if t == "m":
        it = list(v.items()) if isinstance(v, dict) else v
        return bytes([COD[q[1]], COD[q[2]]]) + es_int(len(it)) + b"".join(es_val(q[1], a) + el(q[2], x) for a, x in it)
    if t == "u": return b"\x7f" if v is None else bytes([v[0]]) + es(v[1])
    if t == "g": return b"\0" if v is None else b"\1" + es_int(v[0]) + es(v[1]) + b"\0"
    if t in "od": return b"".join(es_int(x) for x in v)
    return b"\0" if v is None else b"\1" + es_int(v[0]) + es_val("s" if v[0] == 6 else "i", v[1]) + b"\0"

def es(d):
    r = []
    for k, v in d.items(): g, q = k.split(":", 1); g = es_tag(g); r.append((g, g + bytes([COD[q[0]]]) + es_val(q, v)))
    return b"".join(x for _, x in sorted(r, key=lambda y: y[0]))

def simples(v):
    """tira os tipos, para consultar"""
    if isinstance(v, dict): return {k.split(":", 1)[0] if ":" in k else k: simples(x) for k, x in v.items()}
    if isinstance(v, list): return [simples(x) for x in v]
    return v
