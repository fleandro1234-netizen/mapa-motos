"""Uma vez por ano, a mao: a frota por estado e por municipio, da planilha da Senatran. Rode depois do robo.lugares.

    python3 -m robo.frota dados/bruto-senatran/frota-2026-10.xlsx 2026-10
"""
import collections
import json
import sys
from pathlib import Path

from robo.lugares import UFS
from robo.planilha import ler

MOTOS = ('CICLOMOTOR', 'MOTOCICLETA', 'MOTONETA', 'TRICICLO')


def main(caminho, mes):
    pasta = Path(__file__).parent
    por_municipio = pasta / 'frota-municipios.json'
    if not por_municipio.is_file():
        por_municipio.write_text('{"ufs": {}}', encoding='utf-8')  # o modulo abaixo o le ao carregar
    from robo.municipios import LUGARES, codigo
    soma, municipios, fora = collections.Counter(), {uf: {} for uf in LUGARES}, []
    for d in ler(caminho, {'UF', 'MUNICIPIO', 'TOTAL', *MOTOS}, 'MUNICIPIO'):
        if d['TOTAL'].isdigit():
            soma[d['UF']] += int(d['TOTAL'])
            if d['UF'] in municipios:
                c = codigo(d['UF'], d['MUNICIPIO'])
                if c:
                    municipios[d['UF']][c] = [int(d['TOTAL']), sum(int(d[m] or 0) for m in MOTOS)]
                else:
                    fora.append((d['UF'], d['MUNICIPIO'], d['TOTAL']))
    nomes = dict(sorted(UFS.values()))
    veiculos = {uf: soma[uf] for uf in nomes}
    assert all(veiculos.values()), veiculos
    (pasta / 'frota.json').write_text(json.dumps({'mes': mes, 'veiculos': veiculos, 'nomes': nomes}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    por_municipio.write_text(json.dumps({'mes': mes, 'ufs': {uf: dict(sorted(m.items())) for uf, m in municipios.items()}}, separators=(',', ':')) + '\n', encoding='utf-8')
    print(sum(veiculos.values()), 'sem par no IBGE:', fora, 'sem frota:', [(uf, LUGARES[uf][c][0]) for uf in LUGARES for c in LUGARES[uf] if c not in municipios[uf]])


if __name__ == '__main__':
    main(*sys.argv[1:])
