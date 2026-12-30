"""
trocas.py - gera jogos/<jogo>/trocas.h a partir dos arquivos do jogo

  python -X utf8 tools/trocas.py <jogo> eboot.bin=<arquivo> [Outro.prx=<arquivo> ...] [opcoes]
     --com-arquivos   desvia open/sceKernelOpen (endereco dentro de arquivo do jogo)
     --com-resolver   desvia sceNetResolverStartNtoa (NAO TESTADO; nao usar em jogo da EA)
     --com-http       desvia sceHttp (base/http.c): o jogo fala com a empresa pela biblioteca web do sistema
     --listar         so mostra o que o jogo usa da PSN e da rede, sem gravar

O nome antes do "=" e o do modulo no console (o eboot sempre primeiro). Os arquivos precisam estar
decifrados (tools/pega.py copia do console com o jogo ABERTO).
"""
import os, re, struct, sys
sys.stdout.reconfigure(encoding='utf8', errors='replace')
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import elfo

P = {  # funcao do sistema -> (nossa, desvio guardado)
 'sceNpGetState': ('psn_get_state', 0), 'sceNpGetAccountIdA': ('psn_account_a', 0), 'sceNpGetAccountId': ('psn_account', 0),
 'sceNpGetOnlineId': ('psn_online_id', 0), 'sceNpGetNpId': ('psn_np_id', 0), 'sceNpGetUserIdByAccountId': ('psn_user_by_account', 0),
 'sceNpCreateRequest': ('psn_criar', 0), 'sceNpCreateAsyncRequest': ('psn_criar', 0), 'sceNpDeleteRequest': ('psn_ok', 0),
 'sceNpAbortRequest': ('psn_ok', 0), 'sceNpWaitAsync': ('psn_pronto', 0), 'sceNpPollAsync': ('psn_poll', 'r_poll'),
 'sceNpCheckNpAvailability': ('psn_ok', 0), 'sceNpCheckNpAvailabilityA': ('psn_ok', 0), 'sceNpCheckPlus': ('psn_plus', 'r_plus'),
 'sceNpGetAccountCountryA': ('psn_pais', 0),
 'sceNpGetParentalControlInfo': ('psn_parental', 0), 'sceNpGetParentalControlInfoA': ('psn_parental', 0),
 'sceNpSetContentRestriction': ('psn_ok', 0), 'sceNpNotifyPlusFeature': ('psn_ok', 0),
 'sceNpRegisterStateCallback': ('psn_reg_cb', 0), 'sceNpRegisterStateCallbackA': ('psn_reg_cb_a', 0),
 'sceNpRegisterStateCallbackForToolkit': ('psn_reg_cb', 0), 'sceNpUnregisterStateCallbackForToolkit': ('psn_ok', 0),
 'sceNpUnregisterStateCallback': ('psn_ok', 0), 'sceNpUnregisterStateCallbackA': ('psn_ok', 0), 'sceNpCheckCallback': ('psn_check_cb', 'r_check_cb'),
 'sceNpAuthCreateRequest': ('psn_criar', 0), 'sceNpAuthCreateAsyncRequest': ('psn_criar', 0), 'sceNpAuthDeleteRequest': ('psn_ok', 0),
 'sceNpAuthAbortRequest': ('psn_ok', 0), 'sceNpAuthPollAsync': ('psn_pronto', 0), 'sceNpAuthWaitAsync': ('psn_pronto', 0),
 'sceNpAuthGetAuthorizationCode': ('psn_auth_code', 0), 'sceNpAuthGetAuthorizationCodeA': ('psn_auth_code', 0), 'sceNpAuthGetIdTokenA': ('psn_id_token', 0),
 'sceNetCtlGetState': ('rede_estado', 0), 'sceNetCtlGetResult': ('rede_resultado', 0),
 'sceUserServiceGetInitialUser': (0, 'r_usuario_inicial'), 'sceUserServiceGetUserName': (0, 'r_usuario_nome'),
}
MOD = {'sceKernelLoadStartModule': ('mod_carregar', 0)}      # so quando ha modulos alem do eboot
ARQ = {'open': ('arq_open', 0), 'sceKernelOpen': ('arq_kopen', 0)}
RES = {'sceNetResolverStartNtoa': ('rede_resolver', 'r_resolver')}
HTTP = {'sceHttpCreateConnectionWithURL': ('http_conexao', 'r_http_conexao'), 'sceHttpCreateRequestWithURL2': ('http_pedido', 'r_http_pedido'), 'sceHttpAddRequestHeader': ('http_cabecalho', 'r_http_cabecalho')}
# DirtySDK: SocketInTextGetAddr = f(texto) que chama g(sockaddr[], texto) e devolve o IP
DIRTY = re.compile(rb'\x55\x48\x89\xe5\x53\x48\x83\xec\x18\x48\x89\xf8.{17,24}?\xe8(....)\x89\xc1\x31\xc0\x85\xc9\x75.\x0f\xb6\x4d.\xc1\xe1\x08\x0f\xb6\x45', re.S)

def saltos(e):
    """slot -> [enderecos dos saltos], nos trechos de codigo"""
    r = {}
    for va, b, _m, fl in e.load:
        if not fl & 1: continue
        for m in re.finditer(rb'\xff\x25(....)(?:\xcc{10}|\x68....\xe9....)', b, re.S):
            d = struct.unpack('<i', m.group(1))[0]; s = va + m.start()
            if s % 16 == 8 or s % 16 == 0: r.setdefault(s + 6 + d, []).append((s, d))
    return r

def dirty(e):
    r = []
    for va, b, _m, fl in e.load:
        if not fl & 1: continue
        for m in DIRTY.finditer(b): r.append((va + m.start(), va + m.end(1) + struct.unpack('<i', m.group(1))[0]))
    return r

def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]; op = {x for x in sys.argv[1:] if x.startswith('--')}
    if len(a) < 2 or not a[1].startswith('eboot.bin='): sys.exit(__doc__)
    mapa = dict(P)
    if len(a) > 2: mapa.update(MOD)
    if '--com-arquivos' in op: mapa.update(ARQ)
    if '--com-resolver' in op: mapa.update(RES)
    if '--com-http' in op: mapa.update(HTTP)
    out, alvos, avisos = [], [], []
    for k, par in enumerate(a[1:]):
        mod, arq = par.split('=', 1); e = elfo.E(arq.replace('\\', '/')); base = e.load[0][0]; sl = saltos(e); L = []; fora = []
        for slot, bruto in e.imp.items():
            n = e.nome(bruto); lib = e.lib(bruto)
            if n in mapa:
                for s, d in sl.get(slot, []): L.append((s - base, d, *mapa[n], n))
                if slot not in sl: avisos.append(f'{mod}: {n} importada mas sem salto (usada por ponteiro?)')
            elif re.match(r'libSceNp|libSceNet|libSceInvitation|libSceHttp|libSceSsl', lib) : fora.append(f'{lib}: {n}')
        L.sort(key=lambda x: x[4])
        print(f'== {mod}: base 0x{base:x}, {len(L)} trocas'); [print(f'   0x{s:<8x} {n:36} -> {f or "(so guarda)"}') for s, d, f, g, n in L]
        print(f'   -- {len(fora)} funcoes de rede/PSN que ficam verdadeiras:'); [print('      ' + x) for x in sorted(set(fora))]
        t = f'T{k}'
        out.append(f'static const Troca {t}[] = {{   /* {mod} */\n' + ''.join(f'    {{ 0x{s:x}, {d:#x}, {f"(void *){f}" if f else "0"}, {"&" + g if g else "0"} }},   /* {n} */\n' for s, d, f, g, n in L) + '};\n')
        if L: alvos.append(f'    {{ "{mod}", {t}, (int)(sizeof({t}) / sizeof({t}[0])), 0 }},\n')
        elif k == 0: sys.exit('nenhuma troca no eboot: arquivo cifrado ou errado?')
        else: out.pop(); avisos.append(f'{mod}: nada a trocar, ficou de fora')
        if k == 0:
            c = dirty(e); print('   DirtySDK (jogo da EA):', [f'0x{x:x} -> 0x{y:x}' for x, y in c] or 'nao')
            if len(c) == 1: out.insert(0, f'#define T_DIRTYSDK_TEXTO_IP   0x{c[0][0] - base:x}\n#define T_DIRTYSDK_TEXTO_SOCK 0x{c[0][1] - base:x}\n')
            elif c: avisos.append('DirtySDK: mais de um candidato, conferir no codigo')
    if len(alvos) > 1 and not any('mod_carregar' in x for x in out): avisos.append('ha modulos alem do eboot, mas ninguem chama sceKernelLoadStartModule: os que entrarem tarde nao serao trocados')
    for x in avisos: print('AVISO', x)
    if '--listar' in op: return
    p = os.path.join(AQUI, '..', 'jogos', a[0]); os.makedirs(p, exist_ok=True)
    with open(os.path.join(p, 'trocas.h'), 'w', encoding='utf8', newline='\n') as f:
        f.write('/* GERADO por tools/trocas.py - nao editar. Enderecos a partir do comeco de cada modulo. */\n#include "../../base/base.h"\n\n')
        f.write('\n'.join(out) + '\nAlvo ALVOS[] = {\n' + ''.join(alvos) + '};\nconst int N_ALVOS = (int)(sizeof(ALVOS) / sizeof(ALVOS[0]));\n')
    print('gravado', os.path.normpath(os.path.join(p, 'trocas.h')))
if __name__ == '__main__': main()
