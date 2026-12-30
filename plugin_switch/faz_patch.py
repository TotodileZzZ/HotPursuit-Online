#!/usr/bin/env python3
"""Patch do Hot Pursuit Remastered de Switch (1.0.3) para o nosso servidor: faz_patch.py [main] [pasta de saida]
Cria o arquivo IPS que o Atmosphere aplica na memoria ao abrir o jogo. Nada do jogo instalado e alterado, e o arquivo
nao leva nenhum trecho do jogo. Com o "main" (ExeFS) na linha de comando, confere os bytes antes.
  1. o jogo aceita o certificado do servidor (o mesmo efeito do comando 'ncrt' do proprio jogo)
  2. o login da EA vai para a porta 42231 do servidor. O nome termina em ea.com: quem diz o IP e o arquivo hosts do Atmosphere"""
import os, struct, sys
ID = "799D1061182C1302E08E706B84CE76E55B4EC396"
b = lambda de, para: struct.pack("<I", 0x14000000 | (para - de >> 2) & 0x3FFFFFF)
P = [(0x6CD668, bytes.fromhex("68e50035"), b(0x6CD668, 0x6CF314)),                      # cbnz w8 -> b
     (0x9EA285, b"https://accounts.ea.com\0", b"http://hps.ea.com:42231\0")]
def main():
    if len(sys.argv) > 1:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools")); import nso
        m, _, i = nso.abre(sys.argv[1]); assert i == ID, "outra versao do jogo: " + i
        for o, antes, _ in P: assert m[o:o + len(antes)] == antes, "%x: esperava %s, tem %s" % (o, antes.hex(), m[o:o + len(antes)].hex())
        print("bytes do jogo conferem")
    pasta = sys.argv[2] if len(sys.argv) > 2 else "."; os.makedirs(pasta, exist_ok=True); arq = os.path.join(pasta, ID + ".ips")
    d = b"IPS32"
    for o, a, n in P: assert len(a) == len(n); d += struct.pack(">IH", o + 0x100, len(n)) + n      # +0x100 = cabecalho do NSO
    open(arq, "wb").write(d + b"EEOF"); print(arq, len(d) + 4, "bytes")
if __name__ == "__main__": main()
