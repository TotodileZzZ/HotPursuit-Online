/* Need for Speed Hot Pursuit Remastered 1.03 (CUSA23264, EA/DirtySDK 15).
   - login e redirecionador: sceHttp (base/http.c), porta 42231 do nosso servidor
   - jogo (Blaze): ProtoSSL, funcao desviada aqui; o endereco vira o nosso e o certificado e aceito
   - foto de perfil: a funcao que a pediria a PSN devolve o endereco dela no nosso servidor */
#include <string.h>
#include <stdio.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include "trocas.h"
#define CONECTA 0x57f6c0u       /* ProtoSSLConnect(estado, seguro, nome, ip, porta) */
#define QUALQUER_CERT 0x378     /* o mesmo campo que o comando 'ncrt' do jogo grava (58621a) */
static const char *const TITULOS[]  = { "CUSA23264", 0 };
static const char *const DOMINIOS[] = { ".ea.com", 0 };

/* A funcao verdadeira: repete aqui o comeco dela (17 bytes, os mesmos conferidos em extra) e segue no jogo.
   Fica no codigo do plugin: pagina nova pedida ao sistema funciona no PS4, mas nao foi provada no PS5. */
uint64_t hp_volta __attribute__((visibility("hidden")));
__asm__(".text\n.globl hp_conecta\n.hidden hp_conecta\nhp_conecta:\n"
        "push %rbp\nmov %rsp,%rbp\npush %r15\npush %r14\npush %r13\npush %r12\npush %rbx\nsub $0x18,%rsp\n"
        "jmp *hp_volta(%rip)\n");
extern int v_conecta(uint8_t *, int, const char *, uint32_t, int) __asm__("hp_conecta") __attribute__((visibility("hidden")));
static int n_conecta(uint8_t *e, int seguro, const char *nome, uint32_t ip, int porta)
{
    bool nosso = nome && (dominio_nosso(nome) || !strcmp(nome, g_servidor));
    if (!nosso) { VEZES(20, "conexao %.80s:%d (nao mexida)", nome ? nome : "?", porta); return v_conecta(e, seguro, nome, ip, porta); }
    VEZES(40, "conexao %.80s:%d -> servidor", nome, porta);
    e[QUALQUER_CERT] = 1;
    int r = v_conecta(e, seguro, g_servidor, g_servidor_ip, porta);
    VEZES(40, "conexao aberta (%d)", r);
    e[QUALQUER_CERT] = 1;       /* o aperto de mao so acontece depois, no Update */
    return r;
}
/* Pedido da foto de um jogador: (estado, numero dele, tamanho 0 a 2). A original pergunta a PSN; aqui o estado ja sai
   pronto, com o endereco. +0 etapa (0 = parado), +4 acabou, +5 deu erro, +144 endereco (128 letras). O jogo baixa sozinho. */
#define FOTO 0x1f3170u
static void n_foto(uint8_t *e, uint64_t id, uint32_t tam)
{
    *(uint64_t *)(e + 8) = 0; *(uint32_t *)(e + 0x10) = 0; *(uint64_t *)(e + 0x18) = id; *(uint32_t *)(e + 0x20) = tam; *(uint32_t *)(e + 0x418) = 0;
    snprintf((char *)e + 0x144, 128, "http://%s:%d/foto/%c/%llu", g_servidor, 42231, tam == 2 ? 'l' : tam == 1 ? 'm' : 's', (unsigned long long)id);
    e[5] = 0; *(uint32_t *)e = 0; __sync_synchronize(); e[4] = 1;
    VEZES(30, "foto: %s", (char *)e + 0x144);
}
static void quem(char *s, size_t cap)
{
    char nome[20]; uint64_t conta = 0; int32_t u = -1; memset(nome, 0, sizeof(nome));
    int (*f)(int32_t *) = (int (*)(int32_t *))verdadeira(&r_usuario_inicial);
    if (f) f(&u);
    psn_online_id(u, nome); psn_account_a(u, &conta);
    snprintf(s, cap, "HP1%08x%.16s", (unsigned)(conta ^ conta >> 32), nome[0] ? nome : "Jogador");
}
static void extra(uint64_t b)
{
    static const uint8_t ini[17] = { 0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x18 };
    uint8_t *f = (uint8_t *)(b + CONECTA); 
    bool ok = g_servidor_ip && memcmp(f, ini, sizeof(ini)) == 0;
    if (ok) {
        hp_volta = b + CONECTA + sizeof(ini);
        __sync_synchronize();
        ok = desviar_funcao((uint64_t)f, ini, sizeof(ini), (void *)n_conecta);
    }
    lg("conexao do jogo -> servidor: %s", ok ? "OK" : "FALHOU (server.txt precisa ser um IP)");
    if (!ok) notificar("NAO redirecionado (ver plugin.log)");
    static const uint8_t ini_foto[20] = { 0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x81, 0xec, 0xa8, 0x02, 0x00, 0x00 };
    if (ok) lg("fotos de perfil -> servidor: %s", desviar_funcao(b + FOTO, ini_foto, sizeof(ini_foto), (void *)n_foto) ? "OK" : "FALHOU (o jogo segue sem elas)");
    /* o jogo pula a foto de quem esta em outra plataforma (cmp / jne): sem o desvio, todos passam */
    static const uint8_t pula[6] = { 0x0f, 0x85, 0xbf, 0xfe, 0xff, 0xff }, passa[6] = { 0x66, 0x0f, 0x1f, 0x44, 0x00, 0x00 };
    uint8_t *p = (uint8_t *)(b + 0x1f1f03u); bool livre = ok && memcmp(p, pula, 6) == 0 && gravavel(p, 6);
    if (livre) memcpy(p, passa, 6);
    if (ok) lg("fotos de outras plataformas: %s", livre ? "liberadas" : "NAO liberadas");
}
const Jogo JOGO = {
    .nome = "Hot Pursuit", .pasta = "/data/GoldHEN/NFSHP", .versao = "1.03",
    .titulos = TITULOS, .dominios = DOMINIOS,
    .psn_real_se_so_dns = true, .avisar_conectado = true,
    .http_porta = 42231, .http_quem = quem, .extra = extra,
};
