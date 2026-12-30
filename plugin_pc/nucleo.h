/* nucleo do gravador: fila em memoria, sem depender do console (testado tambem no Linux por teste.c) */
#pragma once
#include <stdint.h>
#include <string.h>
#include <stdbool.h>
enum { R_INICIO = 1, R_CONECTA, R_ENVIA, R_RECEBE, R_HTTP_URL, R_HTTP_ENVIA, R_HTTP_RECEBE, R_NAVEGADOR, R_PSN_CODIGO, R_UDP_ENVIA, R_UDP_RECEBE, R_PERDIDOS };
typedef struct { uint32_t marca, tipo, tam, original; uint64_t quando, quem; uint8_t extra[16]; } Reg;   /* 48 bytes + tam */
#define MARCA 0x31475048u            /* "HPG1" */
#define TAM_FILA (512u << 10)   /* sai a cada 0,1 s */
static uint8_t fila[2][TAM_FILA]; static uint32_t usado[2]; static int atual; static uint32_t perdidos; static volatile int trava;
void dormir_us(unsigned); uint64_t agora_us(void);
static void pega(void) { while (__sync_lock_test_and_set(&trava, 1)) dormir_us(30); }
static void solta(void) { __sync_lock_release(&trava); }

static bool igual(const uint8_t *a, const char *b, uint32_t n) { return memcmp(a, b, n) == 0; }
/* apaga senhas antes de guardar: campo PASS do Blaze, e password em formulario ou JSON */
static void tapar(uint8_t *p, uint32_t n)
{
    for (uint32_t i = 0; i + 5 < n; i++) {
        if (p[i] == 0xC2 && p[i + 1] == 0x1C && p[i + 2] == 0xF3 && p[i + 3] == 1) {      /* tag PASS, tipo texto */
            uint32_t k = i + 4, t = p[k] & 0x3f, s = 6;
            while ((p[k] & 0x80) && k + 1 < n && s < 27) { k++; t |= (uint32_t)(p[k] & 0x7f) << s; s += 7; }
            for (k++; t && k < n; k++, t--) p[k] = '*';
        }
        if ((p[i] | 32) != 'p') continue;
        uint32_t k = 0;
        if (n - i > 9 && (igual(p + i, "password", 8) || igual(p + i, "Password", 8))) k = i + 8;
        else if (n - i > 7 && igual(p + i, "passwd", 6)) k = i + 6;
        if (!k) continue;
        if (p[k] == '=') for (k++; k < n && p[k] != '&' && p[k] > ' '; k++) p[k] = '*';
        else if (p[k] == '"') {
            for (k++; k < n && (p[k] == ' ' || p[k] == ':'); k++) ;
            if (k < n && p[k] == '"') for (k++; k < n && p[k] != '"'; k++) { bool esc = p[k] == '\\' && k + 1 < n; p[k] = '*'; if (esc) p[++k] = '*'; }
        }
    }
}
static void grava(uint32_t tipo, uint64_t quem, const void *dados, uint32_t n, uint32_t max, const void *extra, uint32_t ne)
{
    uint32_t g = n < max ? n : max;
    pega();
    if (usado[atual] + sizeof(Reg) + g > TAM_FILA) { perdidos++; solta(); return; }
    uint8_t *d = fila[atual] + usado[atual];
    Reg r; memset(&r, 0, sizeof(r)); r.marca = MARCA; r.tipo = tipo; r.tam = g; r.original = n; r.quando = agora_us(); r.quem = quem;
    if (extra) memcpy(r.extra, extra, ne < 16 ? ne : 16);
    memcpy(d, &r, sizeof(r)); if (g) memcpy(d + sizeof(r), dados, g);
    if (tipo != R_UDP_ENVIA && tipo != R_UDP_RECEBE) tapar(d + sizeof(r), g);
    usado[atual] += sizeof(r) + g;
    solta();
}
/* chamado por uma thread so: troca as filas e entrega a cheia */
static uint32_t despeja(void (*sai)(const void *, uint32_t))
{
    pega(); int c = atual; uint32_t n = usado[c], p = perdidos; atual ^= 1; usado[atual] = 0; perdidos = 0; solta();
    if (n) sai(fila[c], n);
    if (p) { Reg r; memset(&r, 0, sizeof(r)); r.marca = MARCA; r.tipo = R_PERDIDOS; r.original = p; sai(&r, sizeof(r)); }
    return n;
}
/* desvio no inicio de uma funcao: copia os n primeiros bytes (instrucoes inteiras) e segue */
static void salto(uint8_t *s, const void *para) { static const uint8_t j[6] = { 0xff, 0x25, 0, 0, 0, 0 }; memcpy(s, j, 6); memcpy(s + 6, &para, 8); }
static void *ponte(uint8_t *livre, uint8_t *f, uint32_t n) { memcpy(livre, f, n); salto(livre + n, f + n); return livre; }
