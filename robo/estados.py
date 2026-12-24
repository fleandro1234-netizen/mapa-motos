"""Os estados que publicam as motos separadas dos carros: BA, ES, MG, MT e RR.

Cada leitor entrega Caso, ja sem numero de boletim, placa, rua ou bairro. O lugar e o municipio, marcado no centro dele.
"""
import collections
import csv
import json
import re
from pathlib import Path
from typing import NamedTuple

from robo.gerar import PERIODOS, TIPOS, _chave_cidade, _modelos, texto, ultimo_mes_cheio
from robo.motos import cilindrada, faixa, sem_acento
from robo.planilha import ler

FAIXAS = ['sem', 'ate300', '301a400', 'media', 'alta']
DESDE = {'BA': 2022, 'ES': 2023, 'MG': 2024, 'MT': 2024, 'RR': 2019}
MOTOS = {'MOTOCICLETA', 'MOTONETA', 'CICLOMOTOR', 'TRICICLO', 'MOTOCICLETA/MOTONETA'}
FORA_DA_LISTA = 0.01
MES_CHEIO = 0.7  # do normal do estado: abaixo disso o mes ainda esta chegando
LUGARES = json.loads(Path(__file__).with_name('lugares.json').read_text(encoding='utf-8'))
_POR_NOME = {uf: {_chave_cidade(nome): codigo for codigo, (nome, _, _) in lugares.items()} for uf, lugares in LUGARES.items()}


class MunicipioDesconhecido(Exception):
    pass


class Caso(NamedTuple):
    mes: str  # "2026-11"
    periodo: str
    tipo: str  # "roubo" ou "furto"
    modelo: str  # "HONDA/CB 500X"; vazio quando a fonte nao informa
    cidade: str | None  # codigo do IBGE com 6 digitos
    n: int


def _hora(texto):
    """Periodo a partir de "22:55:00", 22 ou "18:00 AS 23:59"."""
    m = re.match(r'\s*(\d{1,2})\b', str(texto if texto is not None else ''))
    return ('madrugada', 'manha', 'tarde', 'noite')[int(m[1]) // 6] if m and int(m[1]) < 24 else 'sem'


def _codigo(uf, nome):
    return _POR_NOME[uf].get(_chave_cidade(nome))


def bahia(linhas):
    """[ano, mes, natureza, codigo, marca, modelo, hora, quantidade], como o painel da SSP-BA devolve."""
    for ano, mes, natureza, codigo, marca, modelo, hora, n in linhas:
        yield Caso(f'{ano}-{mes:02d}', _hora(hora), natureza.lower(), _modelo(marca, modelo), str(codigo)[:6], n)


def _modelo(marca, modelo):
    vago = lambda t: not t or sem_acento(t).upper().startswith(('SEM INFORMA', 'NAO INFORMA'))
    return f'{"" if vago(marca) else marca}/{"" if vago(modelo) else modelo}'.upper().strip('/')


def espirito_santo(caminhos):
    vistos = set()
    for caminho in caminhos:
        with open(caminho, encoding='latin-1', newline='') as f:
            for d in csv.DictReader(f, delimiter=';'):
                chave = d['Nº OCORRÊNCIA'], d['CÓD. SEQ.']
                if d['TIPO'].strip().upper() not in MOTOS or chave in vistos:
                    continue
                vistos.add(chave)
                dia, mes, ano = d['DATA DO FATO'].split('/')
                yield Caso(f'{ano}-{mes}', _hora(d['HORA DO FATO']), {'ROUBADO': 'roubo', 'FURTADO': 'furto'}[d['AÇÃO OBJETO'].strip()],
                           _modelo(d['MARCA'], d['MODELO']), _codigo('ES', d['MUNICÍPIO']), 1)


def minas(caminhos):
    for caminho in caminhos:
        with open(caminho, encoding='utf-8-sig', newline='') as f:
            for d in csv.DictReader(f, delimiter=';'):
                if d['Tipo Veículo'].strip() in MOTOS and int(d['Ano Fato']) >= DESDE['MG']:
                    yield Caso(f'{d["Ano Fato"]}-{int(d["Mês Numérico Fato"]):02d}', _hora(d['Horário Fato']), {'ROUBADO': 'roubo', 'FURTADO': 'furto'}[d['Situação Veículo'].strip()],
                               '', d['Município - Código'], int(d['Qtde Veículos']))


def mato_grosso(itens):
    """Atributos da camada publica da SESP-MT, pedidos sem placa e sem numero de boletim."""
    for d in itens:
        yield Caso(f'{d["ano_fato"]}-{d["mes_fato"]:02d}', _hora(d['desc_faixa_6hora_fato']), d['natureza_ocorrencia'].lower(), (d['modelo_veiculo'] or '').upper(), _codigo('MT', d['municipio']), 1)


_RORAIMA = {'Município Fato', 'Ano Início Fato', 'Mês Início Fato', 'Turno Início Fato', 'Subgrupo Objeto', 'Marca', 'Grupo Natureza', 'Qtde BO (Env Nat Env Obj)'}
_TURNO = {'Madrugada': 'madrugada', 'Matutino': 'manha', 'Vespertino': 'tarde', 'Noturno': 'noite'}


def roraima(caminho):
    for d in ler(caminho, _RORAIMA, 'Marca'):
        if d['Subgrupo Objeto'].upper() in MOTOS:
            mes = 'JAN FEV MAR ABR MAI JUN JUL AGO SET OUT NOV DEZ'.split().index(d['Mês Início Fato']) + 1
            yield Caso(f'{d["Ano Início Fato"]}-{mes:02d}', _TURNO.get(d['Turno Início Fato'], 'sem'), d['Grupo Natureza'].lower(), d['Marca'].upper(),
                       _codigo('RR', d['Município Fato']), int(d['Qtde BO (Env Nat Env Obj)']))


# ---------------------------------------------------------------- pacote

def montar(uf, casos, hoje):
    """{"motos", "resumo"} no mesmo formato de Sao Paulo, com a coluna "n" (motos por linha) e o centro do municipio no lugar do quadrado."""
    casos = [c for c in casos if f'{DESDE[uf]}-01' <= c.mes <= f'{hoje:%Y-%m}']
    perdidos = sum(c.n for c in casos if c.cidade not in LUGARES[uf])
    total = sum(c.n for c in casos)
    if perdidos > total * FORA_DA_LISTA:
        raise MunicipioDesconhecido(f'{uf}: {perdidos} de {total} motos com município fora da lista do IBGE')
    contagem = collections.Counter()
    for c in casos:
        contagem[c.modelo] += c.n
    modelos = _modelos(set(contagem), contagem, texto_livre=True)
    faixas = {m: faixa(cilindrada(m, None)) or 'sem' for m in contagem}
    soma = collections.Counter()
    for c in casos:
        soma[c.mes, PERIODOS.index(c.periodo), TIPOS.index(c.tipo), FAIXAS.index(faixas[c.modelo]), modelos[c.modelo], c.cidade if c.cidade in LUGARES[uf] else ''] += c.n
    linhas = sorted(soma)
    meses = sorted({l[0] for l in linhas})
    lista_modelos = sorted({l[4] for l in linhas})
    nome = lambda codigo: LUGARES[uf][codigo][0] if codigo else 'Sem município'
    lista_cidades = sorted({nome(l[5]) for l in linhas}, key=sem_acento)
    n_mes, n_modelo, n_cidade = ({v: i for i, v in enumerate(l)} for l in (meses, lista_modelos, lista_cidades))
    ponto = lambda codigo, eixo: LUGARES[uf][codigo][eixo] if codigo else None
    volume = collections.Counter()
    for l in linhas:
        volume[l[0]] += soma[l]
    pacote = {
        'motos': {
            'meses': meses, 'periodos': PERIODOS, 'tipos': TIPOS, 'faixas': FAIXAS, 'modelos': [list(m) for m in lista_modelos], 'cidades': lista_cidades,
            'mes': [n_mes[l[0]] for l in linhas], 'periodo': [l[1] for l in linhas], 'tipo': [l[2] for l in linhas], 'faixa': [l[3] for l in linhas],
            'modelo': [n_modelo[l[4]] for l in linhas], 'cidade': [n_cidade[nome(l[5])] for l in linhas],
            'x': [ponto(l[5], 1) for l in linhas], 'y': [ponto(l[5], 2) for l in linhas], 'n': [soma[l] for l in linhas],
        },
        'resumo': {'gerado_em': f'{hoje:%Y-%m-%d}', 'mes_final': ultimo_mes_cheio(volume, MES_CHEIO), 'primeiro_ano': DESDE[uf],
                   'totais': {ano: sum(n for mes, n in volume.items() if mes[:4] == ano) for ano in sorted({m[:4] for m in meses})},
                   'sem_leitura': sum(soma[l] for l in linhas if l[3] == 0), 'texto': []},
    }
    pacote['resumo']['texto'] = texto(pacote, todas=True)
    return pacote
