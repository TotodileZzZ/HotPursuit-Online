/*
    Desvio para o nosso servidor. HP-Online.ini, na pasta do .asi:
        servidor=192.168.0.10      (vazio ou com # na frente: joga no oficial, sem mudar nada)
        nome=SeuNome              (vazio: usa o nome da Steam)
        gravar=1                  (guarda a conversa em gravacoes\)
    1. o endereco do redirecionador da EA passa a ser o do nosso servidor
    2. nessa conexao, e so nela, o jogo aceita o nosso certificado
    3. o codigo de login da conta EA e trocado por HP1 + chave + nome antes de sair do PC
    4. a foto de perfil dos outros vem do nosso servidor, nao da Origin
*/
#define F_ATUALIZA 0x610070u
#define F_FOTO    0x2c0730u
#define F_PEDE    0x289390u
#define CHAMADAS_ONLINE { 0x2c0453, F_PEDE }, { 0x138e3a, F_FOTO }, { 0x5fd575, F_ATUALIZA }, { 0x60f4a8, F_ATUALIZA }, { 0x64acc4, F_ATUALIZA }, { 0x64db68, F_ATUALIZA }, { 0x66ed3b, F_ATUALIZA },
static char g_serv[64], g_nome[24]; static int g_gravar; static unsigned g_chave; static volatile LONG g_trocou;
#define QUER_GRAVAR g_gravar
static int nosso(const char *h)
{
    if (!g_serv[0] || !h) return 0;
    size_t n = strnlen(h, 256), k = strlen("gosredirector.ea.com");
    return !strcmp(h, g_serv) || (n >= k && n < 256 && !_stricmp(h + n - k, "gosredirector.ea.com")) || !_stricmp(h, "qoscoordinator.gameservices.ea.com");
}
static int (WSAAPI *r_gai)(const char *, const char *, const ADDRINFOA *, ADDRINFOA **);
static int WSAAPI n_gai(const char *n, const char *s, const ADDRINFOA *h, ADDRINFOA **r)
{
    if (nosso(n) && strcmp(n, g_serv)) { lg("%s -> %s", n, g_serv); return r_gai(g_serv, s, h, r); }
    return r_gai(n, s, h, r);
}
/* estado do ProtoSSL: +28 nome do servidor, +378 "aceitar qualquer certificado" (o mesmo que o comando 'ncrt' do jogo) */
static void prepara(void *s) { unsigned char *e = s; if (e && !e[0x378] && nosso((const char *)e + 0x28)) { e[0x378] = 1; lg("certificado proprio aceito para %.60s", (const char *)e + 0x28); } }
/* devolve 0 se havia login e ele NAO foi trocado: nesse caso nada e enviado */
static int troca_login(void *s, char *b, int n)
{
    static const unsigned char tag[] = { 0x87, 0x5D, 0x28, 0x01 };                       /* AUTH, texto */
    if (!g_serv[0] || n < 32 || strcmp((const char *)s + 0x28, g_serv)) return 1;
    for (int o = 0; o + 16 <= n;) {
        const unsigned char *c = (const unsigned char *)b + o; int k = c[0] << 24 | c[1] << 16 | c[2] << 8 | c[3], m = c[4] << 8 | c[5], fim = o + 16 + m + k;
        if (k < 0 || k > 65536) return 1;
        int login = c[6] == 0 && c[7] == 1 && c[8] == 0 && c[9] == 10 && c[13] == 0, feito = 0;
        if (fim > n) return !login;
        if (login)
            for (int i = o + 16 + m; i + 6 < fim; i++) if (!memcmp(b + i, tag, 4)) {
                unsigned char *q = (unsigned char *)b + i + 4; int t = q[0] & 0x3F; if (q[0] & 0x80) { t |= (q[1] & 0x7F) << 6; if (q[1] & 0x80) return 0; q++; } q++;
                if (t < 14 || (char *)q + t > b + fim) { lg("codigo de login curto demais (%d)", t); return 0; }
                char v[64]; int w = snprintf(v, sizeof(v), "HP1%08x%s", g_chave, g_nome); if (w > t - 1) w = t - 1;
                memset(q, ' ', t - 1); memcpy(q, v, w); if (!InterlockedExchange(&g_trocou, 1)) lg("login como %s (o codigo da EA nao sai do PC)", g_nome); feito = 1; break;
            }
        if (login && !feito) { lg("login sem o campo esperado: nada enviado"); return 0; }
        o = fim;
    }
    return 1;
}
/* Foto de um jogador: (estado, numero dele, onde guardar, espaco, tamanho 0 a 2). Uma linha separada baixa e avisa pelo estado:
   +0 numero, +8 onde, +10 acabou, +11 deu erro, +14 espaco e depois o tamanho lido. Cada estado tem uma busca de cada vez. */
typedef struct { unsigned char *e; uint64_t id; char *b; uint32_t cap, tam; LONG vez; volatile LONG *atual; } Foto;
static struct { unsigned char *e; volatile LONG vez; } g_est[8]; static SRWLOCK g_test = SRWLOCK_INIT;   /* o menu e a sala usam estados diferentes */
static volatile LONG *vez_de(unsigned char *e)
{
    int i; AcquireSRWLockExclusive(&g_test); for (i = 0; i < 7 && g_est[i].e && g_est[i].e != e; i++) { }
    g_est[i].e = e; ReleaseSRWLockExclusive(&g_test); return &g_est[i].vez;
}
static int baixa(const Foto *f)
{
    int n = -1, t = 0, r; DWORD ms = 5000; char *p, c[256]; struct sockaddr_in a; memset(&a, 0, sizeof(a)); a.sin_family = AF_INET; a.sin_port = htons(42231); inet_pton(AF_INET, g_serv, &a.sin_addr);
    char *q = malloc(f->cap + 2048u); SOCKET s = q ? socket(AF_INET, SOCK_STREAM, IPPROTO_TCP) : INVALID_SOCKET; if (s == INVALID_SOCKET) { free(q); return -1; }
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&ms, sizeof(ms)); setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&ms, sizeof(ms));
    int k = snprintf(c, sizeof(c), "GET /foto/%c/%llu HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n", f->tam == 2 ? 'l' : f->tam == 1 ? 'm' : 's', (unsigned long long)f->id, g_serv);
    if (!connect(s, (struct sockaddr *)&a, sizeof(a)) && send(s, c, k, 0) == k)
        while (t < (int)f->cap + 2000 && (r = recv(s, q + t, (int)f->cap + 2000 - t, 0)) > 0) {
            t += r; q[t] = 0;
            if (!(p = strstr(q, "\r\n\r\n"))) continue;
            char *l = strstr(q, "Content-Length: "); int h = (int)(p + 4 - q), d = l && l < p ? atoi(l + 16) : 0;
            if (strncmp(q, "HTTP/1.1 200", 12) || d <= 0 || d > (int)f->cap) break;
            if (t - h >= d) { if (f->vez == *f->atual) { memcpy(f->b, q + h, d); n = d; } break; }
        }
    closesocket(s); free(q); return n;
}
static DWORD WINAPI busca(void *x)
{
    Foto *f = x; int n = baixa(f); static LONG v; if (InterlockedIncrement(&v) <= 30) lg("foto de %llu: %d bytes", (unsigned long long)f->id, n);
    if (f->vez == *f->atual) { if (n > 0) *(volatile uint32_t *)(f->e + 0x14) = (uint32_t)n; MemoryBarrier(); *(volatile uint16_t *)(f->e + 0x10) = n > 0 ? 1 : 0x101; }
    free(f); return 0;
}
static void n_foto(unsigned char *e, uint64_t id, void *b, uint32_t cap, uint32_t tam)
{
    if (!g_serv[0]) { ((void (*)(void *, uint64_t, void *, uint32_t, uint32_t))(g_base + F_FOTO))(e, id, b, cap, tam); return; }
    *(volatile uint16_t *)(e + 0x10) = 0; *(uint64_t *)e = id; *(void **)(e + 8) = b; *(uint32_t *)(e + 0x14) = cap;
    Foto *f = malloc(sizeof(*f)); HANDLE h = NULL;
    if (f && b) { volatile LONG *v = vez_de(e); *f = (Foto){ e, id, b, cap, tam, InterlockedIncrement(v), v }; h = CreateThread(NULL, 0, busca, f, 0, NULL); }
    if (h) CloseHandle(h); else { free(f); *(volatile uint16_t *)(e + 0x10) = 0x101; }
}
/* Foto de quem esta na sala: (gerente, tipo, numero). +380 etapa (1 = livre, 2 = buscando, 4 = pronta), +388 numero, +390 tipo, +a10 onde guardar, +a38 estado. */
static unsigned char n_pede(unsigned char *g, int tipo, uint64_t id)
{
    if (!g_serv[0]) return ((unsigned char (*)(void *, int, uint64_t))(g_base + F_PEDE))(g, tipo, id);
    volatile int *etapa = (volatile int *)(g + 0x380); if (*etapa != 1) return 0;
    if (!id) { *etapa = 4; return 1; }
    n_foto(g + 0xa38, id, *(void **)(g + 0xa10), 0x100000, 1); *(uint64_t *)(g + 0x388) = id; *(int *)(g + 0x390) = tipo; *etapa = 2; return 1;
}
/* O jogo pula a foto de quem joga em outra plataforma (cmp eax,edi / jne). Sem o desvio, todos passam. */
static int libera_fotos(void)
{
    static const unsigned char antes[8] = { 0x3b, 0xc7, 0x0f, 0x85, 0x8e, 0x00, 0x00, 0x00 }, depois[6] = { 0x66, 0x0f, 0x1f, 0x44, 0x00, 0x00 };
    unsigned char *p = g_base + 0x2bff3b; DWORD v;
    if (!g_serv[0] || memcmp(p, antes, 8) || !VirtualProtect(p, 8, PAGE_EXECUTE_READWRITE, &v)) return 0;
    memcpy(p + 2, depois, 6); VirtualProtect(p, 8, v, &v); FlushInstructionCache(GetCurrentProcess(), p, 8); return 1;
}
#define ANTES_DE_ENVIAR(s, b, n) if (!troca_login(s, (char *)(b), n)) return -1
static int LIGA_ONLINE(void)
{
    wchar_t p[MAX_PATH + 32], w[64]; char *q; swprintf(p, MAX_PATH + 32, L"%lsHP-Online.ini", g_pasta);
    GetPrivateProfileStringW(L"online", L"servidor", L"", w, 64, p); WideCharToMultiByte(CP_ACP, 0, w, -1, g_serv, sizeof(g_serv), NULL, NULL); 
    IN_ADDR ip; if (g_serv[0] && inet_pton(AF_INET, g_serv, &ip) != 1) { lg("servidor invalido no HP-Online.ini: escreva so o IP"); g_serv[0] = 0; }
    g_gravar = GetPrivateProfileIntW(L"online", L"gravar", 0, p); GetPrivateProfileStringW(L"online", L"nome", L"", w, 24, p);
    if (!w[0]) { DWORD t = sizeof(w); if (RegGetValueW(HKEY_CURRENT_USER, L"Software\\Valve\\Steam", L"LastGameNameUsed", RRF_RT_REG_SZ, NULL, w, &t)) wcscpy(w, L"Jogador"); }
    w[20] = 0; WideCharToMultiByte(CP_UTF8, 0, w, -1, g_nome, sizeof(g_nome), NULL, NULL); g_nome[23] = 0;
    for (q = g_nome; *q; q++) if (!((*q >= '0' && *q <= '9') || ((*q | 32) >= 'a' && (*q | 32) <= 'z') || strchr("_-. ", *q))) *q = '_';
    GetPrivateProfileStringW(L"online", L"chave", L"", w, 16, p); g_chave = (unsigned)wcstoul(w, NULL, 16);
    if (!g_chave && g_serv[0]) { LARGE_INTEGER c; QueryPerformanceCounter(&c); BCryptGenRandom(NULL, (PUCHAR)&g_chave, 4, BCRYPT_USE_SYSTEM_PREFERRED_RNG); if (!g_chave) g_chave = (unsigned)c.QuadPart | 1; swprintf(w, 16, L"%08x", g_chave); WritePrivateProfileStringW(L"online", L"chave", w, p); }
    lg("servidor %s ; nome %s ; gravar %d", g_serv[0] ? g_serv : "OFICIAL (nada muda)", g_nome, g_gravar);
    if (g_serv[0] && !desviar("getaddrinfo", (void *)n_gai, (void **)&r_gai)) { lg("nao consegui desviar os nomes"); g_serv[0] = 0; }
    return 0;
}
