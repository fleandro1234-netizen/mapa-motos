"""A rodada do Brasil: a base nacional de veiculos e os cinco estados que publicam as motos por municipio.

    python3 -m robo.brasil                       rodada normal
    python3 -m robo.brasil --cache dados         aproveita o que ja foi baixado em dados/bruto-*
    python3 -m robo.brasil --aceitar BA          libera a variacao de uma fonte, depois de conferida

Cada fonte e independente: a que falhar fica como estava e as outras seguem. Sai 1 se alguma falhou.
"""
import argparse
import collections
import datetime
import hashlib
import json
import re
import shutil
import sys
import tempfile
import urllib.parse
import uuid
import zoneinfo
from pathlib import Path

from robo import estados, nacional
from robo.atualizar import VARIACAO_MAXIMA, DownloadCortado, RodadaRecusada, _abrir, _gravar, _insistir, _json
from robo.gerar import conferir_saida

CONTROLE = 'robo/controle-brasil.json'
RECUO_DA_LEITURA = 5  # pontos a mais de motos sem cilindrada lida, em relacao a rodada anterior


# ---------------------------------------------------------------- fontes: versao() diz se mudou, obter() entrega os casos

@_insistir
def _pedir(url, base, dados=None, cabecalhos=()):
    with _abrir(url, base, 'POST' if dados else 'GET', dados, cabecalhos) as r:
        corpo = r.read()
        try:
            return json.loads(corpo)
        except ValueError as erro:
            titulo = re.search(rb'<title>(.{,200}?)</title>', corpo, re.S | re.I)
            nome = ' '.join(titulo[1].decode('utf-8', 'replace').split())[:80] if titulo else 'sem título'
            raise DownloadCortado(f'no lugar do dado veio {r.headers["Content-Type"]}, "{nome}"') from erro


@_insistir
def _baixar(url, base, destino):
    with _abrir(url, base) as r, open(destino, 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
        esperado = r.headers.get('Content-Length')
    if esperado and destino.stat().st_size != int(esperado):
        raise DownloadCortado(f'{destino.name}: chegaram {destino.stat().st_size} de {esperado} bytes')
    return destino


@_insistir
def _tamanho(url, base):
    """O site do Ministerio recusa HEAD: abre, le o tamanho e fecha sem baixar."""
    with _abrir(url, base) as r:
        return r.headers.get('ETag') or r.headers.get('Last-Modified') or r.headers['Content-Length']


class Arquivos:
    """Fonte que e um ou mais arquivos: {nome local: endereco}."""
    base = ''
    pasta = ''

    def enderecos(self, hoje):
        raise NotImplementedError

    def versao(self, hoje):
        return ' '.join(_tamanho(u, self.base) for u in self.enderecos(hoje).values())

    def caminhos(self, hoje, pasta, cache):
        saida = []
        for nome, url in self.enderecos(hoje).items():
            guardado = Path(cache, self.pasta, nome) if cache else None
            saida.append(guardado if guardado and guardado.is_file() else _baixar(url, self.base, Path(pasta, nome)))
        return saida


class Nacional(Arquivos):
    base = 'https://www.gov.br/mj/'
    pasta = 'bruto-mj'

    def enderecos(self, hoje):
        # em janeiro e fevereiro o arquivo do ano novo ainda nao saiu: valem os tres ate o ano anterior
        ultimo = hoje.year if hoje.month > 2 else hoje.year - 1
        raiz = self.base + 'pt-br/assuntos/sua-seguranca/seguranca-publica/estatistica/download/dnsp-base-de-dados/'
        return {f'bancovde-{a}.xlsx': f'{raiz}bancovde-{a}.xlsx/@@download/file' for a in range(ultimo - 2, ultimo + 1)}

    def montar(self, hoje, pasta, cache):
        soma = collections.Counter()
        for caminho in self.caminhos(hoje, pasta, cache):
            soma.update(nacional.ler_ano(caminho))
        return nacional.montar(soma, hoje)


class EspiritoSanto(Arquivos):
    base = ('https://dados.es.gov.br/dataset/', 'https://one.s3.es.gov.br/pr-ckan-store/')  # o portal manda o download para o deposito do proprio governo
    pasta = 'bruto-es'

    def enderecos(self, hoje):
        return {'roubo.csv': self.base[0] + 'd3f44a72-d901-4f80-820e-56f47aaa474e/resource/1e1e7861-c433-4e86-9e18-64250776b22b/download/roubo-de-veiculo.csv',
                'furto.csv': self.base[0] + '90a09849-bcd9-4799-b819-9c9c606170aa/resource/4680570b-63f9-4fb3-92a6-3097d4fd3a1a/download/furto-de-veiculo.csv'}

    def montar(self, hoje, pasta, cache):
        return estados.montar('ES', estados.espirito_santo(self.caminhos(hoje, pasta, cache)), hoje)


class Roraima(Arquivos):
    base = 'https://policiacivil.rr.gov.br/'
    pasta = 'bruto-rr'

    def enderecos(self, hoje):
        return {'veiculos.xlsx': self.base + 'download/?wpdmdl=7320'}

    def montar(self, hoje, pasta, cache):
        return estados.montar('RR', estados.roraima(*self.caminhos(hoje, pasta, cache)), hoje)


class Minas(Arquivos):
    """O Observatorio publica por versao no GitHub, e nem toda versao traz os dois arquivos detalhados."""
    base = ('https://github.com/Observatorio-de-Seguranca-Publica/', 'https://release-assets.githubusercontent.com/', 'https://objects.githubusercontent.com/')
    pasta = 'bruto-mg'
    versoes = 'https://api.github.com/repos/Observatorio-de-Seguranca-Publica/dados_abertos_sosp/releases?per_page=30'

    def enderecos(self, hoje):
        if not hasattr(self, '_enderecos'):
            self._enderecos = self.escolher(_pedir(self.versoes, 'https://api.github.com/repos/Observatorio-de-Seguranca-Publica/'))
        return {nome: url for nome, (url, _) in self._enderecos.items()}

    @staticmethod
    def escolher(versoes):
        for v in sorted(versoes, key=lambda v: v['published_at'], reverse=True):
            achados = {f'{t.lower()}.csv': (a['browser_download_url'], a['updated_at']) for t in ('Roubo', 'Furto') for a in v['assets'] if a['name'].startswith(f'Veiculos.-.{t}.-.')}
            if len(achados) == 2:
                return achados
        raise RodadaRecusada('nenhuma versão do Observatório de Minas com os arquivos de roubo e de furto de veículos')

    def versao(self, hoje):
        self.enderecos(hoje)
        return ' '.join(f'{url} {quando}' for url, quando in self._enderecos.values())  # o arquivo pode ser trocado com o mesmo nome

    def montar(self, hoje, pasta, cache):
        return estados.montar('MG', estados.minas(self.caminhos(hoje, pasta, cache)), hoje)


class MatoGrosso:
    base = 'https://geoportal.sesp.mt.gov.br/geoserver/rest/services/Hosted/roubo_furto_veiculos/FeatureServer/0'
    campos = 'natureza_ocorrencia,modelo_veiculo,municipio,ano_fato,mes_fato,desc_faixa_6hora_fato'  # nunca a placa
    pagina = 2000

    def versao(self, hoje):
        return str(_pedir(self.base + '?f=json', self.base)['editingInfo']['lastEditDate'])

    def montar(self, hoje, pasta, cache):
        itens = []
        while True:
            q = urllib.parse.urlencode({'where': "carro_moto='MOTOCICLETA'", 'outFields': self.campos, 'returnGeometry': 'false', 'orderByFields': 'objectid', 'resultOffset': len(itens), 'resultRecordCount': self.pagina, 'f': 'json'})
            r = _pedir(f'{self.base}/query?{q}', self.base)
            itens += [f['attributes'] for f in r['features']]
            if not r.get('exceededTransferLimit'):
                return estados.montar('MT', estados.mato_grosso(itens), hoje)


class Bahia:
    """O painel publico da SSP-BA. A consulta pede so contagem somada; o endereco e interno do Power BI e pode mudar sem aviso."""
    base = 'https://wabi-south-central-us-e-primary-api.analysis.windows.net/public/reports/'
    painel = '952fc688-8b08-450d-ba43-35e63ab6f5dc'  # esta no endereco do painel, em ba.gov.br/ssp
    limite = 30000

    def _modelo(self):
        return _pedir(f'{self.base}{self.painel}/modelsAndExploration?preferReadOnlySession=true', self.base, None, self._cabecalhos())['models'][0]

    def _cabecalhos(self):
        return {'X-PowerBI-ResourceKey': self.painel, 'ActivityId': str(uuid.uuid4()), 'RequestId': str(uuid.uuid4()), 'Content-Type': 'application/json'}

    def versao(self, hoje):
        return self._modelo()['LastRefreshTime']

    def montar(self, hoje, pasta, cache):
        modelo, linhas = self._modelo(), []
        for ano in range(estados.DESDE['BA'], hoje.year + 1):
            linhas += ([ano, *l] for l in self._consultar(modelo, ano))
        return estados.montar('BA', estados.bahia(linhas), hoje)

    def _consultar(self, modelo, ano):
        coluna = lambda c: {'Column': {'Expression': {'SourceRef': {'Source': 'v'}}, 'Property': c}}
        nomes = ['MES', 'GR_NATUREZA', 'MUNICIPIOID', 'MARCA', 'MODELO', 'HORA']
        pedido = {
            'Version': 2, 'From': [{'Name': 'v', 'Entity': 'VEICULO', 'Type': 0}],
            'Select': [{**coluna(c), 'Name': c} for c in nomes] + [{'Aggregation': {'Expression': coluna('QUANT'), 'Function': 0}, 'Name': 'soma'}],
            'Where': [{'Condition': {'In': {'Expressions': [coluna(c)], 'Values': [[{'Literal': {'Value': v}}]]}}} for c, v in (('TIPO', "'Motocicleta'"), ('ANO', f'{ano}L'))],
        }
        ligacao = {'Primary': {'Groupings': [{'Projections': list(range(len(nomes) + 1))}]}, 'DataReduction': {'DataVolume': 4, 'Primary': {'Window': {'Count': self.limite}}}, 'Version': 1}
        corpo = {'version': '1.0.0', 'modelId': modelo['id'], 'queries': [{'Query': {'Commands': [{'SemanticQueryDataShapeCommand': {'Query': pedido, 'Binding': ligacao}}]}, 'ApplicationContext': {'DatasetId': modelo['dbName']}}]}
        r = _pedir(self.base + 'querydata?synchronous=true', self.base, json.dumps(corpo).encode(), self._cabecalhos())
        return ler_resposta(r['results'][0]['result']['data']['dsr']['DS'][0], self.limite)


def ler_resposta(ds, limite):
    """O Power BI nao repete o que e igual a linha de cima (R) e marca o vazio (Ø); texto vem por indice (DN)."""
    dicionarios, esquema, anterior, saida = ds.get('ValueDicts', {}), None, [], []
    for r in ds['PH'][0]['DM0']:
        esquema = r.get('S', esquema)
        valores, linha = iter(r.get('C', [])), []
        for i, s in enumerate(esquema):
            if r.get('R', 0) >> i & 1:
                v = anterior[i]
            elif r.get('Ø', 0) >> i & 1:
                v = None
            else:
                v = next(valores)
                if 'DN' in s and isinstance(v, int):
                    v = dicionarios[s['DN']][v]
            linha.append(v)
        anterior = linha
        saida.append(linha)
    if len(saida) >= limite or 'RT' in ds:
        raise RodadaRecusada(f'a resposta do painel da Bahia veio cortada em {len(saida)} linhas')
    return saida


FONTES = {'BR': Nacional, 'BA': Bahia, 'ES': EspiritoSanto, 'MG': Minas, 'MT': MatoGrosso, 'RR': Roraima}
A_MAO = {'MT'}  # o site devolve uma pagina no lugar do dado quando quem pede e o GitHub: roda so neste computador. O dado de la parou em 2024


def automaticas():
    return {uf: f for uf, f in FONTES.items() if uf not in A_MAO}


# ---------------------------------------------------------------- travas

def medir(uf, pacote):
    if uf == 'BR':
        return {'total': sum(sum(u['roubo'] + u['furto']) for u in pacote['ufs'].values()), 'ate': pacote['mes_final'], 'sem': 0}
    r = pacote['resumo']
    total = sum(r['totais'].values())
    return {'total': total, 'ate': r['mes_final'], 'sem': round(100 * r['sem_leitura'] / total) if total else 100}


def conferir(nova, antiga, aceitar=False):
    """Motivos para NAO trocar o dado desta fonte."""
    if not nova['total']:
        return ['veio sem nenhum caso']
    if not antiga or aceitar:
        return []
    motivos = []
    if nova['ate'] < antiga['ate']:
        motivos.append(f'o último mês voltou de {antiga["ate"]} para {nova["ate"]}')
    if nova['total'] < antiga['total'] * (1 - VARIACAO_MAXIMA):
        motivos.append(f'foi de {antiga["total"]} para {nova["total"]} casos (limite de 5%)')
    if nova['sem'] > antiga['sem'] + RECUO_DA_LEITURA:
        motivos.append(f'motos sem cilindrada lida: de {antiga["sem"]}% para {nova["sem"]}%')
    return motivos


# ---------------------------------------------------------------- rodada

def _tratamento():
    pasta = Path(__file__).parent
    return hashlib.sha256(b''.join((pasta / n).read_bytes() for n in ('brasil.py', 'planilha.py', 'motos.py', 'gerar.py', 'estados.py', 'nacional.py', 'lugares.json', 'frota.json'))).hexdigest()[:16]


def _uma(raiz, uf, fonte, controle, hoje, cache, aceitar):
    """Devolve a linha nova do controle; a fonte igual a da semana passada nao e nem baixada."""
    versao, tratamento, antiga = fonte.versao(hoje), _tratamento(), controle.get(uf)
    if antiga and versao and (versao, tratamento) == (antiga['versao'], antiga['tratamento']):
        print(f'{uf}: nada novo')
        return antiga
    with tempfile.TemporaryDirectory() as pasta:
        pacote = fonte.montar(hoje, pasta, cache)
    nova = medir(uf, pacote)
    motivos = conferir(nova, antiga, aceitar)
    if motivos:
        raise RodadaRecusada('; '.join(motivos))
    if uf != 'BR':
        conferir_saida(pacote)
    _gravar(raiz, {f'site/dados/{"brasil" if uf == "BR" else uf}.json': _json(pacote, separators=(',', ':'))})
    print(f'{uf}: dado trocado, {nova["total"]} casos até {nova["ate"]}')
    return {'versao': versao, 'tratamento': tratamento, **nova}


def rodar(raiz, hoje, fontes=FONTES, cache=None, aceitar=()):
    raiz = Path(raiz)
    ler_json = lambda nome: json.loads((raiz / nome).read_text(encoding='utf-8')) if (raiz / nome).is_file() else {}
    controle, conferido, falhou = ler_json(CONTROLE), ler_json('site/dados/fontes.json'), []
    for uf, fonte in fontes.items():
        try:
            controle[uf] = _uma(raiz, uf, fonte(), controle, hoje, cache, uf in aceitar)
            conferido[uf] = f'{hoje:%Y-%m-%d}'
            _gravar(raiz, {CONTROLE: _json(controle, indent=1), 'site/dados/fontes.json': _json(conferido, indent=1)})
        except Exception as erro:  # fronteira: a fonte que falha fica como estava, e as outras seguem
            falhou.append(uf)
            print(f'{uf}: FALHOU, ficou como estava. {type(erro).__name__}: {erro}')
    return 1 if falhou else 0


def main():
    p = argparse.ArgumentParser(description='Atualiza a base nacional e os estados do mapa')
    p.add_argument('--cache', help='pasta com os arquivos já baixados (dados)')
    p.add_argument('--automatica', action='store_true', help='só as fontes que respondem ao GitHub')
    p.add_argument('--aceitar', nargs='*', default=(), choices=[*FONTES, 'nenhuma'], help='fontes com a variação já conferida')
    a = p.parse_args()
    return rodar(Path(__file__).resolve().parent.parent, datetime.datetime.now(zoneinfo.ZoneInfo('America/Sao_Paulo')).date(), automaticas() if a.automatica else FONTES, cache=a.cache, aceitar=a.aceitar)


if __name__ == '__main__':
    sys.exit(main())
