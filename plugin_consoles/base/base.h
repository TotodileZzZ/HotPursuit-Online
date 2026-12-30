/*
    base.h - base comum dos plugins de online proprio (PS4 com GoldHEN, PS5 com nexHEN)

    Cada jogo tem uma pasta em jogos/<nome> com:
      jogo.c     quem e o jogo e o que ligar (struct Jogo)
      trocas.h   enderecos, GERADO por tools/trocas.py a partir dos arquivos do jogo
    O resto (log, server.txt, PSN de mentira, desvios) esta aqui e nao precisa mexer.
*/
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

/* ---- desvios ---- */
typedef struct { void **slot; void *pendente; void *ligar; } Desvio;
/* disp = distancia ate o slot, conferida antes de trocar: outra versao do jogo nao passa.
   nossa = 0: nao troca nada, so guarda onde esta a funcao (o plugin a usa por "d"). */
typedef struct { uint32_t stub; int32_t disp; void *nossa; Desvio *d; } Troca;
typedef struct { const char *modulo; const Troca *t; int n; int estado; } Alvo;   /* 0 falta, 1 feito, -1 nao bate */
void *verdadeira(const Desvio *d);            /* 0 se o jogo nao usa essa funcao */

/* ---- o jogo ---- */
typedef struct { const char *final, *velho, *novo; } TrocaTexto;   /* ver arquivos.c */
typedef struct {
    const char *nome;                 /* "NFSR": aparece nos avisos e no log */
    const char *pasta;                /* "/data/GoldHEN/NFSR" (server.txt, nome.txt, conta.txt, log) */
    const char *versao;               /* "1.03": so para o aviso de versao errada */
    const char *const *titulos;       /* TitleIds aceitos, com 0 no fim; 0 = qualquer um */
    const char *const *dominios;      /* ".ea.com", com 0 no fim: vao para o nosso servidor */
    const TrocaTexto *textos;         /* endereco dentro de arquivo do jogo; final = 0 encerra */
    bool psn_real_se_so_dns;          /* respeita so_dns.txt: PSN verdadeira, so redireciona */
    bool avisar_conectado;            /* entrega "conectado" aos callbacks (Rivals precisa; BFTG nao) */
    uint32_t dirtysdk_texto_ip;       /* jogos da EA: T_DIRTYSDK_TEXTO_IP; 0 = nao usa */
    uint32_t dirtysdk_texto_sock;     /*              T_DIRTYSDK_TEXTO_SOCK */
    uint16_t http_porta;              /* jogos que usam sceHttp (base/http.c): porta http do nosso servidor */
    void (*http_quem)(char *, size_t);/* o que mandar em hp= nos pedidos /connect/ ; pode ser 0 */
    void (*extra)(uint64_t eboot);    /* o que for so deste jogo; pode ser 0 */
} Jogo;
extern const Jogo JOGO;
extern Alvo ALVOS[];                  /* em trocas.h; o primeiro e sempre o eboot.bin */
extern const int N_ALVOS;

/* ---- utilidades ---- */
void lg(const char *fmt, ...);
/* registra so as primeiras chamadas de cada lugar */
#define VEZES(q, ...) do { static int v_; if (v_ < (q)) { v_++; lg(__VA_ARGS__); } } while (0)
void notificar(const char *texto);
bool ler_linha(const char *arquivo, char *saida, size_t cap);   /* 1a linha de <pasta>/<arquivo> */
bool existe(const char *arquivo);
bool gravavel(void *onde, size_t n);
/* troca o INICIO de uma funcao do jogo; confere os bytes antes. n >= 14 e em limite de instrucao
   se for voltar para ela; para substituir de vez basta n >= 1 (sao gravados 14 bytes). */
bool desviar_funcao(uint64_t onde, const uint8_t *orig, size_t n, void *nossa);

extern char g_servidor[64];           /* texto de server.txt */
extern uint32_t g_servidor_ip;        /* 192.168.0.10 = 0xC0A8000A; 0 se for nome */
extern bool g_so_dns;                 /* existe so_dns.txt e o jogo aceita */
extern uint64_t g_eboot;

/* ---- funcoes prontas para as tabelas (psn.c, rede.c, arquivos.c, base.c) ---- */
int psn_get_state(int32_t, int32_t *), psn_account_a(int32_t, uint64_t *), psn_account(const void *, uint64_t *);
int psn_online_id(int32_t, char *), psn_np_id(int32_t, char *), psn_user_by_account(uint64_t, int32_t *);
int psn_criar(void), psn_ok(void), psn_poll(int32_t, int32_t *), psn_pronto(int32_t, int32_t *), psn_plus(int32_t, const void *, uint8_t *);
int psn_pais(int32_t, char *);
int psn_parental(int32_t, const void *, int8_t *, uint8_t *), psn_reg_cb(void *, void *), psn_reg_cb_a(void *, void *), psn_check_cb(void);
int psn_auth_code(int32_t, const void *, char *, int32_t *), psn_id_token(int32_t, const void *, char *);
int rede_estado(int32_t *), rede_resultado(int32_t, int32_t *);
int rede_resolver(int32_t, const char *, uint32_t *, int32_t, int32_t, int32_t);
int arq_open(const char *, int, int), arq_kopen(const char *, int, uint16_t);
int mod_carregar(const char *, size_t, const void *, uint32_t, void *, void *);
int http_conexao(int, const char *, uint8_t), http_pedido(int, const char *, const char *, uint64_t), http_cabecalho(int, const char *, const char *, uint32_t);
int http_trocar(const char *, char *, size_t); bool http_segredo(const char *, size_t);
extern Desvio r_http_conexao, r_http_pedido, r_http_cabecalho;
extern Desvio r_check_cb, r_resolver, r_usuario_inicial, r_usuario_nome, r_plus, r_poll;
uint32_t rede_texto_ip(const char *);
bool dominio_nosso(const char *nome);
int  arq_copiar(const TrocaTexto *t, const char *servidor, long (*le)(void *, void *, size_t), void *cl,
                long (*grava)(void *, const void *, size_t), void *cg, char *buf, size_t cap);
