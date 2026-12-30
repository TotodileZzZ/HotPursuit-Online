"""Fotos de perfil: cada jogo pede http://servidor:42231/foto/TAMANHO/NUMERO (s = 64, m = 128, l = 256 pixels).
A foto fica em dados/fotos/NOME_s.png, _m.png e _l.png (tools/poe_foto.py cria as tres), ou PLATAFORMA-NOME_s.png quando
duas contas tem o mesmo nome. Sem foto, sai um quadrado colorido com a primeira letra do nome."""
import re, struct, zlib
LADO = {"s": 64, "m": 128, "l": 256}
CORES = [(196, 60, 52), (44, 116, 196), (46, 140, 84), (202, 126, 30), (124, 76, 178), (24, 138, 148), (176, 62, 122), (92, 104, 122)]
L = "7E1111117E 7F49494936 3E41414122 7F4141221C 7F49494941 7F09090901 3E4149497A 7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F020C027F 7F0408107F 3E4141413E 7F09090906 3E4151215E 7F09192946 4649494931 01017F0101 3F4040403F 1F2040201F 3F4038403F 6314081463 0708700807 6151494543".split()
N = "3E5149453E 00427F4000 4261514946 2141454B31 1814127F10 2745454539 3C4A494930 0171090503 3649494936 064949291E".split()
def png(lado, linhas):
    p = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + p(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 6, 0, 0, 0)) + p(b"IDAT", zlib.compress(b"".join(b"\0" + l for l in linhas), 9)) + p(b"IEND", b"")
def letra(nome, lado):
    c = next((x for x in nome.upper() if x.isascii() and x.isalnum()), "?"); fundo = bytes(CORES[zlib.crc32(nome.encode()) % len(CORES)]) + b"\xff"
    col = bytes.fromhex(L[ord(c) - 65] if c.isalpha() else N[int(c)] if c.isdigit() else "0201510906"); k = lado // 10; x0 = (lado - 5 * k) // 2; y0 = (lado - 7 * k) // 2; r = []
    for y in range(lado):
        b = (y - y0) // k; r.append(b"".join(b"\xff\xff\xff\xff" if 0 <= b < 7 and 0 <= (x - x0) // k < 5 and col[(x - x0) // k] >> b & 1 else fundo for x in range(lado)))
    return png(lado, r)
def foto(pasta, plat, nome, tam):
    n = re.sub(r"[^\w.\-]", "_", nome)
    for f in (pasta / ("%s-%s_%s.png" % (plat, n, tam)), pasta / ("%s_%s.png" % (n, tam))):
        if f.is_file(): return f.read_bytes(), True
    return letra(nome, LADO[tam]), False
