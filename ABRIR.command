#!/bin/zsh
# Dois cliques: abre o mapa no navegador. Feche esta janela para desligar.
cd "$(dirname "$0")" && exec python3 servir.py --abrir
