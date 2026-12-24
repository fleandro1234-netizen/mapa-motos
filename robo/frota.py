"""Uma vez por ano, a mao: a frota por estado, da planilha da Senatran.

    python3 -m robo.frota dados/bruto-senatran/frota-2026-10.xlsx 2026-10
"""
import collections
import json
import sys
from pathlib import Path

from robo.lugares import UFS
from robo.planilha import ler


def main(caminho, mes):
    soma = collections.Counter()
    for d in ler(caminho, {'UF', 'MUNICIPIO', 'TOTAL'}, 'MUNICIPIO'):
        if d['TOTAL'].isdigit():
            soma[d['UF']] += int(d['TOTAL'])
    nomes = dict(sorted(UFS.values()))
    veiculos = {uf: soma[uf] for uf in nomes}
    assert all(veiculos.values()), veiculos
    Path(__file__).with_name('frota.json').write_text(json.dumps({'mes': mes, 'veiculos': veiculos, 'nomes': nomes}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(sum(veiculos.values()), {uf for uf in soma if uf not in nomes})


if __name__ == '__main__':
    main(*sys.argv[1:])
