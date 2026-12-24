"""A vista por municipio: 12 meses de roubo e furto em cada um, os 12 anteriores e a frota, em dez estados.

SP, BA, ES, MG, MT e RR contam motos; RJ, RS, MS e AC so publicam veiculos em geral. As quatro fontes de veiculos sao lidas aqui.
Todas as somas andam no mesmo formato: {(codigo do IBGE com 6 digitos, "roubo" ou "furto", "2026-11"): quantos}.
"""
import collections
import csv
import datetime
import json
from pathlib import Path

from robo.gerar import BASE_MINIMA, _chave_cidade, _contra, _extenso, _n, _somar_meses, comparar, nome_cidade, ultimo_mes_cheio, ultimo_mes_completo
from robo.planilha import ler

_AQUI = Path(__file__).parent
LUGARES = json.loads((_AQUI / 'lugares.json').read_text(encoding='utf-8'))
FROTA = json.loads((_AQUI / 'frota-municipios.json').read_text(encoding='utf-8'))  # Senatran; {uf: {codigo: [veiculos, motos]}}
NOMES = json.loads((_AQUI / 'frota.json').read_text(encoding='utf-8'))['nomes']
DESDE = {'RJ': '2014-01', 'RS': '2023-11', 'MS': '2018-01', 'AC': '2019-01'}
FORA_DA_LISTA = 0.01
MES_CHEIO = 0.7  # do normal do estado: abaixo disso o mes ainda esta chegando
_POR_NOME = {uf: {_chave_cidade(nome): codigo for codigo, (nome, _, _) in lugares.items()} for uf, lugares in LUGARES.items()}
# a grafia da fonte que nao e a do IBGE
_OUTRO_NOME = {('BA', 'LAGEDO TABOCAL'): 'Lajedo do Tabocal', ('BA', 'SANTA TERESINHA'): 'Santa Terezinha', ('MG', 'QUELUZITA'): 'Queluzito', ('MT', 'VILA BELA SANTISSIMA TRINDA'): 'Vila Bela da Santíssima Trindade',
               ('RJ', 'PARATI'): 'Paraty', ('RJ', 'TRAJANO MORAIS'): 'Trajano de Moraes', ('RR', 'SAO LUIZ'): 'São Luiz do Anauá', ('RS', 'SANTANA LIVRAMENTO'): "Sant'Ana do Livramento",
               ('RS', 'DR MAURICIO CARDOSO'): 'Doutor Maurício Cardoso', ('RS', 'FAZENDA VILA NOVA'): 'Fazenda Vilanova'}


class MunicipioDesconhecido(Exception):
    pass


class TotalNaoFecha(Exception):
    pass


def codigo(uf, nome):
    chave = _chave_cidade(nome)
    return _POR_NOME[uf].get(chave) or _POR_NOME[uf].get(_chave_cidade(_OUTRO_NOME.get((uf, chave), '')))


# ---------------------------------------------------------------- leitores

def contar_motos(por_ano):
    """Sao Paulo: todas as motos, inclusive as pequenas que o mapa de calor nao mostra."""
    soma = collections.Counter()
    for motos in por_ano.values():
        for m in motos:
            if m.data:
                soma[codigo('SP', nome_cidade(m.cidade) or ''), m.tipo, f'{m.data:%Y-%m}'] += 1
    return soma


def rio_de_janeiro(caminho):
    soma = collections.Counter()
    with open(caminho, encoding='latin-1', newline='') as f:
        for d in csv.DictReader(f, delimiter=';'):
            for tipo, coluna in (('roubo', 'roubo_veiculo'), ('furto', 'furto_veiculos')):
                soma[d['fmun_cod'][:6], tipo, f'{d["ano"]}-{int(d["mes"]):02d}'] += int(d[coluna])
    return +soma


def rio_grande_do_sul(caminhos):
    """Uma planilha por mes, com o mes no nome do arquivo. A soma tem de fechar com a linha de total que o estado publica."""
    soma, colunas = collections.Counter(), {'roubo': 'Roubo de Veículo', 'furto': 'Furto de Veículo'}
    for caminho in caminhos:
        mes, total, do_mes = Path(caminho).stem, None, collections.Counter()
        for d in ler(caminho, {'Municípios', *colunas.values()}, 'Municípios'):
            valores = {tipo: int(float(d[c] or 0)) for tipo, c in colunas.items()}
            if d['Municípios'].upper() == 'TOTAL RS':
                total = valores
                break
            for tipo, n in valores.items():
                do_mes[tipo] += n
                soma[codigo('RS', d['Municípios']), tipo, mes] += n
        if total != {t: do_mes[t] for t in colunas}:
            raise TotalNaoFecha(f'{mes}: os municípios somam {dict(do_mes)} e o total do estado diz {total}')
    return +soma


def mato_grosso_do_sul(roubo, furto, hoje):
    """Uma linha por registro. Cada arquivo para no meio de um mes: so entram os meses inteiros nos dois. O boletim e o bairro nem sao lidos."""
    linhas, fins = [], []
    for tipo, caminho in (('roubo', roubo), ('furto', furto)):
        with open(caminho, encoding='utf-8-sig', newline='') as f:
            separador = max(',;', key=f.readline().count)
            f.seek(0)
            linhas += (do_tipo := [(d['CÓDIGO IBGE'][:6], tipo, datetime.datetime.strptime(d['DATA DO FATO'], '%d/%m/%Y').date()) for d in csv.DictReader(f, delimiter=separador)])
        fins.append(ultimo_mes_completo([data for _, _, data in do_tipo], hoje))
    return collections.Counter((c, tipo, f'{data:%Y-%m}') for c, tipo, data in linhas if f'{data:%Y-%m}' <= min(fins))


MESES = 'jan fev mar abr mai jun jul ago set out nov dez'.split()


def acre(linhas):
    """[ano, mes, natureza, municipio, quantidade], como o painel da SEJUSP-AC devolve."""
    soma = collections.Counter()
    for ano, mes, natureza, municipio, n in linhas:
        soma[codigo('AC', municipio or ''), natureza.split()[0].lower(), f'{ano}-{MESES.index(mes[:3].lower()) + 1:02d}'] += n
    return soma


# ---------------------------------------------------------------- pacote

def montar(uf, soma, hoje, desde=None, unidade='veiculos', fim=None):
    """"desde" e o primeiro mes que a fonte traz; "fim", o ultimo mes cheio, quando quem chama ja sabe."""
    desde, lugares, frota = desde or DESDE[uf], LUGARES[uf], FROTA['ufs'][uf]
    soma = {k: n for k, n in soma.items() if desde <= k[2] <= f'{hoje:%Y-%m}'}
    volume, perdidos = collections.Counter(), 0
    for (c, _, mes), n in soma.items():
        volume[mes] += n
        perdidos += n * (c not in lugares)
    base = volume.total()
    if perdidos > base * FORA_DA_LISTA:
        raise MunicipioDesconhecido(f'{uf}: {perdidos} de {base} casos com município fora da lista do IBGE')
    fim = fim or ultimo_mes_cheio(volume, MES_CHEIO, hoje)
    agora, antes = ([_somar_meses(fim, -i) for i in range(k + 11, k - 1, -1)] for k in (0, 12))
    compara = desde <= antes[0]
    conta = lambda c, tipo, meses: sum(soma.get((c, tipo, mes), 0) for mes in meses)
    cidades = [[c, nome, frota.get(c, [0, 0])[unidade == 'motos'], *(conta(c, t, agora) for t in ('roubo', 'furto')), *(conta(c, t, antes) if compara else None for t in ('roubo', 'furto'))]
               for c, (nome, _, _) in lugares.items()]
    pacote = {'uf': uf, 'unidade': unidade, 'gerado_em': f'{hoje:%Y-%m-%d}', 'inicio': agora[0], 'mes_final': fim, 'frota_em': FROTA['mes'], 'base': base,
              'sem_municipio': sum(n for (c, _, mes), n in soma.items() if c not in lugares and mes in agora), 'cidades': cidades}
    return {**pacote, 'texto': texto(pacote)}


def texto(p):
    motos = p['unidade'] == 'motos'
    casos = {c[1]: c[3] + c[4] for c in p['cidades']}
    roubos, furtos, *anteriores = (sum(c[i] for c in p['cidades']) if p['cidades'][0][i] is not None else None for i in range(3, 7))
    total, antes = roubos + furtos, None if None in anteriores else sum(anteriores)
    frases = [f'De {_extenso(p["inicio"])} a {_extenso(p["mes_final"])}, foram {_n(total)} {"motos roubadas ou furtadas" if motos else "veículos roubados ou furtados"} em {sum(n > 0 for n in casos.values())} dos {len(casos)} municípios.']
    if antes is not None:
        c = comparar(total, antes)
        frases[0] += f' Nos 12 meses anteriores foram {_n(antes)}{f" ({c})" if c else ""}.'
        frases.append(f'{_contra("Roubos", roubos, anteriores[0])} {_contra("Furtos", furtos, anteriores[1])}')
    else:
        frases.append(f'Roubos: {_n(roubos)}. Furtos: {_n(furtos)}. Os arquivos usados não trazem os 12 meses anteriores para comparar.')
    lista = lambda itens: f'{", ".join(itens[:-1])} e {itens[-1]}' if itens[1:] else itens[0]
    maiores = sorted((n for n in casos if casos[n] >= BASE_MINIMA), key=lambda n: -casos[n])[:3]
    if maiores:
        frases.append(f'Mais casos: {lista([f"{n} ({_n(casos[n])})" for n in maiores])}.')
        taxas = {c[1]: (c[3] + c[4]) * 10000 / c[2] for c in p['cidades'] if c[2] and c[3] + c[4] >= BASE_MINIMA}
        maiores = [f'{n} ({f"{taxas[n]:.1f}".replace(".", ",")})' for n in sorted(taxas, key=lambda n: -taxas[n])[:3]]
        frases.append(f'Maior taxa entre os municípios com {BASE_MINIMA} casos ou mais: {lista(maiores)}, por 10 mil {"motos" if motos else "veículos"} da frota.')
    frases.append(('São motos de todas as cilindradas. ' if motos else 'São veículos em geral: este estado não separa moto de carro. ') + 'O município é o do registro ou o do fato, conforme a fonte de cada estado.')
    return frases
