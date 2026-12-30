#!/usr/bin/env python3
"""Testa o hp_server com jogadores de mentira. teste.py [ip] [porta] [porta do redirecionador]"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import tunel
import asyncio, base64, json, re, socket, ssl, struct, sys
import tdf
IP = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"; PB = int(sys.argv[2]) if len(sys.argv) > 2 else 10142; PR = int(sys.argv[3]) if len(sys.argv) > 3 else 42230
T = ssl.create_default_context(); T.check_hostname = False; T.verify_mode = ssl.CERT_NONE
class J:
    async def liga(s, nome, plat=4, auth=None):
        s.nome = nome; s.n = 0; s.av = []; s.esp = {}; s.r, s.w = await asyncio.open_connection(IP, PB, ssl=T); s.t = asyncio.ensure_future(s.le())
        s.pre = await s.pede(9, 7, {"CDAT:t": {"SVCN:s": "nfs-hp_remaster-pc"}, "CINF:t": {"CPFT:i": plat}})
        await s.pede(9, 1, {"CFID:s": "Url"}); await s.pede(1, 10, {"AIDS:t": {"PLAT:i": plat}, "AUTH:s": auth or "HP1aaaaaaaa" + nome.ljust(29)}); s.pid = s.av[0][2]["PID"]
        await s.pede(9, 8, {}); await s.pede(30722, 20, {"INFO:t": {"ADDR:u": None}}); return s
    async def le(s):
        while True:
            c = await s.r.readexactly(16); n, m, co, cm = struct.unpack_from(">IHHH", c); b = await s.r.readexactly(m + n); d = tdf.simples(tdf.le(b[m:], topo=True)[0]); k = int.from_bytes(c[10:13], "big")
            if c[13] == 0x40: s.av.append((co, cm, d))
            elif k in s.esp: s.esp.pop(k).set_result((c[13], d))
    async def pede(s, co, cm, d):
        s.n += 1; f = s.esp[s.n] = asyncio.get_running_loop().create_future(); p = tdf.es(d); s.w.write(struct.pack(">IHHH", len(p), 0, co, cm) + s.n.to_bytes(3, "big") + bytes(3) + p); return (await asyncio.wait_for(f, 5))[1]
    async def espera(s, co, cm, t=8, f=lambda d: True):
        for _ in range(int(t * 20)):
            for i, x in enumerate(s.av):
                if x[:2] == (co, cm) and f(x[2]): return s.av.pop(i)[2]
            await asyncio.sleep(.05)
        raise AssertionError("%s nao recebeu %d/%d" % (s.nome, co, cm))
def ok(t, c): print(("ok   " if c else "FALHA"), t); assert c, t
TM = {"PLAYER_CAPACITY:i": 8}
def attr(**k): return {a: [6, v] if isinstance(v, str) else [20, v] for a, v in k.items()}
async def web(linha, cab="", corpo=b""):
    r, w = await asyncio.open_connection(IP, PR + 1); w.write(("%s HTTP/1.1\r\nHost: hps.ea.com:42231\r\n%sContent-Length: %d\r\n\r\n" % (linha, cab, len(corpo))).encode() + corpo)
    h = (await r.readuntil(b"\r\n\r\n")).decode(); n = int(re.search(r"Content-Length: (\d+)", h)[1]); c = await r.readexactly(n); w.close(); return h, c
async def login_switch(sub, nick):
    """o caminho do Switch, sem plugin: token da conta -> codigo -> token -> codigo do Blaze"""
    e = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("="); jwt = "%s.%s.x" % (e({"alg": "RS256"}), e({"sub": sub})); A = "/connect/auth?client_id=%s&response_type=code&redirect_uri=http%%3A%%2F%%2F127.0.0.1%%2Flogin_successful.html"
    h, _ = await web("GET " + A % "ALASKA_NFS_HP_NX_CLIENT", "nx_code: abc\r\nnsatoken: %s\r\nnsa_nickname: %s\r\n" % (jwt, nick)); c = re.search(r"code=(\S+)", h)[1]
    _, x = await web("POST /connect/token", "Content-Type: application/x-www-form-urlencoded\r\n", b"grant_type=authorization_code&code=" + c.encode()); k = json.loads(x)["access_token"]
    _, x = await web("GET /connect/tokeninfo", "access_token: %s\r\n" % k); i = json.loads(x); h, _ = await web("GET " + A % "ALASKA_NFS_HP_COM_BLZ_SERVER", "access_token: %s\r\n" % k); return re.search(r"code=(\S+)", h)[1], i
async def main():
    r, w = await asyncio.open_connection(IP, PR, ssl=T); x = b"<serverinstancerequest><name>nfs-hp_remaster-pc</name></serverinstancerequest>"
    w.write(b"POST /redirector/getServerInstance HTTP/1.1\r\nContent-Length: %d\r\n\r\n" % len(x) + x); h = (await r.read()).decode(); ok("redirecionador devolve a porta do Blaze", "<port>%d</port>" % PB in h)
    a = await J().liga("Ana"); b = await J().liga("Beto", 20); ok("login e contas separadas", a.pid != b.pid and a.pid > 1000000)
    j = await a.pede(2049, 19, {"PARM:mss": {"getComponent": "online_menu", "pName": "Ana"}}); ok("menu online", "QUICK MATCH" in j["JSON"])
    g = await a.pede(4, 10, {"TMPA:msv": attr(PLAYER_CAPACITY=8, OPEN_TO_MATCHMAKE=1, cartier="3", playlist="529909", visibility=4), "TMPN:s": "crossplay"}); G = g["GID"]
    s = await a.espera(4, 20); ok("dono recebe a sala", s["GAME"]["GID"] == G and s["PROS"][0]["PID"] == a.pid and s["GAME"]["ATTR"]["visibility"] == "4")
    await a.pede(4, 3, {"GID:i": G, "GSTA:i": 130}); ok("estado da sala", (await a.espera(4, 100))["GSTA"] == 130)
    await a.pede(4, 8, {"GID:i": G, "PID:i": a.pid, "ATTR:mss": {"ready": "1"}})
    await b.pede(4, 16, {"SCNA:msv": attr(NETWORK_TOPOLOGY=130), "SCNM:s": "simpleQuickMatchNoFilters"})
    s = await b.espera(4, 20); ok("quem procura entra na sala", s["GAME"]["GID"] == G and len(s["PROS"]) == 2 and s["REAS"][0] == 3 and s["PROS"][0]["PATT"]["ready"] == "1")
    n = await a.espera(4, 21); ok("dono ve quem entrou, com endereco", n["PDAT"]["PID"] == b.pid and n["PDAT"]["AIDS"]["PLAT"] == 20 and n["PDAT"]["PNET"][1]["VALU"]["EXIP"]["PORT"] == 3659)
    ga, gb = s["PROS"][0]["CONG"], s["PROS"][1]["CONG"]
    x, y = await a.espera(4, 135), await b.espera(4, 135); X, Y = x["CCSI"], y["CCSI"]
    ok("PC x PS4: cada um recebe o endereco do outro", x["PID"] == b.pid and y["PID"] == a.pid and X["HNAD"][1]["VALU"]["PORT"] == 3659 and X["LCID"] == Y["RCID"] == Y["HSID"] and Y["LCID"] == X["RCID"] == X["HSID"] and X["LCID"] != Y["LCID"])
    u = [p["UUID"] for p in s["PROS"]]; k = [tunel.chave(s["GAME"]["UUID"], z) for z in (u[0], n["PDAT"]["UUID"])]
    ok("PC x PS4: os dois montam a mesma chave", u[0] == u[1] == n["PDAT"]["UUID"] != s["GAME"]["UUID"] and k[0] == k[1])
    await a.pede(4, 67, {"FLGS:i": 0, "GID:i": G, "TCG:d": [30722, 2, gb]}); x, y = await a.espera(4, 135), await b.espera(4, 135); P = x["CCSI"]["HNAD"][1]["VALU"]["PORT"]
    U = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in "ab"]; [(u.bind(("127.0.0.1", 0)), u.setblocking(False)) for u in U]; L = asyncio.get_running_loop()
    for _ in range(3):
        for i, u in enumerate(U): u.sendto(b"de%d" % i, (IP, P)); await asyncio.sleep(.1)
    ok("sem ligacao direta: o repasse entrega nos dois sentidos", P >= 21002 and P == y["CCSI"]["HNAD"][1]["VALU"]["PORT"] and (await asyncio.wait_for(L.sock_recv(U[0], 99), 3)) == b"de1" and (await asyncio.wait_for(L.sock_recv(U[1], 99), 3)) == b"de0")
    await a.pede(4, 65, {"GID:i": G, "TCG:d": [30722, 2, gb]}); await b.pede(4, 65, {"GID:i": G, "TCG:d": [30722, 2, ga]})
    ok("ligacao completa", (await a.espera(4, 116))["PID"] == b.pid and (await b.espera(4, 30))["PID"] == b.pid)
    await a.pede(4, 3, {"GID:i": G, "GSTA:i": 131}); await b.espera(4, 100, f=lambda d: d["GSTA"] == 131); await a.pede(28, 1, {"GTYP:s": "teste", "GRID:i": s["GAME"]["GSID"]}); ok("resultado aceito", (await a.espera(28, 114))["EROR"] == 0)
    await a.pede(4, 19, {"GID:i": G}); ok("recomeco", (await b.espera(4, 113))["GID"] == G)
    c = await J().liga("Caio"); await c.pede(4, 16, {"SCNA:msv": attr(playlist="529909", cartier="3"), "SCNM:s": "simpleQuickMatch"}); await c.espera(4, 20)
    for z in (b, c): z.av = [x for x in z.av if x[:2] not in ((4, 60), (4, 70), (4, 202))]
    a.w.close(); m = await b.espera(4, 70); ok("dono caiu: outro assume", m["HOST"] == b.pid and (await b.espera(4, 40))["PID"] == a.pid)
    x, y = await b.espera(4, 202), await c.espera(4, 202); ok("o novo dono vira administrador para todos", x == y and x["ALST"] == b.pid and x["UID"] == a.pid and x["OPER"] == 2)
    await b.pede(4, 24, {"GID:i": G, "MTYP:i": 0}); await asyncio.sleep(.3); cedo = any(x[:2] == (4, 60) for x in b.av)
    await b.pede(4, 24, {"GID:i": G, "MTYP:i": 1}); await b.espera(4, 60, 2); await c.espera(4, 60, 2); ok("a troca so termina depois da confirmacao", not cedo)
    await b.pede(4, 3, {"GID:i": G, "GSTA:i": 131}); await c.espera(4, 100, f=lambda d: d["GSTA"] == 131); ok("o novo dono consegue comecar a corrida", True)
    await b.pede(4, 22, {"GID:i": G, "PID:i": b.pid, "REAS:i": 8}); ok("sair", (await b.espera(4, 40, f=lambda d: d["PID"] == b.pid))["REAS"] == 7)
    await c.pede(4, 22, {"GID:i": G, "PID:i": c.pid, "REAS:i": 8}); await c.espera(4, 202)
    await b.pede(4, 16, {"SCNA:msv": attr(playlist="529914", cartier="1"), "SCNM:s": "simpleQuickMatch"}); await b.espera(4, 12); await c.pede(4, 16, {"SCNA:msv": attr(playlist="529914", cartier="1"), "SCNM:s": "simpleQuickMatch"})
    x, y = await b.espera(4, 20), await c.espera(4, 20); ok("dois procurando formam sala nova", x["GAME"]["GID"] == y["GAME"]["GID"] and x["REAS"][1]["MMSC"]["RSLT"] == 0 and y["REAS"][1]["MMSC"]["RSLT"] == 1)
    d = await J().liga("Duda"); await d.pede(4, 16, {"SCNA:msv": attr(playlist="1"), "SCNM:s": "simpleQuickMatch"}); i = await d.pede(4, 17, {}); ok("cancelar a procura", (await d.espera(4, 10))["RSLT"] == 4)
    c1, i = await login_switch("aaaa1111", "Toto Switch"); c2, _ = await login_switch("bbbb2222", "Toto Switch"); c3, _ = await login_switch("aaaa1111", "Toto Switch")
    ok("Switch: login pelo token da conta", c1.endswith("TotoSwitch") and c1 == c3 != c2 and i["pid_type"] == "NX" and i["nxOnlineMember"] is True)
    for k in "sml":
        r, w = await asyncio.open_connection(IP, PR + 1); w.write(b"GET /foto/%s/1000001 HTTP/1.1\r\nHost: x\r\n\r\n" % k.encode()); h = await r.readuntil(b"\r\n\r\n"); b = await r.readexactly(int(re.search(rb"Content-Length: (\d+)", h)[1])); w.close()
        ok("foto de perfil tamanho " + k, b[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", b[16:24])[0] == {"s": 64, "m": 128, "l": 256}[k])
    x = await J().liga("N1", 21, c1); y = await J().liga("N2", 21, c2); ok("dois Switch com contas separadas", x.pid != y.pid and x.pre["PLAT"] == "nx")
    g = await x.pede(4, 10, {"TMPA:msv": attr(PLAYER_CAPACITY=8, OPEN_TO_MATCHMAKE=1, cartier="7", playlist="777", visibility=4), "TMPN:s": "crossplay"}); z = await J().liga("Peu", 20)
    for k in (y, z): await k.pede(4, 16, {"SCNA:msv": attr(playlist="777", cartier="7"), "SCNM:s": "simpleQuickMatch"}); s = await k.espera(4, 20)
    ok("dois Switch e um PS4 na mesma sala", s["GAME"]["GID"] == g["GID"] and sorted(q["AIDS"]["PLAT"] for q in s["PROS"]) == [20, 21, 21])
    print("TUDO OK")
asyncio.run(main())
