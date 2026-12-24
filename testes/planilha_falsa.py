"""Monta um XLSX minusculo, com dado inventado, no mesmo formato do arquivo da SSP-SP."""
import html
import zipfile

COLUNAS = [
    "NOME_DELEGACIA", "ANO_BO", "NUM_BO", "CONT_VEICULO", "DATA_OCORRENCIA_BO", "HORA_OCORRENCIA", "DESCR_PERIODO",
    "NOME_MUNICIPIO_CIRC", "LOGRADOURO", "LATITUDE", "LONGITUDE", "DESCR_OCORRENCIA_VEICULO", "DESCR_TIPO_VEICULO",
    "DESCR_MARCA_VEICULO", "ANO_FABRICACAO", "PLACA_VEICULO", "NUMERO_LOGRADOURO",
]
BASE = {
    "NOME_DELEGACIA": "DELEGACIA INVENTADA", "ANO_BO": "2025", "NUM_BO": "1", "CONT_VEICULO": "1",
    "DATA_OCORRENCIA_BO": "45667", "HORA_OCORRENCIA": "0.8333", "DESCR_PERIODO": "NULL", "NOME_MUNICIPIO_CIRC": "S.PAULO",
    "LOGRADOURO": "RUA INVENTADA", "LATITUDE": "-23.5512", "LONGITUDE": "-46.6334", "DESCR_OCORRENCIA_VEICULO": "Roubado",
    "DESCR_TIPO_VEICULO": "MOTOCICLO", "DESCR_MARCA_VEICULO": "HONDA/CB 500X", "ANO_FABRICACAO": "2022",
    "PLACA_VEICULO": "ZZZ0Z00", "NUMERO_LOGRADOURO": "99999",
}


def linha(**muda):
    return {**BASE, **muda}


def _letra(i):
    return chr(65 + i)


def escrever(caminho, linhas, colunas=COLUNAS):
    textos, indice = [], {}

    def celula(col, n, valor):
        ref = f'{_letra(col)}{n}'
        try:
            float(valor)
            return f'<c r="{ref}"><v>{valor}</v></c>'
        except ValueError:
            if valor not in indice:
                indice[valor] = len(textos)
                textos.append(valor)
            return f'<c r="{ref}" s="1" t="s"><v>{indice[valor]}</v></c>'

    corpo = [''.join(celula(i, 1, c) for i, c in enumerate(colunas))]
    corpo += [''.join(celula(i, n, l[c]) for i, c in enumerate(colunas) if l.get(c)) for n, l in enumerate(linhas, 2)]
    folha = '<worksheet><sheetData>' + ''.join(f'<row r="{n}">{c}</row>' for n, c in enumerate(corpo, 1)) + '</sheetData></worksheet>'
    with zipfile.ZipFile(caminho, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('xl/worksheets/sheet1.xml', '<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Metodologia</t></is></c></row></sheetData></worksheet>')
        z.writestr('xl/worksheets/sheet3.xml', folha)
        z.writestr('xl/sharedStrings.xml', '<sst>' + ''.join(f'<si><t>{html.escape(t)}</t></si>' for t in textos) + '</sst>')


def planilha(caminho, linhas, embutido=False):
    """Uma aba so, primeira linha de cabecalho; com "embutido" o texto vem dentro da celula, como na base nacional."""
    textos = [] if embutido else sorted({v for l in linhas for v in l if v and not v.isdigit()})

    def celula(col, n, valor):
        ref = f'{_letra(col)}{n}'
        if valor.isdigit():
            return f'<c r="{ref}"><v>{valor}</v></c>'
        if embutido:
            return f'<c r="{ref}" t="inlineStr"><is><t>{html.escape(valor)}</t></is></c>'
        return f'<c r="{ref}" t="s"><v>{textos.index(valor)}</v></c>'

    folha = ''.join(f'<row r="{n}">{"".join(celula(i, n, v) for i, v in enumerate(l) if v)}</row>' for n, l in enumerate(linhas, 1))
    with zipfile.ZipFile(caminho, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet><sheetData>{folha}</sheetData></worksheet>')
        z.writestr('xl/sharedStrings.xml', '<sst>' + ''.join(f'<si><t>{html.escape(t)}</t></si>' for t in textos) + '</sst>')
