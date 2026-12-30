#!/usr/bin/env bash
# Compila o plugin de um jogo: build.sh <pasta em jogos/>   ->  out/<pasta>.prx
# HP_DEPS = pasta que tem deps/oo (OpenOrbis), deps/oo-src e deps/GoldHEN_Plugins_SDK
set -e
RB4="${HP_DEPS:?aponte HP_DEPS para a pasta que tem deps}"
ROOT="$(cd "$(dirname "$0")/.." && (pwd -W 2>/dev/null || pwd))"
J="$1"; [ -f "$ROOT/jogos/$J/jogo.c" ] || { echo "uso: build.sh <jogo>; existem: $(ls "$ROOT/jogos")"; exit 1; }
[ -f "$ROOT/jogos/$J/trocas.h" ] || { echo "falta jogos/$J/trocas.h: rode tools/trocas.py antes"; exit 1; }
TC="$RB4/deps/oo/OpenOrbis/PS4Toolchain"; SDK="$RB4/deps/GoldHEN_Plugins_SDK"; LLVM="/c/Program Files/LLVM/bin"
CC="$LLVM/clang.exe"; LD="$LLVM/ld.lld.exe"
B="--target=x86_64-pc-freebsd12-elf -fPIC -funwind-tables -c -isysroot $TC -isystem $RB4/deps/oo-src/include -isystem $TC/include"
O="$ROOT/build/$J"; mkdir -p "$O/inc/GoldHEN" "$ROOT/out"; rm -f "$O"/*.o; cp -r "$SDK/include/." "$O/inc/GoldHEN/"
"$CC" $B -I"$SDK/include" -o "$O/crtprx.o" "$SDK/crt/crtprx.c"
for f in "$ROOT"/base/*.c "$ROOT/jogos/$J"/*.c; do
  "$CC" $B -Wall -Wextra -D__USE_KLOG__ -D__FINAL__=1 -DPLUGIN_JOGO="\"$J\"" -I"$O/inc" -I"$SDK/include" -I"$ROOT/base" -O2 -fno-builtin-bcmp -o "$O/$(basename "${f%.c}").o" "$f" 2>"$O/avisos.txt" || { cat "$O/avisos.txt"; exit 1; }
  grep -E "(base|jogos)/.*warning" "$O/avisos.txt" || true
done
"$LD" "$O"/*.o -o "$O/plugin.elf" -m elf_x86_64 -pie --script "$TC/link.x" -e _init --eh-frame-hdr -L"$TC/lib" -lkernel -lSceLibcInternal -lSceSysmodule
OO_PS4_TOOLCHAIN="$TC" "$TC/bin/windows/create-fself.exe" -in="$O/plugin.elf" -out="$O/plugin.oelf" --lib="$ROOT/out/$J.prx" --paid 0x3800000000000011
ls -la "$ROOT/out/$J.prx"
