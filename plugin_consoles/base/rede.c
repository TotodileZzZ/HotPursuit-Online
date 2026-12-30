/*
    rede.c - leva os enderecos da empresa para o nosso servidor, sem mexer no DNS do console

    rede_texto_ip  jogos da EA (DirtySDK). Substitui SocketInTextGetAddr: antes de perguntar ao
                   DNS o jogo ve se o nome "ja e um IP"; respondemos que sim, com o nosso.
                   TESTADO no Rivals (PS4 e PS5).
    rede_resolver  jogos que chamam sceNetResolverStartNtoa e ESPERAM a resposta. NAO TESTADO.
                   Em jogo da EA trava: la a resposta e aguardada por outro caminho.
*/
#include <string.h>
#include "base.h"

Desvio r_resolver;

bool dominio_nosso(const char *t)
{
    size_t n = 0;
    while (t[n] && t[n] != ':' && t[n] != '/' && n < 255) n++;
    for (int d = 0; JOGO.dominios && JOGO.dominios[d]; d++) {
        const char *s = JOGO.dominios[d]; size_t k = strlen(s), i = 0;
        if (n < k) continue;
        for (; i < k; i++) { char c = t[n - k + i]; if (c >= 'A' && c <= 'Z') c += 32; if (c != s[i]) break; }
        if (i == k) return true;
    }
    return false;
}
uint32_t rede_texto_ip(const char *t)
{
    if (t && dominio_nosso(t)) { VEZES(200, "%.120s -> servidor", t); return g_servidor_ip; }
    uint8_t sa[32]; memset(sa, 0, sizeof(sa));
    int (*f)(uint8_t *, const char *) = (int (*)(uint8_t *, const char *))(g_eboot + JOGO.dirtysdk_texto_sock);
    if (f(sa, t) == 0) return (uint32_t)sa[4] << 24 | (uint32_t)sa[5] << 16 | (uint32_t)sa[6] << 8 | sa[7];
    if (t) VEZES(200, "%.120s -> DNS do console", t);
    return 0;
}
int rede_resolver(int32_t id, const char *nome, uint32_t *ip, int32_t tempo, int32_t vezes, int32_t flags)
{
    if (nome && ip && g_servidor_ip && dominio_nosso(nome)) {
        VEZES(200, "%.120s -> servidor", nome);
        *ip = __builtin_bswap32(g_servidor_ip);
        return 0;
    }
    if (nome) VEZES(200, "%.120s -> DNS do console", nome);
    int (*f)(int32_t, const char *, uint32_t *, int32_t, int32_t, int32_t) =
        (int (*)(int32_t, const char *, uint32_t *, int32_t, int32_t, int32_t))verdadeira(&r_resolver);
    return f ? f(id, nome, ip, tempo, vezes, flags) : -1;
}
/* "a rede esta conectada": sem PSN alguns jogos nem tentam */
int rede_estado(int32_t *st)                 { VEZES(2, "NetCtlGetState -> 3"); if (st) *st = 3; return 0; }
int rede_resultado(int32_t ev, int32_t *e)   { (void)ev; if (e) *e = 0; return 0; }
