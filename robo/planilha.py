"""Le planilha XLSX linha a linha, so com a biblioteca padrao.

Placa, numero da casa e CEP existem na fonte de Sao Paulo e nunca saem daqui: so as colunas pedidas sao lidas.
"""
import codecs
import html
import re
import zipfile

COLUNAS = frozenset("""NOME_DELEGACIA ANO_BO NUM_BO CONT_VEICULO DATA_OCORRENCIA_BO HORA_OCORRENCIA DESCR_PERIODO
NOME_MUNICIPIO_CIRC LOGRADOURO LATITUDE LONGITUDE DESCR_OCORRENCIA_VEICULO DESCR_TIPO_VEICULO DESCR_MARCA_VEICULO
ANO_FABRICACAO""".split())
_CELULA = re.compile(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
_VALOR = re.compile(r'<v>(.*?)</v>|<t[^>]*>(.*?)</t>', re.S)
_PEDACO = 16_000_000


class ColunaFaltando(Exception):
    pass


def ler(caminho, colunas=COLUNAS, marca='NUM_BO', so_com=()):
    """Entrega um dicionario por linha, so com as colunas permitidas. "marca" e um nome que so a linha de cabecalho tem;
    com "so_com", as linhas sem nenhum desses textos sao puladas sem abrir (a base nacional tem 800 mil)."""
    with zipfile.ZipFile(caminho) as z:
        textos = _textos(z)
        abas = [i for i in z.infolist() if i.filename.startswith('xl/worksheets/sheet')]
        aba = max(abas, key=lambda i: i.file_size)  # as abas menores sao metodologia e dicionario
        procurados = [f'<v>{i}</v>' for i, t in enumerate(textos) if t.strip() in so_com] + [f'>{html.escape(t)}<' for t in so_com]  # por indice ou escrito na celula
        nomes = None
        for linha in _linhas(z, aba):
            if nomes and so_com and not any(p in linha for p in procurados):
                continue
            celulas = {col: _valor(atrib, corpo, textos) for col, atrib, corpo in _CELULA.findall(linha)}
            if nomes is None:
                if marca in celulas.values():
                    nomes = _cabecalho(celulas, caminho, colunas)
                continue
            yield {nome: celulas.get(col, '') for col, nome in nomes.items()}
        if nomes is None:
            raise ColunaFaltando(f'{caminho}: linha de cabecalho com {marca} nao encontrada')


def _cabecalho(celulas, caminho, colunas):
    nomes = {}
    for col, nome in celulas.items():
        if nome in colunas and nome not in nomes.values():
            nomes[col] = nome
    faltam = sorted(set(colunas) - set(nomes.values()))
    if faltam:
        raise ColunaFaltando(f'{caminho}: faltam as colunas {", ".join(faltam)}')
    return nomes


def _textos(z):
    try:
        xml = z.read('xl/sharedStrings.xml').decode('utf8')
    except KeyError:
        return []
    return [html.unescape(''.join(re.findall(r'<t[^>]*>(.*?)</t>', si, re.S))) for si in re.findall(r'<si>(.*?)</si>', xml, re.S)]


def _linhas(z, aba):
    decodifica = codecs.getincrementaldecoder('utf8')().decode
    resto = ''
    with z.open(aba) as f:
        while pedaco := f.read(_PEDACO):
            partes = (resto + decodifica(pedaco)).split('</row>')
            resto = partes.pop()
            yield from partes


def _valor(atributos, corpo, textos):
    m = _VALOR.search(corpo or '')
    if not m:
        return ''
    v = m.group(1) if m.group(1) is not None else m.group(2)
    return (textos[int(v)] if 't="s"' in atributos else html.unescape(v)).strip()
