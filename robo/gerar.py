"""Monta os dados do site: uma linha por moto, sem nada que a identifique, e a analise escrita."""
import calendar
import collections
import datetime
import json
import math
import re
import statistics
from pathlib import Path

from robo.motos import cilindrada, dado_pessoal, faixa, nome_modelo, sem_acento

PERIODOS = ['madrugada', 'manha', 'tarde', 'noite', 'sem']
TIPOS = ['roubo', 'furto']
FAIXAS = ['301a400', 'media', 'alta']
LISTAS = {'meses', 'periodos', 'tipos', 'faixas', 'modelos', 'cidades'}
COLUNAS = {'mes', 'periodo', 'tipo', 'faixa', 'modelo', 'cidade', 'x', 'y'}
PESO = {'n'}  # motos por linha, nos estados que chegam somados por municipio; em Sao Paulo cada linha e uma moto
RESUMO = {'gerado_em', 'fato_mais_recente', 'mes_final', 'primeiro_ano', 'totais', 'sem_leitura', 'texto'}
BASE_MINIMA = 20  # abaixo disso porcentagem engana
RARO = 5  # nome de modelo que ninguem reconhece so aparece a partir daqui
MESES = 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro'.split()


class CidadeDesconhecida(Exception):
    pass


class SaidaProibida(Exception):
    pass


# ---------------------------------------------------------------- lugar e tempo

def celula(lat, lon):
    """Linha e coluna do quadrado de 0,01 grau (cerca de 1 km). O ponto exato se perde aqui, de proposito."""
    return math.floor(round(lat * 100, 6)), math.floor(round(lon * 100, 6))


def _chave_cidade(nome):
    palavras = re.sub(r'[^A-Z ]', ' ', sem_acento(nome).upper()).split()
    return ' '.join(p for p in palavras if p not in ('DO', 'DA', 'DE', 'DOS', 'DAS', 'D'))


_CIDADES = {_chave_cidade(n): n for n in json.loads(Path(__file__).with_name('cidades.json').read_text(encoding='utf-8'))}
_EXCECOES = {'ESPIRITO STO. PINHAL': 'Espírito Santo do Pinhal', 'EUCLIDES DA CUNHA PTA': 'Euclides da Cunha Paulista'}


def nome_cidade(fonte):
    """A SSP abrevia "S." para Sao, Santo e Santa. None quando nao ha um par unico na lista do IBGE."""
    if fonte in _EXCECOES:
        return _EXCECOES[fonte]
    opcoes = [re.sub(r'^S\. ?', p, fonte) for p in ('SAO ', 'SANTO ', 'SANTA ')] if fonte.startswith('S.') else [fonte]
    achadas = {_CIDADES[c] for c in map(_chave_cidade, opcoes) if c in _CIDADES}
    return achadas.pop() if len(achadas) == 1 else None


def _ultimo_com_volume(contagem, parte):
    """O mais recente que chega a uma parte do volume tipico: uma data digitada errada nao conta."""
    minimo = statistics.median(contagem.values()) * parte
    return max(k for k, n in contagem.items() if n >= minimo)


def ultimo_mes_cheio(volume, parte, hoje):
    """O mais recente que ja acabou e chega a uma parte do normal dos 12 meses antes dele: mes pela metade espera a proxima rodada."""
    meses = sorted(m for m in volume if m < f'{hoje:%Y-%m}') or sorted(volume)
    for i in range(len(meses) - 1, 0, -1):
        if volume[meses[i]] >= statistics.median(volume[m] for m in meses[max(0, i - 12):i]) * parte:
            return meses[i]
    return meses[0]


def ultimo_mes_completo(datas, hoje=datetime.date.max):
    """O ultimo mes com os 5 dias finais cheios; o mes de hoje ainda nao acabou."""
    fins = collections.Counter(f'{d:%Y-%m}' for d in datas if d.day > calendar.monthrange(d.year, d.month)[1] - 5 and f'{d:%Y-%m}' < f'{hoje:%Y-%m}')
    if fins:
        return _ultimo_com_volume(fins, 1 / 2)
    return f'{max(datas).replace(day=1) - datetime.timedelta(1):%Y-%m}'


def _somar_meses(mes, n):
    total = int(mes[:4]) * 12 + int(mes[5:]) - 1 + n
    return f'{total // 12}-{total % 12 + 1:02d}'


# ---------------------------------------------------------------- pacote

def montar(por_ano, hoje):
    """por_ano = {ano do arquivo: [Moto]}. Devolve {"motos", "resumo", "avisos"}."""
    primeiro = min(por_ano)
    todas = [m for ano in sorted(por_ano) for m in por_ano[ano]]
    cidades, avisos = _cidades(todas)
    grandes = [m for m in todas if m.cc and m.cc > 300]
    modelos = _modelos({m.modelo for m in grandes}, collections.Counter(m.modelo for m in grandes))

    linhas = []
    for m in grandes:
        valida = m.data and m.data.year >= primeiro and m.data <= hoje
        y, x = celula(m.lat, m.lon) if m.lat is not None else (None, None)
        linhas.append((f'{m.data:%Y-%m}' if valida else 'antes', PERIODOS.index(m.periodo), TIPOS.index(m.tipo), FAIXAS.index(faixa(m.cc)),
                       modelos[m.modelo], cidades[m.cidade], y, x))
    linhas.sort(key=lambda l: tuple((v is None, 0 if v is None else v) for v in l))  # apaga a ordem da fonte

    meses = ['antes'] + sorted({l[0] for l in linhas} - {'antes'})
    lista_modelos = sorted({l[4] for l in linhas})
    lista_cidades = sorted({l[5] for l in linhas}, key=sem_acento)
    n_mes, n_modelo, n_cidade = ({v: i for i, v in enumerate(l)} for l in (meses, lista_modelos, lista_cidades))
    datas = [m.data for m in todas if m.data and m.data.year >= primeiro and m.data <= hoje]
    pacote = {
        'motos': {
            'meses': meses, 'periodos': PERIODOS, 'tipos': TIPOS, 'faixas': FAIXAS, 'modelos': [list(m) for m in lista_modelos], 'cidades': lista_cidades,
            'mes': [n_mes[l[0]] for l in linhas], 'periodo': [l[1] for l in linhas], 'tipo': [l[2] for l in linhas], 'faixa': [l[3] for l in linhas],
            'modelo': [n_modelo[l[4]] for l in linhas], 'cidade': [n_cidade[l[5]] for l in linhas], 'y': [l[6] for l in linhas], 'x': [l[7] for l in linhas],
        },
        'resumo': {
            'gerado_em': f'{hoje:%Y-%m-%d}', 'fato_mais_recente': f'{_ultimo_com_volume(collections.Counter(datas), 1 / 4):%Y-%m-%d}', 'mes_final': ultimo_mes_completo(datas, hoje), 'primeiro_ano': primeiro,
            'totais': {str(ano): len(por_ano[ano]) for ano in sorted(por_ano)}, 'sem_leitura': sum(m.cc is None for m in todas), 'texto': [],
        },
        'avisos': avisos,
    }
    pacote['resumo']['texto'] = texto(pacote)
    return pacote


def _cidades(motos):
    contagem = collections.Counter(m.cidade for m in motos)
    nomes, fora = {}, {}
    for fonte, n in contagem.items():
        nomes[fonte] = nome_cidade(fonte)
        if nomes[fonte] is None:
            nomes[fonte], fora[fonte] = fonte.title() or 'Sem cidade', n
    n = sum(fora.values())
    if n > len(motos) / 100:
        raise CidadeDesconhecida(f'{n} de {len(motos)} motos com cidade fora da lista do IBGE: {", ".join(sorted(fora)[:10])}')
    return nomes, [f'{n} moto{"s" * (n > 1)} com cidade fora da lista do IBGE: {", ".join(sorted(fora))}'] if fora else []


def _modelos(brutos, contagem, texto_livre=False):
    """Junta "CB 500X" e "CB 500 X": mostra a grafia mais comum. O texto e livre na fonte: o que parece placa, ou e raro e ninguem reconhece, nao e mostrado."""
    grupos = collections.defaultdict(collections.Counter)
    chaves = {}
    for bruto in brutos:
        marca, modelo = nome_modelo(bruto)
        chaves[bruto] = (marca, re.sub(r'[^A-Z0-9]', '', modelo.upper()))
        grupos[chaves[bruto]][modelo] += contagem[bruto]
    mostrar = {c: (c[0], _para_ler(min(g, key=lambda k: (-g[k], k)))) for c, g in grupos.items()}
    reconhecidos = {c for bruto, c in chaves.items() if c[0] != 'Outra' and cilindrada(bruto, 2012)}  # o ano so desempata a FZ1 e a MT-01
    palavras = {c: set(re.findall(r'[A-Z]{3,}', sem_acento(nome[1]).upper())) for c, nome in mostrar.items()}
    comum = collections.Counter()
    for c, ps in palavras.items():
        comum.update({p: grupos[c].total() for p in ps})
    estranho = lambda c: c not in reconhecidos or texto_livre and any(comum[p] < RARO for p in palavras[c])  # "CG 160 FULANO"
    esconder = {c for c, nome in mostrar.items() if dado_pessoal(' '.join(nome)) or grupos[c].total() < RARO and nome[1] != 'sem modelo' and estranho(c)}
    return {bruto: (c[0], 'outro modelo') if c in esconder else mostrar[c] for bruto, c in chaves.items()}


def _para_ler(modelo):
    """HIMALAYAN vira Himalayan; sigla (GS, FLSTF) e codigo com numero ficam como estao."""
    return re.sub(r'\b(?=[A-Z]*[AEIOU])[A-Z]{4,}\b', lambda p: p[0].title(), modelo)


def conferir_saida(pacote):
    """Lista fechada: chave nova so entra no site se alguem a escrever aqui em cima."""
    motos, resumo = pacote['motos'], pacote['resumo']
    fora = (motos.keys() - LISTAS - COLUNAS - PESO) | (resumo.keys() - RESUMO)
    if fora:
        raise SaidaProibida(f'campo fora da lista permitida: {", ".join(sorted(fora))}')
    if len({len(motos[c]) for c in COLUNAS | (PESO & motos.keys())}) != 1:
        raise SaidaProibida('colunas de tamanho diferente em motos.json')
    suspeitos = sum(map(dado_pessoal, [*(' '.join(m) for m in motos['modelos']), *resumo['texto']]))
    if suspeitos:
        raise SaidaProibida(f'{suspeitos} texto(s) com cara de placa, chassi ou documento')  # sem repetir o texto: o registro da rodada e publico


# ---------------------------------------------------------------- analise escrita

def comparar(atual, anterior):
    """"subiu 50%"; None quando a base e pequena demais para porcentagem."""
    if anterior < BASE_MINIMA:
        return None
    if atual == anterior:
        return 'ficou igual'
    pct = round(abs(atual - anterior) * 100 / anterior)
    return f'{"subiu" if atual > anterior else "caiu"} {pct}%' if pct else 'ficou praticamente igual'


def _n(v):
    return f'{v:,}'.replace(',', '.')


def _extenso(mes):
    return f'{MESES[int(mes[5:]) - 1]} de {mes[:4]}'


def _contra(rotulo, atual, anterior):
    c = comparar(atual, anterior)
    return f'{rotulo}: {_n(atual)}, contra {_n(anterior)}' + (f' ({c}).' if c else '.')


def texto(pacote, todas=False):
    """"todas" conta qualquer cilindrada: fora de Sao Paulo sao raras as motos acima de 400 cc, e Minas nem informa o modelo."""
    m, fim = pacote['motos'], pacote['resumo']['mes_final']
    inicio, antes_ini, antes_fim = _somar_meses(fim, -11), _somar_meses(fim, -23), _somar_meses(fim, -12)
    atual, anterior = [], []
    for i, f in enumerate(m['faixa']):
        mes = m['meses'][m['mes'][i]]
        if (not todas and m['faixas'][f] not in ('media', 'alta')) or mes == 'antes':
            continue
        if inicio <= mes <= fim:
            atual.append(i)
        elif antes_ini <= mes <= antes_fim:
            anterior.append(i)
    def contar(coluna, linhas):
        c = collections.Counter()
        for i in linhas:
            c[m[coluna][i]] += m['n'][i] if 'n' in m else 1
        return c
    por_tipo = [contar('tipo', g) for g in (atual, anterior)]
    a, b = (sum(c.values()) for c in por_tipo)
    frase = f'De {_extenso(inicio)} a {_extenso(fim)}, o estado teve {_n(a)} motos {"de todas as cilindradas" if todas else "acima de 400 cc"} roubadas ou furtadas.'
    if f'{pacote["resumo"]["primeiro_ano"]}-01' > antes_ini:  # a fonte comecou depois: comparar com zero seria mentira
        return [frase, f'Roubos: {_n(por_tipo[0][0])}. Furtos: {_n(por_tipo[0][1])}.', 'A fonte não traz os 12 meses anteriores para comparar.']
    c = comparar(a, b)
    frases = [f'{frase} Nos 12 meses anteriores foram {_n(b)}' + (f' ({c}).' if c else '.')]
    frases.append(' '.join(_contra(rotulo, por_tipo[0][t], por_tipo[1][t]) for t, rotulo in enumerate(('Roubos', 'Furtos'))))
    for coluna, rotulo, nome in (('cidade', 'Cidade', lambda k: m['cidades'][k]), ('modelo', 'Modelo', lambda k: ' '.join(m['modelos'][k]))):
        if todas and coluna == 'modelo':  # ES e RR mudaram o jeito de escrever o mesmo modelo: a comparacao seria falsa
            continue
        a, b = (contar(coluna, g) for g in (atual, anterior))
        mudou = sorted((a[k] - b[k], nome(k), a[k], b[k]) for k in b if b[k] >= BASE_MINIMA)
        partes = []
        if mudou and mudou[-1][0] > 0:
            _, quem, x, y = mudou[-1]
            partes.append(f'{rotulo} que mais subiu: {quem}, de {_n(y)} para {_n(x)} ({comparar(x, y)}).')
        if mudou and mudou[0][0] < 0:
            _, quem, x, y = mudou[0]
            partes.append(f'{rotulo} que mais caiu: {quem}, de {_n(y)} para {_n(x)} ({comparar(x, y)}).')
        if partes:
            frases.append(' '.join(partes))
    horas = collections.Counter({PERIODOS[p]: n for p, n in contar('periodo', atual).items()})
    com_hora = sum(horas.values()) - horas.pop('sem', 0)
    if com_hora:
        p, n = max(horas.items(), key=lambda kv: kv[1])
        frases.append(f'Período com mais casos: {"manhã" if p == "manha" else p}, com {round(100 * n / com_hora)}% dos casos que têm horário.')
    if not todas or pacote['resumo']['gerado_em'][:4] == fim[:4]:
        frases.append('Os meses mais recentes ainda podem subir, porque há boletins registrados depois.')
    return frases
