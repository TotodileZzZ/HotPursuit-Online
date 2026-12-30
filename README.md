# HotPursuit-Online: online próprio do Need for Speed Hot Pursuit Remastered no PC, PS4 e PS5

Servidor e plugins para jogar o online do *Need for Speed Hot Pursuit Remastered* entre amigos, sem depender dos servidores da EA,
com o **crossplay entre PC, PS4 e PS5** do jogo original. No PS5 roda a versão de PS4, sem PSN.

> Projeto pessoal, para cópias próprias do jogo e consoles com jailbreak. Não inclui nenhum arquivo do jogo.

## Situação (30/12/2026)

| | PC (Steam) | PS4 (GoldHEN) | PS5 (nexHEN, sem PSN) |
|---|---|---|---|
| Entra no online | ✅ | ✅ | ✅ |
| Cria sala e o outro entra | ✅ | ✅ | ✅ |
| Entra na sala do outro | ✅ | ✅ | ✅ |
| Corrida inteira, os três juntos | ✅ | ✅ | ✅ |
| Dono sai da sala e outro assume | ✅ | ✅ | ✅ |

**Falta testar:** mais de 3 jogadores e pela internet com VPN (ZeroTier).
**Ainda não tem:** ícone de perfil dos outros jogadores, lista de amigos, comparação de tempos do Autolog e fotos. O nível de policial e de corredor vem do save de cada um.

**Versões:** PC Steam (build 10351285) e CUSA23264 com a atualização **1.03**. Em outra versão os plugins não mudam nada.

Os plugins prontos estão na [release](https://github.com/TotodileZzZ/HotPursuit-Online/releases), em dois zips: um do PC e um dos consoles.

## 1. Servidor (Windows ou Linux)
Python 3.10 ou mais novo, sem instalar pacotes, e o `openssl` (no Windows, o que vem com o Git serve).
```
python -X utf8 servidor/hp_server.py --ip IP_DO_SERVIDOR
```
Na primeira vez ele cria o próprio certificado e o banco de contas em `servidor/dados`. Com `--detalhe`, mostra cada pedido dos jogos.

| Porta | Para quê |
|---|---|
| TCP 42230 | encontrar o servidor (PC) |
| TCP 42231 | encontrar o servidor e login (consoles) |
| TCP 10142 | login, menus, salas e procura |
| TCP 10010 | teste de conexão: recusa na hora, senão o console espera 30 s para criar sala |
| UDP 21002 a 21101 | repasse entre jogadores (ver abaixo) |

Para ligar sozinho no Linux, use `servidor/servico/hotpursuit.service` como serviço do usuário (troque `IP_DO_SERVIDOR`).

O servidor só junta os jogadores: a corrida vai **direto** de um para o outro, por UDP **3659**. O repasse existe no servidor e passa
no teste local, mas nos testes com os jogos de verdade ele não foi usado.

## 2. PS4 e PS5
1. Ponha o `NFSHP-Online.prx` (do zip dos consoles) em `/data/GoldHEN/plugins/`.
2. Crie a pasta `/data/GoldHEN/NFSHP/` com o `server.txt` (de `config/consoles`), só com o IP do servidor.
3. Ligue o plugin para o jogo `CUSA23264`:
   - **PS4:** em `/data/GoldHEN/plugins.ini`, seção `[CUSA23264]`, a linha `/data/GoldHEN/plugins/NFSHP-Online.prx`.
   - **PS5:** em `/data/nexHEN/plugins.ini`, a mesma seção e a mesma linha com `?autoload` no fim.
4. **PS4 com PSN de verdade:** crie também um `so_dns.txt` nessa pasta. **PS5 sem PSN:** não crie.

Não precisa mudar o DNS do console. Ao abrir o jogo aparece o aviso "online proprio ligado". O nome no jogo é o do perfil do console
(ou o de um `nome.txt` na mesma pasta). O que o plugin fez fica em `/data/GoldHEN/NFSHP/plugin.log`.

## 3. PC
1. Baixe o [Ultimate ASI Loader](https://github.com/ThirteenAG/Ultimate-ASI-Loader) de **64 bits** e ponha na pasta do jogo como
   **`dinput8.dll`**.
2. Ponha também a pasta `scripts` do zip do PC, que já tem o `HP-Online.asi`.
3. Escreva o IP do servidor e o seu nome em `scripts/HP-Online.ini`.
4. Abra o jogo pela Steam, como sempre.

Não precisa mexer no `hosts`. Para voltar ao servidor da EA, deixe `servidor=` vazio; para desfazer tudo, apague `dinput8.dll` e
`scripts`. O plugin não altera nenhum arquivo do jogo nem a proteção dele. A linha `chave=`, criada sozinha, é o que identifica a sua
conta no servidor: guarde e não passe para ninguém.

## Como funciona
- **Login:** o código de acesso da EA ou da PSN é trocado por um nome e uma chave próprios antes de sair do PC ou do console.
- **Servidor:** fala Blaze 15 (`servidor/tdf.py` lê e monta as mensagens; `servidor/modelos.json` tem as respostas padrão).
- **PC com console:** os jogos cifram a conversa direta com uma chave feita do código da sala e do código do jogador. Todos da mesma
  sala recebem o mesmo código de jogador; sem isso, cada lado monta uma chave diferente e ninguém se vê.
- **Dono que sai:** o servidor passa o cargo de anfitrião e o de administrador, e só encerra a troca depois que o novo dono confirma.

## Compilar
- **Consoles:** `HP_DEPS=pasta bash plugin_consoles/tools/build.sh hp` (OpenOrbis, SDK de plugins do GoldHEN e LLVM). Sai em
  `plugin_consoles/out/hp.prx`; no console ele se chama `NFSHP-Online.prx`.
- **PC:** `bash plugin_pc/build.sh` (LLVM e as bibliotecas do Visual Studio). Sai em `out/HP-Online.asi`.
- **Teste do servidor:** `bash tools/testa_local.sh`, com jogadores de mentira.

## Se der problema
| O que aparece | Causa provável |
|---|---|
| "Não pode se conectar" ao criar sala no console logo depois de entrar | porta 10010 bloqueada no firewall |
| Um não vê o outro na sala | firewall bloqueando UDP 3659 |
| O aviso do plugin não aparece no console | plugin desligado, ou jogo sem a atualização 1.03 |
| PC entra no servidor da EA | `servidor=` vazio, ou veja `scripts/HP-Online.log` |

Com `gravar=1`, o PC guarda a conversa do jogo em `scripts/gravacoes`. **Não publique essas gravações:** elas têm dados da sua conta.

## Créditos
- OpenOrbis, GoldHEN Plugins SDK e Ultimate ASI Loader.
- Servidor e plugins: TotodileZ.
