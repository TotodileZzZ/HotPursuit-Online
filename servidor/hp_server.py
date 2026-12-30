#!/usr/bin/env python3
"""
hp_server.py - servidor proprio do Need for Speed Hot Pursuit Remastered (Blaze 15)
  42230 redirecionador (HTTPS)   10142 Blaze (login, menus, salas, procura)
Uso: python hp_server.py --ip <IP que os jogos alcancam>
"""
import argparse, asyncio, base64, copy, hashlib, ipaddress, json, logging, os, re, shutil, sqlite3, ssl, struct, subprocess, time, uuid
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import fotos, tdf
AQUI = Path(__file__).resolve().parent
MOD = json.loads((AQUI / "modelos.json").read_text("utf8"))
log = logging.getLogger("hp")
PC, PS4, NX = 4, 20, 21
PLAT = {PC: ("pc", "cem_ea_id"), PS4: ("ps4", "ps3"), NX: ("nx", "cem_ea_id")}
REDE = 30722                                            # componente das sessoes de usuario
# estados da sala
INICIANDO, ESPERA, CORRENDO, FIM = 1, 130, 131, 4
CONECTANDO, DENTRO = 2, 4
ABERTA = 0xF                                            # aparecer na busca, procura, convite, entrar pelo jogador
CRIOU, NOVA, EXISTENTE, TEMPO, CANCELOU = 0, 1, 2, 3, 4 # resultado da procura
SAIU, QUEDA = 7, 1

def modelo(n): return copy.deepcopy(MOD[n])
def agora(): return int(time.time() * 1e6)
def ip_num(t): return int(ipaddress.IPv4Address(t))
def do_switch(p):
    """o Switch manda nsatoken (JWT da conta) e nsa_nickname. Vira HP1 + chave + nome, como nos outros; o token nao e guardado"""
    for v in p.values():
        v = v[7:] if v.startswith("Bearer ") else v
        if v.startswith("eyJ") and v.count(".") == 2:
            try: sub = json.loads(base64.urlsafe_b64decode(v.split(".")[1] + "==")).get("sub")
            except ValueError: continue
            if sub: return "HP1" + hashlib.sha256(("hp" + str(sub)).encode()).hexdigest()[:8] + (re.sub(r"[^\w.\-]", "", p.get("nsa_nickname", ""), flags=re.A)[:20] or "Switch")
    return ""

class Banco:
    def __init__(s, arq):
        s.c = sqlite3.connect(arq); s.c.execute("create table if not exists contas(id integer primary key autoincrement, plat integer, nome text, chave text, criada integer, vista integer, unique(plat,nome,chave))")
        s.c.execute("create table if not exists relatorios(id integer primary key autoincrement, conta integer, quando integer, tipo text, dados text)"); s.c.commit()
    def conta(s, plat, nome, chave):
        t = int(time.time()); s.c.execute("insert or ignore into contas(plat,nome,chave,criada,vista) values(?,?,?,?,0)", (plat, nome, chave, t))
        i, v = s.c.execute("select id,vista from contas where plat=? and nome=? and chave=?", (plat, nome, chave)).fetchone()
        s.c.execute("update contas set vista=? where id=?", (t, i)); s.c.commit(); return 1000000 + i, v
    def relatorio(s, pid, tipo, d):
        r = s.c.execute("insert into relatorios(conta,quando,tipo,dados) values(?,?,?,?)", (pid, int(time.time()), tipo, json.dumps(d))); s.c.commit(); return r.lastrowid

class Sala:
    def __init__(s, srv, dono, attr, cap, nome, ajustes):
        s.id = srv.novo("sala"); s.rel = srv.novo("rel"); s.srv = srv; s.dono = dono; s.attr = attr; s.cap = cap; s.nome = nome; s.ajustes = ajustes
        s.estado = INICIANDO; s.gente = []; s.criada = agora(); s.uuid = str(uuid.uuid4()); s.ligados = {}; s.troca = None
        s.uuid_dupla = str(uuid.uuid4())  # o jogo cifra com sala + UUID do proprio jogador; igual para todos, os dois lados chegam na mesma chave
    def aberta(s): return s.ajustes & 2 and len(s.gente) < s.cap[0] and s.estado != CORRENDO
    def vaga(s):
        u = {j.vaga for j in s.gente}; return next(i for i in range(64) if i not in u)
    def todos(s, cm, d, fora=None):
        for j in list(s.gente):
            if j is not fora: j.avisa(4, cm, d)

class Repasse(asyncio.DatagramProtocol):
    """repassa os pacotes entre dois jogadores que nao se alcancam direto; uma porta por dupla"""
    def __init__(s, a, b): s.ip = (a.ip, b.ip); s.fim = [None, None]; s.n = [0, 0]; s.t = None
    def connection_made(s, t): s.t = t
    def datagram_received(s, d, de):
        i = s.fim.index(de) if de in s.fim else (s.ip.index(de[0]) if s.ip[0] != s.ip[1] and de[0] in s.ip else (s.fim.index(None) if None in s.fim and de[0] in s.ip else -1))
        if i < 0: return
        s.fim[i] = de; s.n[i] += 1
        if s.fim[1 - i]: s.t.sendto(d, s.fim[1 - i])
    def error_received(s, e): pass

class Cliente:
    def __init__(s, srv, r, w):
        s.srv, s.r, s.w = srv, r, w; s.ip = w.get_extra_info("peername")[0]; s.pid = 0; s.nome = "?"; s.plat = PC; s.sessao = srv.novo("sessao"); s.grupo = srv.novo("grupo"); s.lig = 0x40000000 | s.grupo & 0x0FFFFFFF
        s.sala = None; s.vaga = 0; s.estado = 0; s.entrou = 0; s.jattr = {}; s.net = None; s.dados = modelo("n_dados")["DATA:t"]; s.dados["ADDR:u"] = None; s.dados["ULST:ld"] = []; s.procura = None; s.modo = ""; s.servico = ""; s.fone = 0
    # ---- fio ----
    def manda(s, co, cm, num, op, d=None, meta=b"", b14=0):
        if s.w.is_closing(): return
        p = tdf.es(d) if d else b""
        s.w.write(struct.pack(">IHHH", len(p), len(meta), co, cm) + num.to_bytes(3, "big") + bytes([op, b14, 0]) + meta + p)
    def responde(s, q, d=None, meta=b""): s.manda(q[0], q[1], q[2], 0x20, d, meta)
    def erro(s, q, cod):
        if s.srv.detalhe: log.info("  %s recebeu erro %d em %d/%d", s.nome, cod, q[0], q[1])
        s.manda(q[0], q[1], q[2], 0x60, None, tdf.es({"CNTX:i": 0, "ERRC:i": cod}))
    def avisa(s, co, cm, d, b14=0): s.manda(co, cm, 0, 0x40, d, tdf.es({"CNTX:i": s.sessao, "ERRC:i": 0}), b14)
    # PSID e SWID de todos: e por eles que o PS4 e o Switch pedem a foto (fotos.py)
    def ids(s): return {"EAID:t": {"NAME:s": s.nome, "NID:i": s.pid, "PCID:i": s.pid}, "EXID:t": {"PSID:i": s.pid, "SAID:i": 0, "STID:i": 0, "SWID:s": "lp1:%016x" % s.pid, "XBID:i": 0}, "PLAT:i": s.plat}
    def rede(s): return copy.deepcopy(s.net)
    def usuario(s):
        d = modelo("n_usuario"); d["DATA:t"] = s.dados_de(s); u = d["USER:t"]
        u.update({"AID:i": s.pid, "AIDS:t": s.ids(), "EXID:i": s.pid if s.plat == PS4 else 0, "ID:i": s.pid, "NAME:s": s.nome, "NASP:s": PLAT[s.plat][1], "ORIG:i": s.pid, "PIDI:i": s.pid}); return d
    def dados_de(s, quem):
        d = copy.deepcopy(quem.dados); d["ULST:ld"] = [[REDE, 2, quem.grupo]] + ([[4, 1, quem.sala.id]] if quem.sala else []); d["HWFG:i"] = quem.fone; return d
    def avisa_dados(s, quem): s.avisa(REDE, 1, {"DATA:t": s.dados_de(quem), "SUBS:i": 1, "USID:i": quem.pid})
    def ficha(s):
        return {"AIDS:t": s.ids(), "BLOB:b": "", "CNTY:i": 16978, "CONG:i": s.grupo, "CSID:i": s.vaga, "DSUI:i": 0, "ENCR:s": "", "EXID:i": s.pid, "GID:i": s.sala.id, "JFPS:i": 1, "JVMM:i": int(bool(s.modo)), "LOC:i": 1886670932, "NAME:s": s.nome,
                "NASP:s": PLAT[s.plat][1], "PATT:mss": dict(s.jattr), "PID:i": s.pid, "PNET:u": s.rede(), "PSET:i": 1, "RCRE:i": 0, "ROLE:s": "", "SCEN:s": s.modo, "SID:i": s.vaga, "SLOT:i": 0, "STAT:i": s.estado, "TIDX:i": 0, "TIME:i": s.entrou,
                "UGID:d": [REDE, 2, s.grupo], "UID:i": s.sessao, "UUID:s": s.sala.uuid_dupla}
    # ---- vida ----
    async def vive(s):
        try:
            while True:
                c = await asyncio.wait_for(s.r.readexactly(16), 90); n, m, co, cm = struct.unpack_from(">IHHH", c); num = int.from_bytes(c[10:13], "big"); op = c[13]
                if n > 1 << 20: raise ConnectionError("mensagem grande demais")
                b = await s.r.readexactly(m + n)
                if op == 0x80: s.manda(co, cm, num, 0xA0); continue
                if op: continue
                if s.srv.detalhe: log.info("  %s pediu %d/%d", s.nome, co, cm)
                q = (co, cm, num); d = tdf.le(b[m:], topo=True)[0]
                if s.srv.detalhe and s.plat == NX and (co, cm) != (1, 10): log.info("    %s", json.dumps(tdf.simples(d), default=str)[:900])
                f = getattr(s, "c%d_%d" % (co, cm), None)
                try:
                    if f: f(q, d)
                    else: log.warning("%s DESCONHECIDO %d/%d %s", s.nome, co, cm, json.dumps(tdf.simples(d))[:600]); s.responde(q)
                except Exception: log.exception("%s falhou em %d/%d", s.nome, co, cm); s.responde(q)
                await s.w.drain()
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.TimeoutError, ssl.SSLError, OSError) as e: log.info("%s saiu (%s)", s.nome, type(e).__name__)
        finally:
            s.srv.fim_procura(s); s.srv.sai(s, QUEDA if s.sala and s.sala.estado == CORRENDO else SAIU); s.srv.gente.discard(s); s.w.close()
    # ---- 9: utilidades ----
    def c9_2(s, q, d): s.responde(q, {"STIM:i": int(time.time())})
    def c9_7(s, q, d):
        i = d.get("CINF:t", {}); s.plat = i.get("CPFT:i", PC); s.servico = d.get("CDAT:t", {}).get("SVCN:s", "nfs-hp_remaster-pc")
        if s.plat not in PLAT: PLAT[s.plat] = ("pc", "cem_ea_id")
        r = modelo("preauth"); ip = s.srv.ip; c = r["CONF:t"]["CONF:mss"]
        for k in ("nucleusConnect", "nucleusConnectTrusted", "nucleusPortal", "nucleusProxy"): c[k] = "https://" + ip
        c["bytevaultHostname"] = ip
        r["QOSS:t"]["LTPS:mst"] = {"casa": {"PSA:s": ip, "PSP:i": 4001}}; r["QOSS:t"]["QCNF:t"].update({"QCA:s": ip})
        r.update({"INST:s": s.servico, "NASP:s": PLAT[s.plat][1], "PLAT:s": PLAT[s.plat][0], "MAID:i": 100000 + s.sessao % 1000000}); s.responde(q, r)
    def c9_1(s, q, d):
        n = d.get("CFID:s"); s.responde(q, modelo({"Url": "url", "Game": "game"}[n]) if n in ("Url", "Game") else {"CONF:mss": {}})
    def c9_8(s, q, d):
        r = modelo("postauth"); t = r["TELE:t"]; ip = s.srv.ip
        for k in t:
            if k in ("ADRS:s", "PURL:s"): t[k] = "https://" + ip
        r["TICK:t"]["ADRS:s"] = ip; r["UROP:t"]["UID:i"] = s.pid; s.responde(q, r)
    def c9_10(s, q, d): s.erro(q, MOD["erro_10"])
    # ---- 1: conta ----
    def c1_10(s, q, d):
        a = d.get("AUTH:s", ""); s.plat = d.get("AIDS:t", {}).get("PLAT:i", s.plat); nome, chave = s.srv.quem(a, s)
        for o in list(s.srv.gente):
            if o is not s and o.pid and (o.plat, o.nome, o.chave) == (s.plat, nome, chave): log.info("%s entrou de novo", nome); o.w.close(); s.srv.sai(o, SAIU); s.srv.fim_procura(o); s.srv.gente.discard(o)
        s.nome, s.chave = nome, chave; s.pid, antes = s.srv.banco.conta(s.plat, nome, chave); s.srv.gente.add(s); log.info("LOGIN %s (%s) id %d de %s", nome, PLAT[s.plat][0], s.pid, s.ip)
        k = "%016x_%s" % (s.sessao, uuid.uuid4().hex); ag = int(time.time())
        n = modelo("n_login"); n.update({"AIDS:t": s.ids(), "BUID:i": s.pid, "CGID:d": [REDE, 2, s.grupo], "DSNM:s": nome, "KEY:s": k, "LAST:i": antes, "LLOG:i": ag, "NASP:s": PLAT[s.plat][1], "PID:i": s.pid, "PLAT:i": s.plat, "UID:i": s.pid, "XREF:i": s.pid if s.plat == PS4 else 0}); s.avisa(REDE, 8, n, 1)
        r = modelo("login"); e = r["SESS:t"]; e.update({"AIDS:t": s.ids(), "BUID:i": s.pid, "KEY:s": k, "LLOG:i": antes, "UID:i": s.pid}); e["PDTL:t"].update({"DSNM:s": nome, "PID:i": s.pid, "XREF:i": s.pid})
        s.responde(q, r, tdf.es({"CNTX:i": 0, "ERRC:i": 0, "SKEY:s": k})); s.avisa(REDE, 2, s.usuario())
    def c1_30(s, q, d): r = modelo("conta"); r["UID:i"] = s.pid; s.responde(q, r)
    def c1_32(s, q, d): s.erro(q, MOD["erro_1_32"])
    # ---- 25 amigos, 15 mensagens ----
    def c25_6(s, q, d): r = modelo("listas"); r["LMAP:lt"][0]["INFO:t"]["BOID:d"] = [25, 1, s.pid]; s.responde(q, r)
    def c25_4(s, q, d): s.responde(q, {"BID:i": s.pid, "TYPE:i": 1})
    def c25_10(s, q, d): s.responde(q, {"BID:i": 0, "HASH:i": 0, "TYPE:i": 0})
    def c15_2(s, q, d): s.responde(q, {"MCNT:i": 0})
    # ---- 28: resultados ----
    def c28_1(s, q, d):
        i = s.srv.banco.relatorio(s.pid, d.get("GTYP:s", ""), d); s.responde(q); r = modelo("n_resultado"); r.update({"EROR:i": 0, "GHID:i": i, "GRID:i": (d.get("GRID:i") or i)}); s.avisa(28, 114, r)
    c28_2 = c28_1
    # ---- 30722 ----
    def c30722_20(s, q, d):
        i = d.get("INFO:t", {}); s.net = s.srv.endereco(s, i.get("ADDR:u")); s.dados["ADDR:u"] = s.rede(); s.dados["BPS:s"] = "casa"; s.dados["PSM:msi"] = {"casa": 10}
        if "NQOS:t" in i: s.dados["QDAT:t"] = i["NQOS:t"]
        s.dados["QDAT:t"]["NATT:i"] = 1; s.responde(q); s.avisa_dados(s)
    def c30722_8(s, q, d): s.fone = d.get("HWFG:i", 0); s.responde(q); s.avisa_dados(s)
    def c30722_60(s, q, d): s.responde(q)
    # ---- 2049: Autolog ----
    def c2049_18(s, q, d): s.responde(q, modelo("autolog_conf"))
    def c2049_17(s, q, d): s.responde(q)
    c2049_24 = c2049_28 = c2049_31 = c2049_17
    c2049_33 = c2049_34 = c2049_17                      # quem estava na corrida (inicio e fim)
    def c2049_37(s, q, d): s.responde(q, {"SHOW:i": 1})
    def c2049_25(s, q, d): s.responde(q, {"ONLN:i": 0})
    def c2049_19(s, q, d):
        p = d.get("PARM:mss", {}); a = "%s/%s" % (p.get("getComponent"), p.get("action") or ""); J = MOD["autolog"]
        t = J.get(a) or J.get(a + "/" + p.get("Offset", "0"))
        if not t and a == "live_data/Index": t = {"pc": '{"RequestId":%s,"LiveData":[]}' % p.get("requestId", "1")}
        if not t: log.warning("%s Autolog sem resposta: %s %s", s.nome, a, p); s.responde(q, {"JSON:s": "{}"}); return
        x = t.get(PLAT[s.plat][0]) or next(iter(t.values())); v = p.get("gcBlazeId", ""); x = x.replace("@ALVO@", re.sub(r"\D", "", v) or "0").replace("@ALVONOME@", re.sub(r'["\\]', "", p.get("gcGamertag", ""))).replace("@EU@", "true" if v == str(s.pid) else "false")
        s.responde(q, {"JSON:s": x.replace("@PID@", str(s.pid)).replace("@NOME@", s.nome)})
    # ---- 4: salas ----
    def minha(s, d): return s.sala if s.sala and d.get("GID:i") == s.sala.id else None
    def c4_10(s, q, d):
        t = {k: v[1] if v else 0 for k, v in d.get("TMPA:msv", {}).items()}; s.srv.fim_procura(s); s.srv.sai(s, SAIU); s.net = s.net or s.srv.endereco(s, d.get("CGD:t", {}).get("PNET:u")); s.modo = ""
        g = s.srv.cria(s, {k: str(v) for k, v in t.items() if k.islower()}, int(t.get("PLAYER_CAPACITY", 8)), t)
        r = modelo("criar"); r.update({"GID:i": g.id, "JGS:i": 0}); s.responde(q, r); s.srv.entrega(g, s, [0, {"DLSC:t": {"DCTX:i": 0}}])
    def c4_9(s, q, d):                                   # entrar numa sala conhecida (convite); nao gravado do oficial
        g = s.srv.salas.get(d.get("GID:i"))
        if not g or len(g.gente) >= g.cap[0] or not g.ajustes & 0xC: log.info("%s nao pode entrar na sala %s", s.nome, d.get("GID:i")); s.erro(q, 0x20004); return
        s.srv.fim_procura(s); s.modo = ""; r = modelo("criar"); r.update({"GID:i": g.id, "JGS:i": 0}); s.responde(q, r); s.srv.entra(g, s, [0, {"DLSC:t": {"DCTX:i": 1}}])
    def c4_3(s, q, d):
        g = s.minha(d); s.responde(q)
        if g and g.dono is s: g.estado = d["GSTA:i"]; log.info("sala %d estado %d", g.id, g.estado); g.todos(100, {"GID:i": g.id, "GSTA:i": g.estado})
    def c4_4(s, q, d):
        g = s.minha(d); s.responde(q)
        if g: m = d.get("GSTM:i", 0); g.ajustes = (g.ajustes & ~m | d["GSET:i"] & m) if m else d["GSET:i"]; g.todos(110, {"ATTR:i": g.ajustes, "GID:i": g.id})
    def c4_5(s, q, d):
        g = s.minha(d); s.responde(q)
        if g and g.cap != d["PCAP:li"]: g.cap = d["PCAP:li"]; g.todos(111, {"CAP:li": g.cap, "GID:i": g.id, "LFPJ:i": 0, "RNFO:t": d["RNFO:t"]})
    def c4_7(s, q, d):
        g = s.minha(d); a = d.get("ATTR:mss", {}); s.responde(q)
        if g and any(g.attr.get(k) != v for k, v in a.items()): g.attr.update(a); g.todos(80, {"ATTR:mss": a, "GID:i": g.id})
    def c4_8(s, q, d):
        g = s.minha(d); s.responde(q); j = g and next((x for x in g.gente if x.pid == d.get("PID:i")), None)
        if j and (j is s or g.dono is s):
            a = {k: v for k, v in d.get("ATTR:mss", {}).items() if j.jattr.get(k) != v}
            if a: j.jattr.update(a); g.todos(90, {"ATTR:mss": a, "GID:i": g.id, "PID:i": j.pid})
    def c4_15(s, q, d): s.responde(q)
    c4_171 = c4_15
    def c4_24(s, q, d):                                  # o novo dono avisa que assumiu: uma vez a rede (0), outra a sala (1)
        s.responde(q); g = s.sala
        if g and g.troca and s is g.dono:
            g.troca.discard(d.get("MTYP:i", 0))
            if not g.troca: s.srv.fim_troca(g)
    def c4_19(s, q, d):
        g = s.minha(d); s.responde(q)
        if g and g.dono is s: g.estado = ESPERA; g.rel = s.srv.novo("rel"); g.todos(100, {"GID:i": g.id, "GSTA:i": ESPERA}); g.todos(113, {"GID:i": g.id, "GRID:i": g.rel})
    def c4_22(s, q, d):
        g = s.minha(d); s.responde(q); a = g and next((x for x in g.gente if x.pid == d.get("PID:i")), None)
        if a and (a is s or g.dono is s): s.srv.sai(a, SAIU)
    c4_11 = c4_22
    def c4_65(s, q, d): s.responde(q); g = s.minha(d); g and s.srv.ligou(g, s, d["TCG:d"][2])
    def c4_66(s, q, d): s.responde(q); g = s.minha(d); g and g.ligados.pop((s.grupo, d["TCG:d"][2]), None)
    def c4_67(s, q, d):
        s.responde(q); g = s.minha(d); a = g and next((x for x in g.gente if x.grupo == d["TCG:d"][2]), None)
        if a: log.info("%s nao conseguiu ligacao direta com %s: usando o repasse", s.nome, a.nome); asyncio.ensure_future(s.srv.apresenta(g, s, a, True))
    def c4_177(s, q, d): s.responde(q, modelo("presenca"))
    def c4_16(s, q, d):
        s.srv.fim_procura(s); s.net = s.net or s.srv.endereco(s, d.get("CMGD:t", {}).get("PNET:u"))
        t = {k: v[1] if v else 0 for k, v in d.get("SCNA:msv", {}).items()}; i = s.srv.novo("procura"); r = modelo("procura"); r["MSID:i"] = i; s.responde(q, r)
        s.procura = {"id": i, "sub": s.srv.novo("procura"), "attr": {k: str(v) for k, v in t.items() if k.islower()}, "cap": int(t.get("PLAYER_CAPACITY", 8)), "modo": d.get("SCNM:s", ""), "ini": time.time(), "tarefa": None}
        log.info("%s procura %s %s", s.nome, s.procura["modo"], s.procura["attr"]); s.procura["tarefa"] = asyncio.ensure_future(s.srv.procurando(s, s.procura))
    def c4_17(s, q, d): s.responde(q); s.srv.fim_procura(s, CANCELOU)

async def sem_qos(r, w):
    """teste de conexao da EA (gRPC, porta 10010): recusado na hora. Sem ninguem na porta, o PS4 espera 30 s e ate la nao cria sala"""
    log.info("teste de conexao de %s: recusado na hora", (w.get_extra_info("peername") or "?")[0]); w.transport.abort()

class Servidor:
    def __init__(s, ip, dados, espera=50):
        s.ip = ip; s.espera = espera; dados = Path(dados); dados.mkdir(parents=True, exist_ok=True); s.fotos = dados / "fotos"; s.banco = Banco(dados / "hp.db"); b = int(time.time()) * 1000; s.cont = {k: b for k in ("sala", "rel", "sessao", "grupo", "procura")}; s.gente = set(); s.salas = {}; s.repasses = {}; s.so_repasse = False; s.detalhe = False
    def novo(s, k): s.cont[k] += 1; return s.cont[k]
    def quem(s, a, c):
        """o nosso plugin troca o codigo de login por HP1 + chave (8) + nome; nunca guardamos o codigo da EA"""
        m = re.match(r"HP1([0-9a-f]{8})(.{1,29}?)\s*$", a)
        if m: return re.sub(r"[^\w .\-]", "", m[2])[:20] or "Jogador", m[1]
        return "Jogador" + c.ip.split(".")[-1].split(":")[-1], c.ip
    def endereco(s, c, u):
        """[2,{VALU}] com IP de fora e de dentro; na rede de casa os dois sao o endereco por onde o jogo chega aqui"""
        v = (u[1].get("VALU:t") if u and u[0] == 2 else None) or {}; ip = ip_num(c.ip) if ":" not in c.ip else 0; d = dict(v.get("INIP:t") or {}); f = dict(v.get("EXIP:t") or {}); p = d.get("PORT:i") or 3659
        if ipaddress.IPv4Address(ip).is_private or not f.get("IP:i"): f = {"IP:i": ip, "MACI:i": 0, "PORT:i": p}
        d = {"IP:i": d.get("IP:i") or ip, "MACI:i": 0, "PORT:i": p}
        if ipaddress.IPv4Address(ip).is_private: d["IP:i"] = ip
        return [2, {"VALU:t": {"EXIP:t": f, "INIP:t": d, "MACI:i": v.get("MACI:i") or c.pid}}]
    # ---- salas ----
    def cria(s, dono, attr, cap, t={}):
        a = {"cartier": "", "event": "", "incarselect": "", "mode": "0", "playlist": "", "round": "", "visibility": ""}; a.update(attr); aj = 0x88110
        for bit, k in ((1, "OPEN_TO_BROWSE"), (2, "OPEN_TO_MATCHMAKE"), (4, "OPEN_TO_INVITE"), (8, "OPEN_TO_JOIN_BY_PLAYER")): aj |= bit if t.get(k, 1) else 0
        g = Sala(s, dono, a, [cap, 0, 0, 0], dono.nome, aj); s.salas[g.id] = g; g.gente.append(dono); dono.sala = g; dono.vaga = 0; dono.estado = DENTRO; dono.entrou = agora(); dono.jattr = {}
        log.info("%s criou a sala %d %s", dono.nome, g.id, {k: v for k, v in a.items() if v}); return g
    def entrega(s, g, c, motivo):
        """manda a sala inteira para quem acabou de chegar"""
        d = modelo("n_sala"); h = {"CONG:i": g.dono.grupo, "CSID:i": g.dono.vaga, "HPID:i": g.dono.pid, "HSES:i": g.dono.sessao, "HSLT:i": g.dono.vaga}
        d["GAME:t"].update({"ADMN:li": [g.dono.pid], "ATTR:mss": g.attr, "CAP:li": g.cap, "CTIM:i": g.criada, "GID:i": g.id, "GNAM:s": g.nome, "GSET:i": g.ajustes, "GSID:i": g.rel, "GSTA:i": g.estado, "MCAP:i": max(8, g.cap[0]), "PHST:t": h, "THST:t": h, "PSAS:s": "casa",
                            "RNFO:t": {"CRIT:mst": {"": {"RCAP:i": g.cap[0]}}}, "SEED:i": g.id & 0x3fffffff, "UUID:s": g.uuid})
        if c is not g.dono and g.dono.net: d["GAME:t"]["HNET:lu"] = [g.dono.rede()]
        d["PROS:lt"] = [j.ficha() for j in g.gente]; d["REAS:u"] = motivo; c.avisa(4, 20, d); c.avisa_dados(c)
        if c is g.dono: c.avisa(4, 30, {"GID:i": g.id, "PID:i": c.pid, "TIME:i": c.entrou})
    def entra(s, g, c, motivo):
        s.sai(c, SAIU); c.vaga = g.vaga(); c.estado = CONECTANDO; c.entrou = 0; c.jattr = {}; antes = list(g.gente); g.gente.append(c); c.sala = g; log.info("%s entrou na sala %d (%d/%d)", c.nome, g.id, len(g.gente), g.cap[0])
        for j in antes: c.avisa(REDE, 2, j.usuario(), 1); j.avisa(REDE, 2, c.usuario(), 1)
        s.entrega(g, c, motivo)
        for j in antes: j.avisa(4, 21, {"GID:i": g.id, "PDAT:t": c.ficha(), "QOST:i": 0}); j.avisa_dados(c)
        for j in antes:                                  # plataformas diferentes: o jogo so liga depois desta mensagem
            if j.plat != c.plat: asyncio.get_running_loop().call_later(1, lambda j=j: asyncio.ensure_future(s.apresenta(g, c, j)))
    async def apresenta(s, g, a, b, repasse=False):
        """4/135: endereco e identidades para ligar a e b. O jogo trata como um intermediario, que pode ser o proprio outro jogador:
           para cada um, o 'servidor' (HSID) e o numero do outro. Sem alcance direto, o endereco e o de uma porta nossa de repasse."""
        try:
            k = frozenset((a.grupo, b.grupo))
            if a.sala is not g or b.sala is not g or (repasse and k in s.repasses): return
            perto = all(ipaddress.ip_address(x.ip).is_private for x in (a, b)) and a.ip.rsplit(".", 1)[0] == b.ip.rsplit(".", 1)[0] and not s.so_repasse
            r = None
            if repasse or not perto:
                for p in range(21002, 21102):
                    try: _, r = await asyncio.get_running_loop().create_datagram_endpoint(lambda: Repasse(a, b), local_addr=("0.0.0.0", p)); break
                    except OSError: continue
                if not r: log.warning("sem porta livre para o repasse"); return
                s.repasses[k] = r
            for x, y in ((a, b), (b, a)):
                v = y.net[1]["VALU:t"]["INIP:t"]; e = {"IP:i": ip_num(x.w.get_extra_info("sockname")[0]), "MACI:i": 0, "PORT:i": p} if r else {"IP:i": v["IP:i"], "MACI:i": 0, "PORT:i": v["PORT:i"]}
                x.avisa(4, 135, {"CCSI:t": {"HNAD:u": [3, {"VALU:t": e}], "HSID:i": y.lig, "LCID:i": x.lig, "RCID:i": y.lig}, "GID:i": g.id, "PID:i": y.pid})
            log.info("%s x %s: %s", a.nome, b.nome, "repasse na porta %d" % p if r else "ligacao direta indicada aos dois")
        except Exception as e: log.exception("apresenta falhou: %s", e)
    def ligou(s, g, c, alvo):
        g.ligados[(c.grupo, alvo)] = time.time(); s.confere(g); asyncio.get_running_loop().call_later(4, s.confere, g)
    def confere(s, g):
        def par(a, b):
            x, y = g.ligados.get((a.grupo, b.grupo)), g.ligados.get((b.grupo, a.grupo)); return x and y or (x or y) and time.time() - (x or y) > 3.5
        for j in list(g.gente):
            if j.estado == CONECTANDO and all(par(j, o) for o in g.gente if o is not j and o.estado == DENTRO):
                j.estado = DENTRO; j.entrou = agora(); log.info("%s completou a ligacao na sala %d", j.nome, g.id); g.todos(116, {"GID:i": g.id, "PID:i": j.pid, "STAT:i": DENTRO}); g.todos(30, {"GID:i": g.id, "PID:i": j.pid, "TIME:i": j.entrou})
    def sai(s, c, motivo):
        g = c.sala
        if not g: return
        log.info("%s saiu da sala %d", c.nome, g.id)
        if len(g.gente) == 1: c.avisa(4, 202, {"ALST:i": c.pid, "GID:i": g.id, "OPER:i": 1, "UID:i": 0})
        n = min((j for j in g.gente if j is not c), key=lambda j: (j.estado != DENTRO, j.entrou), default=None) if g.dono is c else None
        if n: g.todos(202, {"ALST:i": n.pid, "GID:i": g.id, "OPER:i": 2, "UID:i": c.pid})    # 2 = o administrador antigo sai e o novo entra (eboot 6daa00)
        g.todos(40, {"CNTX:i": 0, "GID:i": g.id, "LFPJ:i": 0, "PID:i": c.pid, "REAS:i": motivo}); g.gente.remove(c); c.sala = None; g.ligados = {k: v for k, v in g.ligados.items() if c.grupo not in k}
        for k in [k for k in s.repasses if c.grupo in k]: r = s.repasses.pop(k); log.info("repasse encerrado: %d e %d pacotes", *r.n); r.t.close()
        for j in g.gente: j.avisa(REDE, 3, {"BUID:i": c.pid}, 1); c.avisa(REDE, 3, {"BUID:i": j.pid}, 1)
        c.avisa_dados(c)
        if not g.gente: del s.salas[g.id]; log.info("sala %d fechada", g.id); return
        if n:                                            # troca de dono: 70 comeca, o novo dono confirma com 4/24, 60 termina
            g.dono = n; g.troca = {0, 1}; log.info("novo dono da sala %d: %s", g.id, n.nome)
            g.todos(70, {"CSLT:i": n.vaga, "GID:i": g.id, "HOST:i": n.pid, "PMIG:i": 2, "SLOT:i": n.vaga}); asyncio.get_running_loop().call_later(4, s.fim_troca, g, n)
        s.confere(g)
    def fim_troca(s, g, so_se=None):
        if g.troca is None or not g.gente or (so_se and g.dono is not so_se): return
        log.info("troca de dono da sala %d terminada%s", g.id, " sem confirmacao" if g.troca else ""); g.troca = None; g.todos(60, {"GID:i": g.id})
    # ---- procura ----
    def serve(s, p, attr, largo):
        return largo or all(attr.get(k) == p["attr"][k] for k in ("playlist", "cartier") if k in p["attr"])
    def fim_procura(s, c, res=None):
        p = c.procura; c.procura = None
        if not p: return
        if p["tarefa"] and p["tarefa"] is not asyncio.current_task(): p["tarefa"].cancel()
        if res is not None: c.avisa(4, 10, {"DURA:i": int((time.time() - p["ini"]) * 1e6), "MAXF:i": 30000, "MSCD:i": p["id"], "MSID:i": p["sub"], "RSLT:i": res, "USID:i": c.sessao})
    def achou(s, g, c, res):
        p = c.procura; c.modo = p["modo"]; dt = int((time.time() - p["ini"]) * 1e6)
        m = [3, {"MMSC:t": {"ETTM:i": s.espera * 1000000, "FIT:i": 30000, "GENT:i": 0, "INIT:i": c.pid, "MAXF:i": 30000, "MSCD:i": p["id"], "MSID:i": p["sub"], "RSLT:i": res, "TOUT:i": s.espera * 1000000, "TTM:i": dt, "TUGM:i": sum(len(x.gente) for x in s.salas.values()), "TUMM:i": 1, "TUSR:i": len(s.gente), "USID:i": c.sessao}}]
        s.fim_procura(c); s.entrega(g, c, m) if res == CRIOU else s.entra(g, c, m)
    async def procurando(s, c, p):
        try: await s.procurar(c, p)
        except asyncio.CancelledError: raise
        except Exception: log.exception("procura de %s falhou", c.nome)
    async def procurar(s, c, p):
        while c.procura is p:
            dt = time.time() - p["ini"]; largo = dt > 12     # com pouca gente, depois de 12 s vale qualquer modo
            L = [g for g in s.salas.values() if g.aberta() and s.serve(p, g.attr, largo)]
            if L: s.achou(max(L, key=lambda g: len(g.gente)), c, EXISTENTE); return
            O = [o for o in s.gente if o is not c and o.procura and s.serve(p, o.procura["attr"], largo) and s.serve(o.procura, p["attr"], largo)]
            if O:
                o = min(O, key=lambda x: x.procura["ini"]); c.modo = o.modo = p["modo"]; s.sai(o, SAIU); s.sai(c, SAIU); g = s.cria(o, {**{"visibility": "4"}, **p["attr"], **o.procura["attr"]}, 8); s.achou(g, o, CRIOU); s.achou(g, c, NOVA); return
            if dt > s.espera: s.fim_procura(c, TEMPO); return
            a = modelo("andamento"); a.update({"MSCD:i": p["id"], "MSID:i": p["sub"], "SAGE:i": int(dt), "USID:i": c.sessao}); c.avisa(4, 12, a); await asyncio.sleep(2)
    # ---- portas ----
    async def blaze(s, r, w): await Cliente(s, r, w).vive()
    def instancia(s):
        c = '<?xml version="1.0" encoding="UTF-8"?>\n<serverinstanceinfo>\n    <address member="0">\n        <valu>\n            <hostname>%s</hostname>\n            <ip>%d</ip>\n            <port>%d</port>\n        </valu>\n    </address>\n    <secure>1</secure>\n    <trialservicename></trialservicename>\n    <defaultdnsaddress>0</defaultdnsaddress>\n</serverinstanceinfo>\n' % (s.ip, ip_num(s.ip), s.porta)
        return ("HTTP/1.1 200 OK\r\nContent-Type: application/xml\r\nX-BLAZE-COMPONENT: redirector\r\nX-BLAZE-COMMAND: getServerInstance\r\nContent-Length: %d\r\nX-BLAZE-SEQNO: 0\r\n\r\n%s" % (len(c), c)).encode()
    def conta_ea(s, caminho, cab=None, corpo=b""):
        """o que o console pergunta a accounts.ea.com. No PS4/PS5 o plugin ja tirou os codigos da PSN/EA e pos hp=HP1+chave+nome;
        o Switch vem sem plugin: cabecalhos e campos do proprio jogo"""
        u = urlsplit(caminho); q = dict(parse_qsl(u.query)); p = {**(cab or {}), **dict(parse_qsl(corpo.decode("latin1"))), **{k.lower(): v for k, v in q.items()}}; HP = r"HP1[0-9a-f]{8}[\w.\-]{1,29}"
        hp = next((v for v in (q.get("hp", ""), p.get("code", ""), p.get("access_token", ""), p.get("refresh_token", ""), p.get("authorization", "").replace("Bearer ", "")) if re.fullmatch(HP, v)), "") or do_switch(p); pid = 1000000000 + int(hp[3:11] or "0", 16) % 900000000
        nx = "hp" not in q
        if nx and u.path.startswith("/connect/"): log.info("web: login do Switch com %s -> %s", ",".join(sorted(p)), "conta " + hp[11:] if hp else "SEM CONTA")
        if u.path == "/connect/auth": return ("HTTP/1.1 302 Found\r\nLocation: %s?code=%s\r\nContent-Length: 0\r\n\r\n" % (re.sub(r"[\r\n]", "", q.get("redirect_uri", "http://127.0.0.1/login_successful.html")), hp or "HP0")).encode()
        if u.path == "/connect/token": j = {"access_token": hp or "HP0", "token_type": "Bearer", "expires_in": 86399, "refresh_token": hp or "HP0", "refresh_token_expires_in": 86399, "id_token": None}
        elif u.path == "/connect/tokeninfo": j = {"client_id": q.get("client_id", "ALASKA_NFS_HP_PS4_CLIENT"), "scope": "gs_ccs_client offline bytevault gos_group_enduser dp.client.default signin social_recommendation_user dp.progression.client.default dp.friends.platforms.psn", "expires_in": 86398, "pid_id": str(pid), "pid_type": "NX" if nx else "PS3", **({"nxOnlineMember": True} if nx else {}), "user_id": str(pid), "persona_id": pid, "authenticators": None, "is_underage": False}
        else: return b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"
        c = json.dumps(j, indent=2); return ("HTTP/1.1 200 OK\r\nContent-Type: application/json;charset=UTF-8\r\nContent-Length: %d\r\n\r\n%s" % (len(c), c)).encode()
    def foto(s, caminho):
        m = re.fullmatch(r"/foto/([sml])/(\d{1,18})(?:\.png)?", caminho.split("?")[0]); x = s.banco.c.execute("select plat,nome from contas where id=?", (int(m[2]) - 1000000,)).fetchone() if m else None
        if not x: return b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"
        b, sua = fotos.foto(s.fotos, PLAT.get(x[0], ("",))[0], x[1], m[1]); log.info("foto %s de %s (%s)", m[1], x[1], "propria" if sua else "letra")
        return b"HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nContent-Length: %d\r\n\r\n" % len(b) + b
    async def redireciona(s, r, w):
        """porta segura (PC) e porta simples (consoles, que chegam com o endereco ja trocado pelo plugin)"""
        try:
            while True:
                h = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 20); n = re.search(rb"(?i)content-length:\s*(\d+)", h); x = await r.readexactly(min(int(n[1]), 65536)) if n else b""
                m, c = (h.split(b"\r\n")[0].decode("latin1").split(" ") + ["", ""])[:2]; de = w.get_extra_info("peername")[0]
                if c.startswith("/redirector/getServerInstance"): nome = re.search(rb"<name>([^<]*)", x); log.info("redirecionador: %s de %s", nome[1].decode() if nome else "?", de); w.write(s.instancia())
                elif c.startswith("/foto/"): w.write(s.foto(c))
                else: log.info("web: %s %s de %s", m, c.split("?")[0][:80], de); w.write(s.conta_ea(c, {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in h.decode("latin1").split("\r\n")[1:-2])}, x))
                await w.drain()
                if w.get_extra_info("sslcontext"): break
        except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError, ssl.SSLError): pass
        except Exception as e: log.info("web: %s", type(e).__name__)
        finally: w.close()

def certificado(pasta):
    c, k = pasta / "cert.pem", pasta / "key.pem"
    if not c.exists():
        o = shutil.which("openssl") or r"C:\Program Files\Git\mingw64\bin\openssl.exe"
        subprocess.run([o, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "9000", "-subj", "/CN=hp-online", "-keyout", str(k), "-out", str(c)], check=True, capture_output=True, env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    t = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); t.load_cert_chain(c, k); return t

async def main():
    a = argparse.ArgumentParser(); a.add_argument("--ip", required=True); a.add_argument("--porta", type=int, default=10142); a.add_argument("--porta-redir", type=int, default=42230); a.add_argument("--porta-web", type=int, default=42231); a.add_argument("--dados", default=str(AQUI / "dados")); a.add_argument("--espera", type=int, default=50); a.add_argument("--porta-qos", type=int, default=10010); a.add_argument("--detalhe", action="store_true"); a = a.parse_args()
    s = Servidor(a.ip, a.dados, a.espera); s.porta = a.porta; s.detalhe = a.detalhe
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S"); logging.getLogger("asyncio").setLevel(logging.CRITICAL)
    t = certificado(Path(a.dados)); x = await asyncio.start_server(s.redireciona, "0.0.0.0", a.porta_redir, ssl=t); y = await asyncio.start_server(s.blaze, "0.0.0.0", a.porta, ssl=t); z = await asyncio.start_server(s.redireciona, "0.0.0.0", a.porta_web); v = await asyncio.start_server(sem_qos, "0.0.0.0", a.porta_qos); log.info("no ar em %s: redirecionador %d, Blaze %d, consoles %d", a.ip, a.porta_redir, a.porta, a.porta_web)
    async with x, y, z, v: await asyncio.gather(*(k.serve_forever() for k in (x, y, z, v)))
if __name__ == "__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
