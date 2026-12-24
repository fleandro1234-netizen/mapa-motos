"""O robo: pergunta a SSP-SP se ha planilha nova, baixa, trata, confere e so entao troca os dados do site.

    python3 -m robo.atualizar                       rodada normal
    python3 -m robo.atualizar --cache dados/bruto-ssp-sp   aproveita planilha ja baixada, se o tamanho for igual
    python3 -m robo.atualizar --aceitar-variacao    quando a SSP revisou um ano fechado e a revisao foi conferida

Sai 0 quando deu certo. Qualquer falha sai 1 e deixa site/dados/ e robo/controle.json como estavam.
"""
import argparse
import collections
import concurrent.futures
import datetime
import functools
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zoneinfo
from pathlib import Path

from robo import municipios, zonas
from robo.gerar import conferir_saida, montar, ultimo_mes_completo
from robo.motos import extrair, sem_repetir
from robo.planilha import ler

BASE = 'https://www.ssp.sp.gov.br/'
INDICE = 'assets/estatistica/transparencia/baseDadosCelVeiEObjSub.json'
ANOS = 3
ESPERAS = (5, 30)  # segundos entre as tentativas
VARIACAO_MAXIMA = 0.05
SEM_LEITURA_MAXIMO = 0.05
CONTAGENS = {'motos': 'motos', 'grandes': 'motos acima de 300 cc', 'com_local': 'motos com local', 'com_data': 'motos com data'}
COM_DATA_MINIMO = 0.98
MES_CHEIO = 100  # motos; abaixo disso a fatia do mes oscila demais para decidir
FATIAS = {'mes_local': (50, 'com local'), 'mes_leitura': (90, 'com cilindrada lida')}  # em %, no pior mes do arquivo; o normal e 69 e 95 ou mais


class EnderecoRecusado(Exception):
    pass


class RodadaRecusada(Exception):
    pass


class DownloadCortado(RodadaRecusada):
    pass


# ---------------------------------------------------------------- fonte

def alvos(indice, anos=ANOS, base=BASE):
    """[(ano, url)] das planilhas de veiculos mais recentes, so dentro do site da SSP."""
    grupo = next((g for g in indice['data'] if g['nome'].lower().startswith(('veículos subtraídos', 'veiculos subtraidos'))), None)
    if grupo is None:
        raise RodadaRecusada('indice da SSP sem o grupo "Veículos subtraídos"')
    achados = []
    for item in grupo['lista']:
        url = urllib.parse.urljoin(base, item['arquivo'])
        _exigir_base(url, base)
        # nome novo nao e ignorado: poderia ser o ano corrente, e o mapa ficaria velho sem aviso
        if not re.fullmatch(r'20\d\d', str(item['periodo'])) or not url.endswith(f'/VeiculosSubtraidos_{item["periodo"]}.xlsx'):
            raise RodadaRecusada(f'planilha fora do formato conhecido no índice da SSP: {item["periodo"]}, {url.rsplit("/", 1)[-1]}')
        achados.append((int(item['periodo']), url))
    if not achados:
        raise RodadaRecusada('indice da SSP sem planilha de veículos')
    return sorted(achados, reverse=True)[:anos]


def _exigir_base(url, base):
    if not url.startswith(base):  # um endereco, ou uma tupla deles
        raise EnderecoRecusado(f'endereço fora de {base}: {url.split("?")[0]}')  # sem a assinatura temporaria no registro


def _insistir(funcao):
    """O site da SSP as vezes derruba a conexao: sao tres tentativas antes de desistir da semana."""
    @functools.wraps(funcao)
    def tentar(*a):
        for espera in ESPERAS:
            try:
                return funcao(*a)
            except (OSError, http.client.HTTPException, DownloadCortado) as erro:
                print(f'{type(erro).__name__}: {erro}. Tento de novo em {espera} s.')
                time.sleep(espera)
        return funcao(*a)
    return tentar


def _abrir(url, base, metodo='GET', dados=None, cabecalhos=()):
    _exigir_base(url, base)
    resposta = urllib.request.urlopen(urllib.request.Request(url, data=dados, method=metodo, headers={'User-Agent': 'mapa-motos/1.0', **dict(cabecalhos)}), timeout=60)
    _exigir_base(resposta.url, base)  # depois de redirecionamento
    return resposta


@_insistir
def _ler_indice(url, base):
    with _abrir(url, base) as r:
        try:
            return json.loads(r.read().decode('utf-8-sig'))
        except ValueError as erro:
            raise RodadaRecusada('o indice da SSP não veio em JSON') from erro


@_insistir
def _situacao_remota(url, base):
    with _abrir(url, base, 'HEAD') as r:
        return {'versao': r.headers.get('ETag') or r.headers.get('Last-Modified') or '', 'tamanho': int(r.headers['Content-Length'])}


@_insistir
def _obter(url, tamanho, pasta, cache, base):
    nome = url.rsplit('/', 1)[-1]
    if cache and Path(cache, nome).is_file() and Path(cache, nome).stat().st_size == tamanho:
        print(f'{nome}: aproveitada de {cache}')
        return Path(cache, nome)
    destino = Path(pasta, nome)
    with _abrir(url, base) as r, open(destino, 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if destino.stat().st_size != tamanho:
        raise DownloadCortado(f'{nome}: chegaram {destino.stat().st_size} de {tamanho} bytes')
    print(f'{nome}: baixada, {tamanho / 1e6:.0f} MB')
    return destino


# ---------------------------------------------------------------- travas

def _pior_mes(motos, hoje, serve):
    """A menor fatia mensal, em %. O total do ano esconderia um defeito que so existe nas linhas do mes novo."""
    todas, boas = collections.Counter(), collections.Counter()
    for m in motos:
        if m.data and m.data <= hoje:
            todas[m.data.year, m.data.month] += 1
            boas[m.data.year, m.data.month] += serve(m)
    return min((100 * boas[k] // n for k, n in todas.items() if n >= MES_CHEIO), default=100)


def medir(motos, ano, hoje):
    datas = [m.data for m in motos if m.data and m.data <= hoje]
    do_ano = [d for d in datas if d.year == ano]
    return {'motos': len(motos), 'grandes': sum(bool(m.cc and m.cc > 300) for m in motos), 'com_local': sum(m.lat is not None for m in motos),
            'com_data': len(datas), 'mes_local': _pior_mes(motos, hoje, lambda m: m.lat is not None), 'mes_leitura': _pior_mes(motos, hoje, lambda m: m.cc is not None),
            'ate': ultimo_mes_completo(do_ano, hoje) if do_ano else ''}


def conferir(novo, anterior, aceitar=False):
    """Motivos para NAO publicar; lista vazia quando pode. "aceitar" libera variacao, recuo e fatia baixa, nunca contagem zerada nem ano que some."""
    motivos = [f'{ano}: nenhuma das {nome} esperadas' for ano, a in novo['anos'].items() for c, nome in CONTAGENS.items() if not a[c]]
    total = sum(a['motos'] for a in novo['anos'].values())
    if novo['sem_leitura'] > total * SEM_LEITURA_MAXIMO:
        motivos.append(f'{novo["sem_leitura"]} de {total} motos sem leitura de cilindrada (limite de 5%)')
    if not aceitar:
        for ano, a in novo['anos'].items():
            motivos += [f'{ano}: há mês com só {a[f]}% das motos {nome} (mínimo {minimo}%)' for f, (minimo, nome) in FATIAS.items() if a[f] < minimo]
            if a['com_data'] < a['motos'] * COM_DATA_MINIMO:
                motivos.append(f'{ano}: só {a["com_data"]} de {a["motos"]} motos com data')
    if not anterior:
        return motivos
    corte = max(map(int, novo['anos'])) - ANOS
    motivos += [f'{ano}: sumiu do índice da SSP' for ano in sorted(anterior['anos'].keys() - novo['anos'].keys()) if int(ano) > corte]
    if aceitar:
        return motivos
    for ano in sorted(novo['anos'].keys() & anterior['anos'].keys()):
        a, n = anterior['anos'][ano], novo['anos'][ano]
        fechado = a['ate'] == f'{ano}-12'
        for c, nome in CONTAGENS.items():
            if n[c] < a[c] * (1 - VARIACAO_MAXIMA) or (fechado and n[c] > a[c] * (1 + VARIACAO_MAXIMA)):
                motivos.append(f'{ano}: foi de {a[c]} para {n[c]} {nome} (limite de 5%)')
        if n['ate'] < a['ate']:
            motivos.append(f'{ano}: o último mês completo voltou de {a["ate"]} para {n["ate"] or "nenhum"}')
    return motivos


# ---------------------------------------------------------------- rodada

def _versao_do_tratamento():
    """Muda quando a leitura, a tabela de cilindrada ou a lista de cidades muda: ai o dado e refeito mesmo sem planilha nova."""
    pasta = Path(__file__).parent
    return hashlib.sha256(b''.join((pasta / n).read_bytes() for n in ('planilha.py', 'motos.py', 'gerar.py', 'municipios.py', 'zonas.py', 'cidades.json', 'lugares.json', 'frota-municipios.json'))).hexdigest()[:16]


def _tratar(caminho):
    return extrair(ler(caminho))


def _tratar_todas(caminhos, processos):
    if processos == 1:
        return [_tratar(c) for c in caminhos]
    with concurrent.futures.ProcessPoolExecutor(processos) as ex:
        return list(ex.map(_tratar, caminhos))


def _gravar(raiz, arquivos):
    """Escreve tudo numa pasta ao lado e so troca depois que todos foram escritos. Falhou no meio da troca, devolve os antigos."""
    antigos = {d: Path(raiz, d).read_bytes() if Path(raiz, d).is_file() else None for d in arquivos}
    with tempfile.TemporaryDirectory(dir=raiz) as d:
        for i, conteudo in enumerate(arquivos.values()):
            Path(d, str(i)).write_text(conteudo + '\n', encoding='utf-8')
        try:
            for i, destino in enumerate(arquivos):
                Path(raiz, destino).parent.mkdir(parents=True, exist_ok=True)
                os.replace(Path(d, str(i)), Path(raiz, destino))
        except OSError:
            for destino, conteudo in antigos.items():
                if conteudo is None:
                    Path(raiz, destino).unlink(missing_ok=True)
                else:
                    Path(raiz, destino).write_bytes(conteudo)
            raise


def _json(dado, **k):
    return json.dumps(dado, ensure_ascii=False, **k)


def _atualizar(raiz, hoje, base, indice, cache, aceitar, processos):
    controle = Path(raiz, 'robo/controle.json')
    anterior = json.loads(controle.read_text(encoding='utf-8')) if controle.is_file() else None
    planilhas = alvos(_ler_indice(urllib.parse.urljoin(base, indice), base), base=base)
    remotas = {ano: _situacao_remota(url, base) for ano, url in planilhas}
    verificacao = {'site/dados/verificacao.json': _json({'verificado_em': f'{hoje:%Y-%m-%d}'})}

    versoes = {str(ano): r['versao'] for ano, r in remotas.items()}
    tratamento = _versao_do_tratamento()
    if anterior and anterior.get('tratamento') == tratamento and all(versoes.values()) and versoes == {ano: a['versao'] for ano, a in anterior['anos'].items()}:
        _gravar(raiz, verificacao)
        print('A SSP não publicou nada novo.')
        return

    with tempfile.TemporaryDirectory() as pasta:
        caminhos = [_obter(url, remotas[ano]['tamanho'], pasta, cache, base) for ano, url in planilhas]
        lidas = _tratar_todas(caminhos, processos)
    por_ano = sem_repetir({ano: motos for (ano, _), motos in zip(planilhas, lidas)})
    novo = {
        'tratamento': tratamento,
        'anos': {str(ano): {'versao': versoes[str(ano)], **medir(motos, ano, hoje)} for ano, motos in por_ano.items()},
        'sem_leitura': sum(m.cc is None for motos in por_ano.values() for m in motos),
    }
    motivos = conferir(novo, anterior, aceitar)
    if motivos:
        raise RodadaRecusada('; '.join(motivos))
    pacote = montar(por_ano, hoje)
    conferir_saida(pacote)
    por_municipio = municipios.montar('SP', municipios.contar_motos(por_ano), hoje, f'{min(por_ano)}-01', 'motos', pacote['resumo']['mes_final'])
    for aviso in pacote['avisos']:
        print('AVISO:', aviso)
    _gravar(raiz, {
        'site/dados/motos.json': _json(pacote['motos'], separators=(',', ':')),
        'site/dados/resumo.json': _json(pacote['resumo'], indent=1),
        'site/dados/mun-SP.json': _json(por_municipio, separators=(',', ':')),
        'site/dados/zonas-SP.json': _json(zonas.montar([m for motos in por_ano.values() for m in motos], pacote['resumo']['mes_final']), separators=(',', ':')),
        **verificacao,
        'robo/controle.json': _json(novo, indent=1),
    })
    print(f'Dados trocados: {sum(a["motos"] for a in novo["anos"].values())} motos lidas, {len(pacote["motos"]["mes"])} no site.')


def rodar(raiz, hoje, base=BASE, indice=INDICE, cache=None, aceitar=False, processos=3):
    try:
        _atualizar(Path(raiz), hoje, base, indice, cache, aceitar, processos)
        return 0
    except Exception as erro:  # fronteira do robo: qualquer falha vira aviso e a versao anterior fica no ar
        print(f'FALHOU, nada foi trocado. {type(erro).__name__}: {erro}')
        return 1


def main():
    p = argparse.ArgumentParser(description='Atualiza os dados do mapa de motos')
    p.add_argument('--cache', help='pasta com planilhas já baixadas')
    p.add_argument('--aceitar-variacao', action='store_true', help='libera variação acima de 5%% num ano fechado')
    a = p.parse_args()
    hoje = datetime.datetime.now(zoneinfo.ZoneInfo('America/Sao_Paulo')).date()
    return rodar(Path(__file__).resolve().parent.parent, hoje, cache=a.cache, aceitar=a.aceitar_variacao)


if __name__ == '__main__':
    sys.exit(main())
