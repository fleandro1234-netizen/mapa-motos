"""Quebra o codigo de proposito e exige que os testes acusem. Uso: python3 -m testes.sabotar"""
import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# (arquivo, trecho certo, trecho sabotado, comando de teste)
PY = [sys.executable, '-m', 'unittest', '-q']
BR = PY + ['testes.test_brasil']
JS = ['node', '--test', 'testes/filtros.test.js']
MU = PY + ['testes.test_municipios']
MJ = ['node', '--test', 'testes/municipios.test.js']
ZO = PY + ['testes.test_zonas']
CASOS = [
    ('robo/zonas.py', "m.tipo == 'roubo' and ", "", ZO),
    ('robo/zonas.py', "n >= LIMITE", "n > LIMITE", ZO),
    ('robo/zonas.py', "_somar_meses(fim, -23)", "_somar_meses(fim, -24)", ZO),
    ('robo/zonas.py', "<= f'{m.data:%Y-%m}' <= fim]", "<= f'{m.data:%Y-%m}']", ZO),
    ('robo/zonas.py', "for m in roubos if m.periodo != 'sem']", "for m in roubos]", ZO),
    ('robo/zonas.py', "('noite', 'madrugada')", "('noite',)", ZO),
    ('robo/atualizar.py', "'zonas.py', 'cidades.json'", "'cidades.json'", PY + ['testes.test_robo']),
    ('robo/municipios.py', "perdidos += n * (c not in lugares)", "perdidos += 0", MU),
    ('robo/municipios.py', "if desde <= k[2] <= f'{hoje:%Y-%m}'", "if desde <= k[2]", MU),
    ('robo/gerar.py', "if m < f'{hoje:%Y-%m}')", "if m <= f'{hoje:%Y-%m}')", MU),
    ('robo/gerar.py', "if m < f'{hoje:%Y-%m}')", "if m <= f'{hoje:%Y-%m}')", BR),
    ('robo/municipios.py', "<= min(fins))", "<= max(fins))", MU),
    ('robo/brasil.py', "if estranhos := [n for n, ano in achados.items() if not ano]:", "if False:", MU),
    ('robo/brasil.py', "if n.startswith('indicadores-criminais')}", "if n.startswith('indicadores-criminais-de')}", MU),
    ('site/municipios.js', "ordem(b.n) - ordem(a.n)", "b.n - a.n", MJ),
    ('site/filtros.js', "ordem(b.n) - ordem(a.n)", "b.n - a.n", JS),
    ('site/filtros.js', "ordem(b[1]) - ordem(a[1])", "b[1] - a[1]", JS),
    ('site/municipios.js', "simples(m.nome) === q ? 0 : ", "", MJ),
    ('robo/gerar.py', " and f'{d:%Y-%m}' < f'{hoje:%Y-%m}')", ")", PY + ['testes.test_gerar']),
    ('robo/municipios.py', "for _, _, data in do_tipo], hoje))", "for _, _, data in do_tipo]))", MU),
    ('site/municipios.js', "&& (!uf || m.uf === uf.toUpperCase())", "", MJ),
    ('site/municipios.js', "\\u036f'’`]", "\\u036f]", MJ),
    ('site/municipios.js', ".replace(/[-\\s]+/g, ' ')", "", MJ),
    ('robo/municipios.py', "compara = desde <= antes[0]", "compara = True", MU),
    ('robo/municipios.py', "for k in (0, 12))", "for k in (0, 11))", MU),
    ('robo/municipios.py', "[unidade == 'motos'],", "[0],", MU),
    ('robo/municipios.py', "if c[2] and c[3] + c[4] >= BASE_MINIMA}", "if c[2] and c[3] + c[4]}", MU),
    ('robo/municipios.py', "if total != {t: do_mes[t] for t in colunas}:", "if False:", MU),
    ('robo/municipios.py', "if f'{data:%Y-%m}' <= min(fins))", ")", MU),
    ('robo/municipios.py', "_OUTRO_NOME.get((uf, chave), '')", "''", MU),
    ('robo/municipios.py', "d['Municípios'].upper() == 'TOTAL RS'", "d['Municípios'] == 'Total RS'", MU),
    ('robo/brasil.py', "if not m or m[1].lower() not in municipios.MESES:", "if not m:\n                continue\n            if False:", MU),
    ('robo/brasil.py', "pacote.pop('municipios', None)", "pacote.get('municipios')", BR),
    ('robo/brasil.py', "return {'total': pacote['municipios']['base'],", "return {'total': 1,", BR),
    ('site/municipios.js', "firme: n >= FIRME", "firme: true", MJ),
    ('site/municipios.js', "firmes.length * 0.95", "firmes.length", MJ),
    ('site/municipios.js', "if (poucos(m.n)) return MENOS_DE_5;", "", MJ),
    ('site/municipios.js', "const APAGADA = '#2c1d06'", "const APAGADA = '#161616'", MJ),
    ('site/municipios.js', "if (poucos(m.n)) return [`Menos de 5 casos ${quando}`];", "", MJ),
    ('site/municipios.js', "Math.min(1, m.taxa / teto)", "m.taxa / teto", MJ),
    ('site/municipios.js', "(!uf || COM_MUNICIPIO.includes(uf))", "true", MJ),
    ('site/municipios.js', "roubosAntes === null ? null : ", "", MJ),
    ('site/municipios.js', "frota ? (n * 10000) / frota : null", "(n * 10000) / frota", MJ),
    ('robo/motos.py', '150 if ano >= 2017 else 998', '998', PY + ['testes.test_motos']),
    ('robo/motos.py', 'if not tipo or', 'if', PY + ['testes.test_motos']),
    ('robo/motos.py', 'if chave not in vistas', 'if True', PY + ['testes.test_motos']),
    ('robo/motos.py', "startswith('VEDA')", "startswith('NUNCA')", PY + ['testes.test_motos']),
    ('robo/gerar.py', 'motos.keys() - LISTAS - COLUNAS', 'set()', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'if n > len(motos) / 100:', 'if False:', PY + ['testes.test_gerar']),
    ('robo/gerar.py', '_ultimo_com_volume(fins, 1 / 2)', 'max(fins)', PY + ['testes.test_gerar']),
    ('robo/gerar.py', '_ultimo_com_volume(collections.Counter(datas), 1 / 4)', 'max(datas)', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'calendar.monthrange(d.year, d.month)[1] - 5', '26', PY + ['testes.test_gerar']),
    ('robo/gerar.py', '    linhas.sort(', '    list(linhas).sort(', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'if anterior < BASE_MINIMA:', 'if anterior == 0:', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'm.data.year >= primeiro and ', '', PY + ['testes.test_gerar']),
    ('robo/atualizar.py', '    if motivos:\n', '    if False:\n', PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'if destino.stat().st_size != tamanho:', 'if False:', PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'if not url.startswith(base):', 'if False:', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "novo['anos'].keys() & anterior['anos'].keys()", "anterior['anos'].keys()", PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'if int(ano) > corte', 'if False', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "anterior.get('tratamento') == tratamento", 'True', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "fechado = a['ate'] == f'{ano}-12'", 'fechado = True', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "if n['ate'] < a['ate']:", 'if False:', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "'com_local': 'motos com local', ", '', PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'if a[f] < minimo', 'if False', PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'if n >= MES_CHEIO', 'if n', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "a['motos'] * COM_DATA_MINIMO", '0', PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'http.client.HTTPException, DownloadCortado', '', PY + ['testes.test_robo']),
    ('robo/atualizar.py', 'for espera in ESPERAS:', 'for espera in ():', PY + ['testes.test_robo']),
    ('robo/atualizar.py', '_exigir_base(resposta.url, base)', 'pass', PY + ['testes.test_robo']),
    ('robo/atualizar.py', "raise RodadaRecusada(f'planilha fora do formato", "continue; (f'planilha fora do formato", PY + ['testes.test_robo']),
    ('robo/atualizar.py', '        except OSError:\n            for destino', '        except KeyError:\n            for destino', PY + ['testes.test_robo']),
    ('robo/planilha.py', 'if faltam:', 'if False:', PY + ['testes.test_motos']),
    ('site/filtros.js', '{ semLocal += quantas; continue; }', '{ continue; }', JS),
    ('site/filtros.js', "n < MINIMO_POR_AREA ? 'menos de 5'", "false ? 'menos de 5'", JS),
    ('site/filtros.js', "(esconder ? 'oculto' : numero(v))", '(poucos(v) && v ? rotulo(v) : numero(v))', JS),
    ('site/filtros.js', '(m.tipo[i] === roubo)', '0', JS),
    ('site/mapa.js', 'Math.max(a.n, 4)', 'a.n', JS),
    ('site/filtros.js', 'opcoes[campo].includes(v)', 'v', JS),
    ('site/filtros.js', 'modelo === v && marca === f.marca', 'modelo === v', JS),
    ('site/filtros.js', 'anterior < BASE_MINIMA ||', '', JS),
    ('site/filtros.js', '|| (atual > 0 && poucos(atual))', '', JS),
    ('site/index.html', "script-src 'self'", "script-src 'self' 'unsafe-inline'", PY + ['testes.test_publicacao']),
    ('.github/workflows/atualizar.yml', '      contents: read', '      contents: write', PY + ['testes.test_publicacao']),
    ('.github/workflows/atualizar.yml', 'robo/controle.json robo/controle-brasil.json', 'robo/controle.json', PY + ['testes.test_publicacao']),
    ('robo/nacional.py', 'if faltam:', 'if False:', BR),
    ('robo/nacional.py', 'if estranhas:', 'if False:', BR),
    ('robo/nacional.py', "if d['evento'] in EVENTOS:", "if True:", BR),
    ('robo/nacional.py', 'if sem_informar(mes) <= PODEM_FALTAR', '', BR),
    ('robo/nacional.py', 'PODEM_FALTAR = 2', 'PODEM_FALTAR = 0', BR),
    ('robo/nacional.py', 'MES_CHEIO = 0.75', 'MES_CHEIO = 0.6', BR),
    ('robo/nacional.py', 'normal = min(', 'normal = max(', BR),
    ('robo/nacional.py', 'normal >= BASE_DO_ALERTA and v[i] < normal / 2', 'False', BR),
    ('robo/nacional.py', "if uf not in dados['alertas']", '', BR),
    ('robo/nacional.py', '    if avisados:\n', '    if False:\n', BR),
    ('robo/municipios.py', 'MES_CHEIO = 0.7', 'MES_CHEIO = 0.5', BR),
    ('robo/municipios.py', 'MES_CHEIO = 0.7', 'MES_CHEIO = 0.9', BR),
    ('robo/gerar.py', 'max(0, i - 12):i', '0:i', BR),
    ('robo/gerar.py', "dado_pessoal(' '.join(nome)) or ", '', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'or grupos[c].total() < RARO and ', 'or False and ', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'c not in reconhecidos or texto_livre and', 'texto_livre and', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'c not in reconhecidos or texto_livre and', 'c not in reconhecidos or', PY + ['testes.test_gerar']),
    ('robo/gerar.py', 'or texto_livre and any(comum[p] < RARO for p in palavras[c])', '', PY + ['testes.test_gerar']),
    ('robo/estados.py', ', texto_livre=True', '', BR),
    ('robo/motos.py', '|9\\d{4}\\W?\\d{4}', '', PY + ['testes.test_gerar']),
    ('robo/motos.py', '|\\d\\d\\W\\d\\d)', ')', PY + ['testes.test_gerar']),
    ('robo/gerar.py', "c[0] != 'Outra' and ", '', PY + ['testes.test_gerar']),
    ('robo/gerar.py', '    if suspeitos:\n', '    if False:\n', PY + ['testes.test_gerar']),
    ('robo/motos.py', 'antiga or _PLACA_NOVA', '_PLACA_NOVA', PY + ['testes.test_gerar']),
    ('robo/motos.py', 'or _PLACA_NOVA.search(t) ', '', PY + ['testes.test_gerar']),
    ('robo/motos.py', ' or _CHASSI_OU_DOCUMENTO.search(t)', '', PY + ['testes.test_gerar']),
    ('robo/motos.py', 'or not 900 <= int(numeros) <= 2500 ', '', PY + ['testes.test_gerar']),
    ('robo/motos.py', "if not marca and _SEM_NOME", "if False and _SEM_NOME", PY + ['testes.test_gerar']),
    ('robo/brasil.py', "f'{url} {quando}'", 'url', BR),
    ('robo/brasil.py', 'raise DownloadCortado(f\'no lugar', 'raise ValueError(f\'no lugar', BR),
    ('robo/brasil.py', "('brasil.py', ", '(', BR),
    ('.github/workflows/atualizar.yml', '          ref: main', '          ref: outro', PY + ['testes.test_publicacao']),
    ('robo/brasil.py', "A_MAO = {'MT'}", 'A_MAO = set()', PY + ['testes.test_publicacao']),
    ('robo/brasil.py', 'if uf not in A_MAO', '', PY + ['testes.test_publicacao']),
    ('robo/atraso.py', '> LIMITE', '> 9 * LIMITE', PY + ['testes.test_publicacao']),
    ('robo/atraso.py', '> LIMITE', '>= LIMITE', PY + ['testes.test_publicacao']),
    ('robo/atraso.py', "d == 'nunca' or ", "d != 'nunca' and ", PY + ['testes.test_publicacao']),
    ('.github/workflows/atualizar.yml', '    timeout-minutes: 30\n', '    timeout-minutes: 20\n', PY + ['testes.test_publicacao']),
    ('.github/workflows/atualizar.yml', '          python3 -m unittest testes.test_publicacao\n', '', PY + ['testes.test_publicacao']),
    ('robo/nacional.py', 'esperados[12:]', 'esperados[11:]', BR),
    ('robo/planilha.py', " + [f'>{html.escape(t)}<' for t in so_com]", '', BR),
    ('robo/estados.py', 'or chave in vistos', '', BR),
    ('robo/estados.py', "and int(d['Ano Fato']) >= DESDE['MG']", '', BR),
    ('robo/estados.py', "if d['Subgrupo Objeto'].upper() in MOTOS:", 'if True:', BR),
    ('robo/municipios.py', 'if perdidos > base * FORA_DA_LISTA:', 'if False:', BR),
    ('robo/estados.py', "<= c.mes <= f'{hoje:%Y-%m}'", '<= c.mes', BR),
    ('robo/estados.py', "'n': [soma[l] for l in linhas]", "'n': [1 for l in linhas]", BR),
    ('robo/gerar.py', "m['n'][i] if 'n' in m else 1", '1', BR),
    ('robo/gerar.py', '-01\' > antes_ini:', "-01' > 'zzz':", BR),
    ('robo/brasil.py', "if len(saida) >= limite or 'RT' in ds:", 'if False:', BR),
    ('robo/brasil.py', 'if len(achados) == 2:', 'if achados:', BR),
    ('robo/brasil.py', 'if hoje.month > 2', 'if True', BR),
    ('robo/brasil.py', "if nova['ate'] < antiga['ate']:", 'if False:', BR),
    ('robo/brasil.py', "if nova['sem'] > antiga['sem'] + RECUO_DA_LEITURA:", 'if False:', BR),
    ('robo/brasil.py', 'except Exception as erro:', 'except KeyError as erro:', BR),
    ('robo/brasil.py', '    if motivos:\n', '    if False:\n', BR),
    ('robo/brasil.py', "campos = 'natureza_ocorrencia", "campos = 'placa,natureza_ocorrencia", BR),
    ('site/filtros.js', 'n += peso(m, i);', 'n++;', JS),
    ('site/filtros.js', 'if (`${primeiroAno}-01` > antesIni)', 'if (false)', JS),
    ('site/filtros.js', 'v / passo - 0.5', 'v / passo', JS),
    ('site/filtros.js', 'siglas.includes(uf) ? uf', 'uf ? uf', JS),
    ('.github/workflows/atualizar.yml', '@3d3c42e5aac5ba805825da76410c181273ba90b1', '@v7', PY + ['testes.test_publicacao']),
    ('.github/workflows/atualizar.yml', '          git push\n', '', PY + ['testes.test_publicacao']),
    ('site/mapa/maplibre-gl.css', '.maplibregl-map', '.outra-coisa', PY + ['testes.test_publicacao']),
]


def rodar(base, comando, arquivo=None, certo=None, errado=None):
    """Roda o teste numa copia do projeto, com ou sem a troca. O projeto de verdade nao e tocado."""
    with tempfile.TemporaryDirectory() as d:
        copia = Path(shutil.copytree(base, Path(d, 'p'), copy_function=os.link))  # ligacao, nao copia: rapido
        if arquivo:
            alvo = copia / arquivo
            texto = alvo.read_text(encoding='utf-8').replace(certo, errado, 1)
            alvo.unlink()  # solta a ligacao antes de escrever, para nao sabotar o original
            alvo.write_text(texto, encoding='utf-8')
        return subprocess.run(comando, cwd=copia, capture_output=True, timeout=120).returncode == 0


def sabotar(base, caso):
    arquivo, certo, errado, comando = caso
    if certo not in (base / arquivo).read_text(encoding='utf-8'):
        return False, f'TRECHO NAO ENCONTRADO  {arquivo}: {certo}'
    acusou = not rodar(base, comando, arquivo, certo, errado)
    return acusou, f'{"ok, o teste acusou" if acusou else "PASSOU SABOTADO   "}  {arquivo} | {certo.strip()} -> {errado.strip()}'


def main():
    comandos = {tuple(c[3]) for c in CASOS}
    with tempfile.TemporaryDirectory() as d, concurrent.futures.ThreadPoolExecutor(4) as ex:
        base = Path(d, 'base')
        for parte in ('robo', 'site', 'testes', '.github', 'servir.py'):
            origem, destino = RAIZ / parte, base / parte
            destino.parent.mkdir(exist_ok=True)
            if origem.is_dir():
                shutil.copytree(origem, destino, ignore=shutil.ignore_patterns('._*', '__pycache__'))
            else:
                shutil.copy(origem, destino)
        inteiros = dict(zip(comandos, ex.map(lambda c: rodar(base, list(c)), comandos)))
        if not all(inteiros.values()):  # teste que ja falha sem sabotagem nao prova nada
            print('JA FALHAM SEM SABOTAGEM:', [c[-1] for c, ok in inteiros.items() if not ok])
            return 1
        saidas = list(ex.map(lambda c: sabotar(base, c), CASOS))
    for _, frase in saidas:
        print(frase)
    falhou = sum(not ok for ok, _ in saidas)
    print(f'{len(CASOS) - falhou} de {len(CASOS)} sabotagens acusadas')
    return falhou


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
