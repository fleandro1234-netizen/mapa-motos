"""Pergunta ao OSV (banco publico de falhas) se a biblioteca do mapa tem falha conhecida. So vai o nome e a versao dela.

    python3 -m robo.biblioteca      sai 1 se houver falha conhecida
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / 'site/mapa/maplibre-gl.mjs'


def versao():
    return re.search(r'maplibre-gl-js/blob/v([\d.]+)/', ARQUIVO.read_text(encoding='utf-8')[:400]).group(1)


def falhas(resposta):
    return [v['id'] for v in resposta.get('vulns', [])]


def main():
    pergunta = json.dumps({'version': versao(), 'package': {'name': 'maplibre-gl', 'ecosystem': 'npm'}}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request('https://api.osv.dev/v1/query', pergunta, {'Content-Type': 'application/json'}), timeout=30) as r:
            achadas = falhas(json.load(r))
    except (OSError, ValueError) as erro:  # sem resposta nao e falha da biblioteca: avisa e tenta de novo na outra semana
        print(f'::warning::Não consegui consultar o OSV sobre a biblioteca do mapa: {erro}')
        return 0
    print(f'maplibre-gl {versao()}: ' + (f'TROCAR A VERSÃO, falha conhecida: {", ".join(achadas)}' if achadas else 'sem falha conhecida'))
    return 1 if achadas else 0


if __name__ == '__main__':
    sys.exit(main())
