"""A base nacional do Ministerio da Justica: roubo e furto de VEICULO por estado e mes. Ela nao separa moto de carro."""
import collections
import datetime
import json
import statistics
from pathlib import Path

from robo.gerar import _contra, _extenso, _n, _somar_meses, comparar, ultimo_mes_cheio
from robo.planilha import ler

EVENTOS = {'Roubo de veículo': 'roubo', 'Furto de veículo': 'furto'}
FROTA = json.loads(Path(__file__).with_name('frota.json').read_text(encoding='utf-8'))  # Senatran; gerada por robo/frota.py
_COLUNAS = {'uf', 'evento', 'data_referencia', 'total'}
MES_CHEIO = 0.75  # do normal do pais; o mes real mais baixo ate aqui foi 0,83
PODEM_FALTAR = 2  # estados sem informar num mes: vira aviso; acima disso a base esta incompleta
BASE_DO_ALERTA = 50  # abaixo disso a conta do mes varia demais para acusar buraco


class BaseIncompleta(Exception):
    pass


def ler_ano(caminho):
    """{(uf, tipo, "2026-11"): veiculos}. A linha da Policia Federal vem sem total e soma zero."""
    soma = collections.Counter()
    for d in ler(caminho, _COLUNAS, 'data_referencia', EVENTOS):
        if d['evento'] in EVENTOS:
            mes = datetime.date(1899, 12, 30) + datetime.timedelta(int(float(d['data_referencia'])))
            soma[d['uf'], EVENTOS[d['evento']], f'{mes:%Y-%m}'] += int(float(d['total'] or 0))
    return soma


def montar(soma, hoje):
    """Os 12 meses ate o ultimo em que os 27 estados informaram, e os 12 anteriores."""
    ufs = sorted(FROTA['veiculos'])
    estranhas = {k[0] for k in soma} ^ set(ufs)
    if estranhas:
        raise BaseIncompleta(f'estados a mais ou a menos na base nacional: {", ".join(sorted(estranhas))}')
    sem_informar = lambda mes: sum(not soma[uf, 'roubo', mes] + soma[uf, 'furto', mes] for uf in ufs)
    cheios = [mes for mes in sorted({k[2] for k in soma}) if sem_informar(mes) <= PODEM_FALTAR]
    fim = ultimo_mes_cheio({mes: sum(soma[uf, t, mes] for uf in ufs for t in ('roubo', 'furto')) for mes in cheios}, MES_CHEIO, hoje) if cheios else ''
    esperados = [_somar_meses(fim, -i) for i in range(24)] if fim else ['?']
    faltam = sorted(set(esperados) - set(cheios))
    if faltam:
        raise BaseIncompleta(f'meses com estados demais sem informar na base nacional: {", ".join(faltam)}')
    janela = lambda uf, tipo, meses: sum(soma[uf, tipo, mes] for mes in meses)
    dados = {'gerado_em': f'{hoje:%Y-%m-%d}', 'mes_final': fim, 'frota_em': FROTA['mes'], 'alertas': _alertas(soma, ufs, esperados[::-1]),
             'ufs': {uf: {'frota': FROTA['veiculos'][uf], **{t: [janela(uf, t, esperados[:12]), janela(uf, t, esperados[12:])] for t in ('roubo', 'furto')}} for uf in ufs}}
    dados['texto'] = texto(dados)
    return dados


def _alertas(soma, ufs, meses):
    """{uf: meses} em que o roubo ou o furto cai para menos da metade do normal de antes E do de depois. Queda que ficou e tendencia, nao buraco."""
    achados = {}
    for uf in ufs:
        ruins = {mes for mes in meses if not soma[uf, 'roubo', mes] + soma[uf, 'furto', mes]}
        for tipo in ('roubo', 'furto'):
            v = [soma[uf, tipo, mes] for mes in meses]
            for i, mes in enumerate(meses):
                normal = min(statistics.median(lado) for lado in (v[max(0, i - 12):i], v[i + 1:]) if lado)
                if normal >= BASE_DO_ALERTA and v[i] < normal / 2:
                    ruins.add(mes)
        if ruins:
            achados[uf] = sorted(ruins)
    return achados


def _taxa(u):
    return (u['roubo'][0] + u['furto'][0]) * 10000 / u['frota']


def texto(dados):
    ufs, fim = dados['ufs'], dados['mes_final']
    nomes = FROTA['nomes']
    soma = {t: [sum(u[t][j] for u in ufs.values()) for j in (0, 1)] for t in ('roubo', 'furto')}
    a, b = (soma['roubo'][j] + soma['furto'][j] for j in (0, 1))
    por_taxa = sorted(ufs, key=lambda uf: _taxa(ufs[uf]))
    frases = [f'De {_extenso(_somar_meses(fim, -11))} a {_extenso(fim)}, o Brasil teve {_n(a)} veículos roubados ou furtados. Nos 12 meses anteriores foram {_n(b)} ({comparar(a, b)}).',
              f'{_contra("Roubos", *soma["roubo"])} {_contra("Furtos", *soma["furto"])}']
    um = lambda uf: f'{nomes[uf]}, com {_taxa(ufs[uf]):.1f}'.replace('.', ',')
    frases.append(f'Maior taxa: {um(por_taxa[-1])} por 10 mil veículos da frota. Menor: {um(por_taxa[0])}.')
    total = lambda uf, j: ufs[uf]['roubo'][j] + ufs[uf]['furto'][j]
    muda = sorted((uf for uf in ufs if uf not in dados['alertas']), key=lambda uf: total(uf, 0) / total(uf, 1))
    partes = [f'Estado que mais {verbo}: {nomes[uf]}, de {_n(total(uf, 1))} para {_n(total(uf, 0))} ({comparar(total(uf, 0), total(uf, 1))}).'
              for verbo, uf, vale in (('subiu', muda[-1], total(muda[-1], 0) > total(muda[-1], 1)), ('caiu', muda[0], total(muda[0], 0) < total(muda[0], 1))) if vale]
    if partes:
        frases.append(' '.join(partes))
    avisados = [nomes[uf] for uf in sorted(dados['alertas'])]
    if avisados:
        quem = f'{", ".join(avisados[:-1])} e {avisados[-1]} têm' if avisados[1:] else f'{avisados[0]} tem'
        frases.append(f'{quem} meses com registros muito abaixo do normal: a conta pode estar menor do que a real.')
    frases.append('São veículos em geral: a base nacional não separa moto de carro e caminhão. Os meses mais recentes ainda podem mudar.')
    return frases
