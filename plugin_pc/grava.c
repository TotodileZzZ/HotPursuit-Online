/*
    HP-Online.asi (com -DONLINE) e gravador de conversa - Hot Pursuit Remastered (PC, 64 bits, Steam build 10351285)
    So anota a conversa do jogo com a EA (antes da criptografia) e os pacotes UDP, em gravacoes\pcNNN.bin
    ao lado do .asi. Nao muda endereco nem resposta. Senhas reconhecidas sao apagadas antes de gravar.
    Troca 13 chamadas em codigo comum; nao toca na parte protegida do jogo.
*/
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nucleo.h"
#ifdef ONLINE
#define NOME_LOG L"HP-Online.log"
#else
#define NOME_LOG L"NFSHP-Gravador.log"
#endif
static wchar_t g_pasta[MAX_PATH]; static HANDLE g_arq = INVALID_HANDLE_VALUE;
void dormir_us(unsigned n) { (void)n; SwitchToThread(); }
uint64_t agora_us(void) { LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c); return (uint64_t)(c.QuadPart / f.QuadPart * 1000000 + c.QuadPart % f.QuadPart * 1000000 / f.QuadPart); }
static void lg(const char *fmt, ...)
{
    char m[400]; wchar_t p[MAX_PATH + 32]; SYSTEMTIME t; DWORD w; GetLocalTime(&t);
    int n = snprintf(m, sizeof(m), "%02d:%02d:%02d.%03d ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    va_list a; va_start(a, fmt); int k = vsnprintf(m + n, sizeof(m) - n - 2, fmt, a); va_end(a); if (k < 0) return;
    n = (int)strlen(m); m[n++] = '\r'; m[n++] = '\n'; swprintf(p, MAX_PATH + 32, L"%ls" NOME_LOG, g_pasta);
    HANDLE h = CreateFileW(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS, 0, NULL);
    if (h != INVALID_HANDLE_VALUE) { WriteFile(h, m, (DWORD)n, &w, NULL); CloseHandle(h); }
}
/* ---- desvio de uma funcao inteira: copia as primeiras instrucoes e pula para a nossa ---- */
static size_t tam_instrucao(const unsigned char *p)             /* so o que aparece no comeco de funcoes; 0 = nao sei */
{
    size_t i = 0;
    if ((p[i] & 0xF0) == 0x40) i++;                            /* REX */
    unsigned char o = p[i++];
    if (o >= 0x50 && o <= 0x57) return i;                      /* push */
    if (o != 0x89 && o != 0x8B && o != 0x8D && o != 0x81 && o != 0x83 && o != 0x33) return 0;
    unsigned char m = p[i++], mod = m >> 6, rm = m & 7;
    if (mod == 0 && rm == 5) return 0;                         /* relativo ao RIP: nao pode mudar de lugar */
    if (mod != 3 && rm == 4) { if (mod == 0 && (p[i] & 7) == 5) return 0; i++; }
    i += mod == 1 ? 1 : mod == 2 ? 4 : 0;
    return i + (o == 0x81 ? 4 : o == 0x83 ? 1 : 0);
}

static void poe_salto(unsigned char *d, const void *para)       /* jmp [rip+0] ; endereco (14 bytes) */
{
    static const unsigned char s[6] = {0xFF, 0x25, 0, 0, 0, 0};
    memcpy(d, s, 6); memcpy(d + 6, &para, 8);
}

static int desviar(const char *nome, void *nossa, void **original)
{
    unsigned char *f = (unsigned char *)GetProcAddress(GetModuleHandleW(L"ws2_32.dll"), nome), novo[14];
    size_t n = 0, k; DWORD velho;
    if (!f) { lg("%s nao existe", nome); return 0; }
    while (n < sizeof(novo)) { if (!(k = tam_instrucao(f + n))) { lg("%s comeca de um jeito que nao conheco", nome); return 0; } n += k; }
    unsigned char *t = VirtualAlloc(NULL, 64, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!t) return 0;
    memcpy(t, f, n); poe_salto(t + n, f + n);
    if (!VirtualProtect(t, 64, PAGE_EXECUTE_READ, &velho) || !VirtualProtect(f, sizeof(novo), PAGE_EXECUTE_READWRITE, &velho)) {
        lg("%s: o Windows nao deixou (%lu)", nome, GetLastError()); return 0;
    }
    *original = t;
    poe_salto(novo, nossa);
    *(volatile short *)f = (short)0xFEEB;                      /* quem chegar agora espera aqui (jmp $) */
    memcpy(f + 2, novo + 2, sizeof(novo) - 2);
    MemoryBarrier();
    *(volatile short *)f = *(short *)novo;
    VirtualProtect(f, sizeof(novo), velho, &velho);
    FlushInstructionCache(GetCurrentProcess(), f, sizeof(novo));
    return 1;
}


/* ---- pacotes UDP ---- */
static int (WSAAPI *r_sendto)(SOCKET, const char *, int, int, const struct sockaddr *, int);
static int (WSAAPI *r_recvfrom)(SOCKET, char *, int, int, struct sockaddr *, int *);
static volatile LONG g_udp;
static void viu(SOCKET s, const struct sockaddr *a, const void *b, int n, int envio)
{
    if (n <= 0 || g_udp > 400000) return;
    int erro = WSAGetLastError(); InterlockedIncrement(&g_udp);
    /* o jogo usa soquetes IPv6 com o IPv4 no fim do endereco; guardamos sempre como sockaddr_in */
    struct sockaddr_in v; memset(&v, 0, sizeof(v)); v.sin_family = AF_INET;
    if (a && a->sa_family == AF_INET) memcpy(&v, a, sizeof(v));
    else if (a && a->sa_family == AF_INET6) { const struct sockaddr_in6 *w = (const struct sockaddr_in6 *)a; v.sin_port = w->sin6_port; memcpy(&v.sin_addr, (const char *)&w->sin6_addr + 12, 4); }
    grava(envio ? R_UDP_ENVIA : R_UDP_RECEBE, (uint64_t)s, b, (uint32_t)n, 1500, &v, 16); WSASetLastError(erro);
}
static int WSAAPI n_sendto(SOCKET s, const char *b, int n, int f, const struct sockaddr *a, int t) { int r = r_sendto(s, b, n, f, a, t); viu(s, a, b, r, 1); return r; }
static int WSAAPI n_recvfrom(SOCKET s, char *b, int n, int f, struct sockaddr *a, int *t) { int r = r_recvfrom(s, b, n, f, a, t); if (r >= 0) viu(s, a, b, r, 0); return r; }
/* O jogo pode receber "por encomenda" (overlapped): guardamos o pedido e olhamos quando ele fica pronto. */
static int (WSAAPI *r_wsarf)(SOCKET, LPWSABUF, DWORD, LPDWORD, LPDWORD, struct sockaddr *, LPINT, LPWSAOVERLAPPED, LPWSAOVERLAPPED_COMPLETION_ROUTINE);
static BOOL (WSAAPI *r_gor)(SOCKET, LPWSAOVERLAPPED, LPDWORD, BOOL, LPDWORD);
static struct { LPWSAOVERLAPPED ov; const void *b; const struct sockaddr *a; } g_ped[32];
static SRWLOCK g_tped = SRWLOCK_INIT;

static int WSAAPI n_wsarf(SOCKET s, LPWSABUF b, DWORD nb, LPDWORD lidos, LPDWORD fl, struct sockaddr *a, LPINT ta, LPWSAOVERLAPPED ov, LPWSAOVERLAPPED_COMPLETION_ROUTINE cr)
{
    if (ov && b && nb) {
        int i, livre = -1;
        AcquireSRWLockExclusive(&g_tped);
        for (i = 0; i < 32 && g_ped[i].ov != ov; i++) if (livre < 0 && !g_ped[i].ov) livre = i;
        if (i == 32) i = livre;
        if (i >= 0) { g_ped[i].ov = ov; g_ped[i].b = b[0].buf; g_ped[i].a = a; }
        ReleaseSRWLockExclusive(&g_tped);
    }
    int r = r_wsarf(s, b, nb, lidos, fl, a, ta, ov, cr);
    if (!ov && !r && lidos && b && nb) viu(s, a, b[0].buf, (int)*lidos, 0);
    return r;
}
static BOOL WSAAPI n_gor(SOCKET s, LPWSAOVERLAPPED ov, LPDWORD n, BOOL espera, LPDWORD fl)
{
    BOOL r = r_gor(s, ov, n, espera, fl);
    if (r && n) {
        const void *b = NULL; const struct sockaddr *a = NULL;
        AcquireSRWLockExclusive(&g_tped);
        for (int i = 0; i < 32; i++) if (g_ped[i].ov == ov) { b = g_ped[i].b; a = g_ped[i].a; g_ped[i].ov = NULL; break; }
        ReleaseSRWLockExclusive(&g_tped);
        if (b) viu(s, a, b, (int)*n, 0);
    }
    return r;
}


static unsigned char *g_base;
#ifdef ONLINE
#include "online.h"
#else
#define ANTES_DE_ENVIAR(s, b, n)
#define CHAMADAS_ONLINE
#define LIGA_ONLINE() 0
#define QUER_GRAVAR 1
#endif
/* ---- ProtoSSL: trocamos as CHAMADAS (e8 rel32), as funcoes ficam como estao ---- */
#define F_CONECTA 0x60e880u
#define F_ENVIA   0x60f5b0u
#define F_RECEBE  0x60f450u
static int n_conecta(void *s, int seg, const char *h, uint32_t ip, int porta)
{
    uint32_t e[3] = { (uint32_t)seg, ip, (uint32_t)porta }; grava(R_CONECTA, (uint64_t)s, h ? h : "", h ? (uint32_t)strnlen(h, 512) : 0, 512, e, sizeof(e));
    return ((int (*)(void *, int, const char *, uint32_t, int))(g_base + F_CONECTA))(s, seg, h, ip, porta);
}
static int n_envia(void *s, const char *b, int n)
{ ANTES_DE_ENVIAR(s, b, n); int r = ((int (*)(void *, const char *, int))(g_base + F_ENVIA))(s, b, n); if (r > 0) grava(R_ENVIA, (uint64_t)s, b, (uint32_t)r, 1u << 18, 0, 0); return r; }
static int n_recebe(void *s, char *b, int n)
{ int r = ((int (*)(void *, char *, int))(g_base + F_RECEBE))(s, b, n); if (r > 0) grava(R_RECEBE, (uint64_t)s, b, (uint32_t)r, 1u << 18, 0, 0); return r; }
#ifdef ONLINE
static void n_atualiza(void *s) { prepara(s); ((void (*)(void *))(g_base + F_ATUALIZA))(s); }
#endif
static const struct { uint32_t onde, alvo; } CH[] = { CHAMADAS_ONLINE
    { 0x5fd7d8, F_CONECTA }, { 0x64a64e, F_CONECTA }, { 0x64d1f6, F_CONECTA }, { 0x5fee40, F_ENVIA }, { 0x64e4f3, F_ENVIA }, { 0x674faa, F_ENVIA },
    { 0x5fd693, F_RECEBE }, { 0x5fd829, F_RECEBE }, { 0x5fec9b, F_RECEBE }, { 0x64ae6e, F_RECEBE }, { 0x64e1a7, F_RECEBE }, { 0x64e3cd, F_RECEBE }, { 0x6728d6, F_RECEBE } };
#define NCH (sizeof(CH) / sizeof(CH[0]))
static int conferem(void)
{
    int n = 0; for (unsigned i = 0; i < NCH; i++) { unsigned char *p = g_base + CH[i].onde; int32_t d; memcpy(&d, p + 1, 4); n += p[0] == 0xE8 && CH[i].onde + 5 + d == CH[i].alvo; } return n;
}
static int trocar_chamadas(void)
{
    unsigned char *t = NULL; DWORD v;                          /* os saltos precisam ficar a menos de 2 GB */
    for (int k = 1; k < 8000 && !t; k++) t = VirtualAlloc(g_base - 0x10000ull * k, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!t) { lg("sem memoria perto do jogo"); return 0; }
    poe_salto(t, (void *)n_conecta); poe_salto(t + 16, (void *)n_envia); poe_salto(t + 32, (void *)n_recebe);
#ifdef ONLINE
    poe_salto(t + 48, (void *)n_atualiza); poe_salto(t + 64, (void *)n_foto); poe_salto(t + 80, (void *)n_pede);
#endif
    if (!VirtualProtect(t, 4096, PAGE_EXECUTE_READ, &v)) return 0;
    int ok = 0;
    for (unsigned i = 0; i < NCH; i++) {
        unsigned char *p = g_base + CH[i].onde, *d = t + (CH[i].alvo == F_CONECTA ? 0 : CH[i].alvo == F_ENVIA ? 16 : CH[i].alvo == F_RECEBE ? 32 : CH[i].alvo == 0x2c0730u ? 64 : CH[i].alvo == 0x289390u ? 80 : 48);
        if (!VirtualProtect(p, 5, PAGE_EXECUTE_READWRITE, &v)) { lg("%x: o Windows nao deixou (%lu)", CH[i].onde, GetLastError()); continue; }
        InterlockedExchange((volatile LONG *)(p + 1), (LONG)(d - (p + 5))); VirtualProtect(p, 5, v, &v); FlushInstructionCache(GetCurrentProcess(), p, 5); ok++;
    }
    return ok;
}
static void no_disco(const void *p, uint32_t n) { DWORD w; WriteFile(g_arq, p, n, &w, NULL); }
static int abrir_arquivo(void)
{
    wchar_t p[MAX_PATH + 40]; swprintf(p, MAX_PATH + 40, L"%lsgravacoes", g_pasta); CreateDirectoryW(p, NULL);
    for (int i = 1; i < 1000 && g_arq == INVALID_HANDLE_VALUE; i++) { swprintf(p, MAX_PATH + 40, L"%lsgravacoes\\pc%03d.bin", g_pasta, i); g_arq = CreateFileW(p, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_NEW, 0, NULL); }
    if (g_arq != INVALID_HANDLE_VALUE) lg("gravando em %ls", p);
    return g_arq != INVALID_HANDLE_VALUE;
}
static int ligar(void)                                       /* 1 = ligado */
{
    if (QUER_GRAVAR && !abrir_arquivo()) { lg("nao consegui criar o arquivo"); return 0; }
    grava(R_INICIO, (uint64_t)g_base, "pc 10351285", 11, 16, 0, 0);
    int n = trocar_chamadas();
    int u = !QUER_GRAVAR ? 0 : desviar("sendto", (void *)n_sendto, (void **)&r_sendto) + desviar("recvfrom", (void *)n_recvfrom, (void **)&r_recvfrom)
          + desviar("WSARecvFrom", (void *)n_wsarf, (void **)&r_wsarf) + desviar("WSAGetOverlappedResult", (void *)n_gor, (void **)&r_gor);
    lg("%s: chamadas %d/%d, udp %d/4", n == (int)NCH ? "LIGADO" : "INCOMPLETO", n, (int)NCH, u);
#ifdef ONLINE
    if (n == (int)NCH) lg("fotos de outras plataformas: %s", libera_fotos() ? "liberadas" : "NAO liberadas");
#endif
    return n == (int)NCH;
}
#ifndef TESTE
static DWORD WINAPI linha(void *x)
{
    (void)x; g_base = (unsigned char *)GetModuleHandleW(NULL); int ult = -1; DWORD t0 = GetTickCount();
    const IMAGE_NT_HEADERS *nt = (const void *)(g_base + ((const IMAGE_DOS_HEADER *)g_base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage < 0x700000) { lg("nao e o Hot Pursuit"); return 0; }
    for (;;) {                                                /* o codigo so fica legivel alguns segundos depois de abrir */
        int n = conferem(); if (n == (int)NCH) break;
        if (n != ult) { lg("esperando o codigo do jogo (%d/%d)", n, (int)NCH); ult = n; }
        if (GetTickCount() - t0 > 600000) { lg("NAO LIGOU: outra versao do jogo?"); return 0; }
        Sleep(20);
    }
    if (!ligar()) return 0;
    if (!QUER_GRAVAR) return 0;
    for (;;) { despeja(no_disco); Sleep(100); }
}
BOOL WINAPI DllMain(HINSTANCE eu, DWORD motivo, LPVOID r)
{
    (void)r;
    if (motivo == DLL_PROCESS_DETACH && g_arq != INVALID_HANDLE_VALUE && !trava) { despeja(no_disco); return TRUE; }
    if (motivo != DLL_PROCESS_ATTACH) return TRUE;
    DisableThreadLibraryCalls(eu); DWORD n = GetModuleFileNameW(eu, g_pasta, MAX_PATH); wchar_t *b = n && n < MAX_PATH ? wcsrchr(g_pasta, L'\\') : NULL;
    if (!b) return TRUE;
    b[1] = 0; lg("== carregado"); (void)LIGA_ONLINE(); HANDLE h = CreateThread(NULL, 0, linha, NULL, 0, NULL); if (h) CloseHandle(h);
    return TRUE;
}
#endif
