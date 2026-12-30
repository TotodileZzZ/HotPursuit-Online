/* base.c - entrada do plugin, log, configuracao e troca dos saltos. Ver GUIA.md. */
#include <string.h>
#include <stdarg.h>
#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include "base.h"

#define PAGINA 0x4000u
/* O GoldHEN do PS4 entra com a pilha fora do alinhamento de 16: sem isto o jogo cai. */
#define ENTRADA __attribute__((visibility("default"))) __attribute__((force_align_arg_pointer))

char g_servidor[64];
uint32_t g_servidor_ip = 0;
bool g_so_dns = false;
uint64_t g_eboot = 0;

void lg(const char *fmt, ...)
{
    char m[420], p[128]; int k = snprintf(m, sizeof(m), "%7u ", (unsigned)(sceKernelGetProcessTime() / 1000));
    va_list ap; va_start(ap, fmt);
    int n = vsnprintf(m + k, sizeof(m) - k - 1, fmt, ap); va_end(ap);
    if (n < 0) return;
    n += k; if (n > (int)sizeof(m) - 2) n = sizeof(m) - 2;
    m[n] = 0; klog("[%s] %s\n", JOGO.nome, m); m[n++] = '\n';      /* uma gravacao por linha: ha varias threads */
    snprintf(p, sizeof(p), "%s/plugin.log", JOGO.pasta);
    int fd = open(p, O_WRONLY | O_CREAT | O_APPEND, 0777);
    if (fd >= 0) { write(fd, m, n); close(fd); }
}

void notificar(const char *texto)
{
    OrbisNotificationRequest r;
    memset(&r, 0, sizeof(r));
    r.targetId = -1;
    r.useIconImageUri = 1;
    snprintf(r.message, sizeof(r.message), "%s: %s", JOGO.nome, texto);
    strncpy(r.iconUri, "cxml://psnotification/tex_icon_system", sizeof(r.iconUri) - 1);
    sceKernelSendNotificationRequest(0, &r, sizeof(r), 0);
}

bool ler_linha(const char *arquivo, char *saida, size_t cap)
{
    char p[128], t[160]; snprintf(p, sizeof(p), "%s/%s", JOGO.pasta, arquivo);
    int fd = open(p, O_RDONLY, 0);
    if (fd < 0) return false;
    int n = (int)read(fd, t, sizeof(t) - 1); close(fd);
    if (n <= 0) return false;
    t[n] = 0;
    char *q = t; while (*q == ' ' || *q == '\t') q++;
    q[strcspn(q, "\r\n")] = 0;
    for (size_t k = strlen(q); k && (q[k - 1] == ' ' || q[k - 1] == '\t'); ) q[--k] = 0;
    if (!q[0] || strlen(q) >= cap) return false;
    strcpy(saida, q);
    return true;
}
bool existe(const char *arquivo)
{
    char p[128]; snprintf(p, sizeof(p), "%s/%s", JOGO.pasta, arquivo);
    int fd = open(p, O_RDONLY, 0);
    if (fd >= 0) close(fd);
    return fd >= 0;
}

static bool ler_servidor(void)
{
    if (!ler_linha("server.txt", g_servidor, sizeof(g_servidor))) return false;
    for (const char *c = g_servidor; *c; c++)
        if (!((*c >= '0' && *c <= '9') || (*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || *c == '.' || *c == '-')) return false;
    unsigned a, b, c, d; char resto;
    if (sscanf(g_servidor, "%u.%u.%u.%u%c", &a, &b, &c, &d, &resto) == 4 && a < 256 && b < 256 && c < 256 && d < 256)
        g_servidor_ip = a << 24 | b << 16 | c << 8 | d;
    return true;
}

/* ---- saltos ----
   Os programas do jogo chamam o sistema por saltos de 16 bytes, de dois tipos:
       ff 25 disp32 ; cc * 10                          slot ja preenchido
       ff 25 disp32 ; 68 idx32 ; e9 rel32 (PLT0)       slot preenchido na 1a chamada
   Trocamos o salto (codigo do jogo na memoria), nunca as bibliotecas do sistema. */
bool gravavel(void *onde, size_t n)
{
    uintptr_t p = (uintptr_t)onde & ~(uintptr_t)(PAGINA - 1), f = ((uintptr_t)onde + n + PAGINA - 1) & ~(uintptr_t)(PAGINA - 1);
    int r = sceKernelMprotect((void *)p, f - p, VM_PROT_ALL);
    if (r < 0) lg("o console nao deixou alterar %p (0x%08x)", onde, r);
    return r >= 0;
}
static void escrever_salto(uint8_t *s, const void *nossa)
{
    static const uint8_t jmp[6] = { 0xff, 0x25, 0, 0, 0, 0 };
    memcpy(s, jmp, 6); memcpy(s + 6, &nossa, 8);
}
bool desviar_funcao(uint64_t onde, const uint8_t *orig, size_t n, void *nossa)
{
    if (memcmp((void *)onde, orig, n) != 0 || !gravavel((void *)onde, 14)) return false;
    escrever_salto((uint8_t *)onde, nossa);
    return true;
}

static int tipo_salto(const uint8_t *s, int32_t disp)
{
    int32_t d; memcpy(&d, s + 2, 4);
    if (s[0] != 0xff || s[1] != 0x25 || d != disp) return 0;
    if (s[6] == 0x68 && s[11] == 0xe9) return 2;
    for (int i = 6; i < 16; i++) if (s[i] != 0xcc) return 0;
    return 1;
}
static bool trocar(uint8_t *s, const Troca *t)
{
    static uint8_t *livre = 0, *fim = 0;
    Desvio d = { (void **)(s + 6 + t->disp), 0, 0 };
    if (tipo_salto(s, t->disp) == 2) {               /* guarda a metade que liga a funcao na 1a chamada */
        int32_t plt0; memcpy(&plt0, s + 12, 4);
        if (livre == fim) {
            void *p = 0;
            if (sceKernelMmap(0, PAGINA, VM_PROT_ALL, 0x1000 | 0x2, -1, 0, &p) < 0 || !p) return false;
            livre = (uint8_t *)p; fim = livre + PAGINA;
        }
        memcpy(livre, s + 6, 5); escrever_salto(livre + 5, s + 16 + plt0);
        d.pendente = s + 6; d.ligar = livre; livre += 32;
    }
    if (t->d && !t->d->slot) *t->d = d;
    if (!t->nossa) return true;
    if (!gravavel(s, 16)) return false;
    /* o destino entra antes; o salto novo so vale na ultima gravacao */
    memcpy(s + 6, &t->nossa, 8);
    __sync_synchronize();
    __atomic_store_n((int32_t *)(void *)(s + 2), 0, __ATOMIC_SEQ_CST);
    return true;
}
void *verdadeira(const Desvio *d)
{
    if (!d->slot) return 0;
    void *f = *(void *volatile *)d->slot;
    return d->ligar && f == d->pendente ? d->ligar : f;
}

/* so_dns.txt: a PSN e de verdade; nada da PSN e trocado, menos a assinatura Plus (rede e arquivos continuam) */
static bool pular(const Troca *t)
{
    static void *const ficam[] = { (void *)psn_plus, (void *)psn_poll, (void *)rede_estado, (void *)rede_resultado,
                                   (void *)rede_resolver, (void *)arq_open, (void *)arq_kopen, (void *)mod_carregar,
                                   (void *)http_conexao, (void *)http_pedido, (void *)http_cabecalho };
    if (!g_so_dns || !t->nossa) return false;
    for (unsigned i = 0; i < sizeof(ficam) / sizeof(ficam[0]); i++) if (t->nossa == ficam[i]) return false;
    return true;
}
static int trocar_modulo(uint64_t base, const Alvo *a)
{
    int feitas = 0;
    for (int i = 0; i < a->n; i++)                    /* tudo ou nada: confere todos antes */
        if (!tipo_salto((const uint8_t *)(base + a->t[i].stub), a->t[i].disp)) {
            lg("%s: 0x%x nao bate com a versao %s", a->modulo, a->t[i].stub, JOGO.versao); return -1;
        }
    for (int i = 0; i < a->n; i++) {
        Troca t = a->t[i];
        if (pular(&t)) t.nossa = 0;
        if (!trocar((uint8_t *)(base + t.stub), &t)) return -1;
        feitas += t.nossa != 0;
    }
    lg("%s: %d ligada(s), %d conferida(s), base %p", a->modulo, feitas, a->n, (void *)base);
    return 1;
}
static void procurar_modulos(void)
{
    static volatile int trava = 0; static bool avisou = false; bool falta = false;
    for (int i = 0; i < N_ALVOS; i++) falta |= ALVOS[i].estado == 0;
    if (!falta) return;
    while (__sync_lock_test_and_set(&trava, 1)) sceKernelUsleep(200);
    OrbisKernelModuleInfoEx info;
    for (int m = 0; m < 1024; m++) {
        memset(&info, 0, sizeof(info)); info.size = sizeof(info);
        if (sceKernelGetModuleInfoInternal(m, &info) < 0) continue;
        for (int i = 0; i < N_ALVOS; i++) {
            if (ALVOS[i].estado != 0 || strcmp(info.name, ALVOS[i].modulo) != 0) continue;
            uint64_t base = (uint64_t)info.segmentInfo[0].address;
            if (i == 0) g_eboot = base;
            ALVOS[i].estado = trocar_modulo(base, &ALVOS[i]);
            if (ALVOS[i].estado < 0) { char t[64]; snprintf(t, sizeof(t), "o jogo nao esta na versao %s", JOGO.versao); notificar(t); }
        }
    }
    bool todos = true;
    for (int i = 0; i < N_ALVOS; i++) todos &= ALVOS[i].estado == 1;
    if (todos && !avisou) { char t[96]; avisou = true; snprintf(t, sizeof(t), "online proprio ligado (%s)", g_servidor); notificar(t); }
    __sync_lock_release(&trava);
}
/* alguns programas so entram depois do jogo abrir: olhamos de novo a cada um */
int mod_carregar(const char *nome, size_t a, const void *b, uint32_t c, void *d, void *e)
{
    int r = (int)sceKernelLoadStartModule(nome, a, b, c, d, e);
    VEZES(40, "modulo %s -> 0x%x", nome ? nome : "?", r);
    procurar_modulos();
    return r;
}

static int32_t comecar(const char *via)
{
    static bool ja = false;
    if (ja) return 0;
    ja = true;
    OrbisAppInfo ai; memset(&ai, 0, sizeof(ai)); sceKernelGetAppInfo(0, &ai);
    if (JOGO.titulos && ai.TitleId[0])   /* no PS4 volta vazio: conferir pelos bytes */ {
        bool meu = false;
        for (int i = 0; JOGO.titulos[i]; i++) meu |= strcmp(ai.TitleId, JOGO.titulos[i]) == 0;
        if (!meu) return 0;
    }
    lg("== %s (via %s) TitleId=%s", JOGO.nome, via, ai.TitleId);
    if (!ler_servidor()) { lg("sem server.txt valido: nada foi ligado"); notificar("falta o server.txt"); return 0; }
    g_so_dns = JOGO.psn_real_se_so_dns && existe("so_dns.txt");
    lg("servidor %s%s", g_servidor, g_so_dns ? " ; PSN verdadeira (so_dns.txt)" : "");
    procurar_modulos();
    if (ALVOS[0].estado != 1) return 0;
    if (JOGO.dirtysdk_texto_ip) {
        static const uint8_t ini[] = { 0x55, 0x48, 0x89, 0xe5, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xf8 };
        bool ok = g_servidor_ip && desviar_funcao(g_eboot + JOGO.dirtysdk_texto_ip, ini, sizeof(ini), (void *)rede_texto_ip);
        lg("enderecos da EA -> servidor: %s", ok ? "OK" : "FALHOU (server.txt precisa ser um IP)");
        if (!ok) notificar("enderecos NAO redirecionados (ver plugin.log)");
    }
    if (JOGO.extra) JOGO.extra(g_eboot);
    return 0;
}

int32_t ENTRADA module_start(size_t argc, const void *args)          { (void)argc; (void)args; return comecar("module_start"); }  /* GoldHEN */
int32_t ENTRADA plugin_load(int32_t argc, const char *argv[])        { (void)argc; (void)argv; return comecar("plugin_load"); }   /* nexHEN  */
int32_t ENTRADA plugin_unload(int32_t argc, const char *argv[])      { (void)argc; (void)argv; return 0; }
int32_t ENTRADA module_stop(size_t argc, const void *args)           { (void)argc; (void)args; return 0; }

/* nomes que alguns carregadores procuram */
__attribute__((visibility("default"))) const char *g_pluginName = PLUGIN_JOGO;
__attribute__((visibility("default"))) const char *g_pluginDesc = "online proprio";
__attribute__((visibility("default"))) const char *g_pluginAuth = "TotodileZ";
