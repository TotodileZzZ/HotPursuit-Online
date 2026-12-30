#!/usr/bin/env bash
# compila out/HP-Online.asi (LLVM + bibliotecas do Visual Studio)
set -e
R="$(cd "$(dirname "$0")/.." && (pwd -W 2>/dev/null || pwd))"; CC="${CC:-/c/Program Files/LLVM/bin/clang.exe}"; mkdir -p "$R/out"
"$CC" --target=x86_64-pc-windows-msvc -O2 -Wall -D_CRT_SECURE_NO_WARNINGS -D_WINSOCK_DEPRECATED_NO_WARNINGS -Xclang --dependent-lib=libcmt \
  -DONLINE -shared -o "$R/out/HP-Online.asi" "$R/plugin_pc/grava.c" -lws2_32 -ladvapi32 -lbcrypt
ls -la "$R/out/HP-Online.asi"
