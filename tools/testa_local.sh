#!/usr/bin/env bash
# sobe o servidor em portas de teste, com banco novo, e roda os jogadores de mentira
cd "$(dirname "$0")/.."; D=$(mktemp -d)
mkdir -p build; python -X utf8 servidor/hp_server.py --ip 127.0.0.1 --porta 20142 --porta-redir 22230 --porta-web 22231 --porta-qos 20010 --dados "$D" > build/teste_srv.log 2>&1 & P=$!
sleep 3; python -X utf8 servidor/teste.py 127.0.0.1 20142 22230 2>&1 | tail -26; kill $P; echo ----; grep -nE "Traceback|Error|falhou|DESCONHECIDO" build/teste_srv.log || echo "servidor sem erros"
