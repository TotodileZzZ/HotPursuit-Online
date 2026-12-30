/* GERADO por tools/trocas.py - nao editar. Enderecos a partir do comeco de cada modulo. */
#include "../../base/base.h"

static const Troca T0[] = {   /* eboot.bin */
    { 0xa18be0, 0x443bca, (void *)http_cabecalho, &r_http_cabecalho },   /* sceHttpAddRequestHeader */
    { 0xa18bf0, 0x443bc2, (void *)http_conexao, &r_http_conexao },   /* sceHttpCreateConnectionWithURL */
    { 0xa18c10, 0x443bb2, (void *)http_pedido, &r_http_pedido },   /* sceHttpCreateRequestWithURL2 */
    { 0xa19010, 0x4439b2, (void *)rede_resultado, 0 },   /* sceNetCtlGetResult */
    { 0xa19020, 0x4439aa, (void *)rede_estado, 0 },   /* sceNetCtlGetState */
    { 0xa17b80, 0x4443fa, (void *)psn_ok, 0 },   /* sceNpAbortRequest */
    { 0xa18af0, 0x443c42, (void *)psn_ok, 0 },   /* sceNpAuthAbortRequest */
    { 0xa18b00, 0x443c3a, (void *)psn_criar, 0 },   /* sceNpAuthCreateAsyncRequest */
    { 0xa18b10, 0x443c32, (void *)psn_ok, 0 },   /* sceNpAuthDeleteRequest */
    { 0xa18b20, 0x443c2a, (void *)psn_auth_code, 0 },   /* sceNpAuthGetAuthorizationCodeA */
    { 0xa18b30, 0x443c22, (void *)psn_pronto, 0 },   /* sceNpAuthPollAsync */
    { 0xa18b40, 0x443c1a, (void *)psn_check_cb, &r_check_cb },   /* sceNpCheckCallback */
    { 0xa17b90, 0x4443f2, (void *)psn_ok, 0 },   /* sceNpCheckNpAvailabilityA */
    { 0xa17ba0, 0x4443ea, (void *)psn_plus, &r_plus },   /* sceNpCheckPlus */
    { 0xa17c00, 0x4443ba, (void *)psn_criar, 0 },   /* sceNpCreateAsyncRequest */
    { 0xa17c10, 0x4443b2, (void *)psn_criar, 0 },   /* sceNpCreateRequest */
    { 0xa17c20, 0x4443aa, (void *)psn_ok, 0 },   /* sceNpDeleteRequest */
    { 0xa18b50, 0x443c12, (void *)psn_pais, 0 },   /* sceNpGetAccountCountryA */
    { 0xa17c30, 0x4443a2, (void *)psn_account_a, 0 },   /* sceNpGetAccountIdA */
    { 0xa18b60, 0x443c0a, (void *)psn_np_id, 0 },   /* sceNpGetNpId */
    { 0xa18b70, 0x443c02, (void *)psn_online_id, 0 },   /* sceNpGetOnlineId */
    { 0xa17c40, 0x44439a, (void *)psn_parental, 0 },   /* sceNpGetParentalControlInfoA */
    { 0xa18b80, 0x443bfa, (void *)psn_get_state, 0 },   /* sceNpGetState */
    { 0xa17c50, 0x444392, (void *)psn_ok, 0 },   /* sceNpNotifyPlusFeature */
    { 0xa17c60, 0x44438a, (void *)psn_poll, &r_poll },   /* sceNpPollAsync */
    { 0xa18b90, 0x443bf2, (void *)psn_reg_cb_a, 0 },   /* sceNpRegisterStateCallbackA */
    { 0xa17ef0, 0x444242, (void *)psn_ok, 0 },   /* sceNpSetContentRestriction */
    { 0xa18ba0, 0x443bea, (void *)psn_ok, 0 },   /* sceNpUnregisterStateCallbackA */
    { 0xa17d00, 0x44433a, 0, &r_usuario_inicial },   /* sceUserServiceGetInitialUser */
    { 0xa19380, 0x4437fa, 0, &r_usuario_nome },   /* sceUserServiceGetUserName */
};

Alvo ALVOS[] = {
    { "eboot.bin", T0, (int)(sizeof(T0) / sizeof(T0[0])), 0 },
};
const int N_ALVOS = (int)(sizeof(ALVOS) / sizeof(ALVOS[0]));
