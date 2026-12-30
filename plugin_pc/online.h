/*
    Desvio para o nosso servidor. HP-Online.ini, na pasta do .asi:
        servidor=192.168.0.10      (vazio ou com # na frente: joga no oficial, sem mudar nada)
        nome=SeuNome              (vazio: usa o nome da Steam)
        gravar=1                  (guarda a conversa em gravacoes\)
    1. o endereco do redirecionador da EA passa a ser o do nosso servidor
    2. nessa conexao, e so nela, o jogo aceita o nosso certificado
    3. o codigo de login da conta EA e trocado por HP1 + chave + nome antes de sair do PC
*/
#define F_ATUALIZA 0x610070u
#define CHAMADAS_ONLINE { 0x5fd575, F_ATUALIZA }, { 0x60f4a8, F_ATUALIZA }, { 0x64acc4, F_ATUALIZA }, { 0x64db68, F_ATUALIZA }, { 0x66ed3b, F_ATUALIZA },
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
