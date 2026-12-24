"""Acusa a fonte que ninguem consegue conferir ha dias. Um dia de falha e comum: site do governo as vezes nao responde ao GitHub.

    python3 -m robo.atraso       sai 1 e diz quais
"""
import datetime
import json
import sys
from pathlib import Path

from robo.brasil import automaticas

LIMITE = 10  # dias; a pagina avisa quem a abre a partir de 15


def atrasadas(raiz, hoje):
    """{fonte: ultima conferencia}, so das paradas."""
    ler = lambda nome: json.loads(Path(raiz, 'site/dados', nome).read_text(encoding='utf-8'))
    fontes = ler('fontes.json')
    datas = {'SP': ler('verificacao.json')['verificado_em'], **{uf: fontes.get(uf, 'nunca') for uf in automaticas()}}
    return {uf: d for uf, d in datas.items() if d == 'nunca' or (hoje - datetime.date.fromisoformat(d)).days > LIMITE}


def main():
    paradas = atrasadas(Path(__file__).resolve().parent.parent, datetime.date.today())
    for uf, data in paradas.items():
        print(f'{uf}: sem conferir desde {data}. O motivo esta no passo que verifica as fontes.')
    return 1 if paradas else 0


if __name__ == '__main__':
    sys.exit(main())
