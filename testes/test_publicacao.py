"""O que vai ao ar: biblioteca conferida, cabecalhos de seguranca, nada embutido na pagina, robo com permissao minima."""
import base64
import datetime
import functools
import hashlib
import http.server
import json
import re
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

import servir
from robo.atraso import atrasadas
from robo.biblioteca import falhas, versao
from robo.brasil import A_MAO, FONTES, automaticas
from robo.motos import dado_pessoal
from robo.municipios import LUGARES, NOMES

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / 'site'
# SHA-256 publicado pelo jsDelivr para maplibre-gl@6.21.0
BIBLIOTECA = {
    'maplibre-gl.mjs': 'TirmS4ldPngw+vtQsXo+9KEczWSOXdzHw11iY6TkuPE=',
    'maplibre-gl-worker.mjs': 'yo+GIOc8z7t2FiTJpUdzYwx+LP9s4dLbUoOagBqt26g=',
    'maplibre-gl.css': 'qQeYoZUwF3kOWQ9+G9Nf8QOopCY5cstHKQt4rfhvjCA=',
}
PUBLICO = {'index.html', 'estilo.css', 'app.js', 'mapa.js', 'filtros.js', 'icone.svg', 'previa.jpg', 'estados.json', 'dados/motos.json', 'dados/resumo.json', 'dados/verificacao.json',
           'dados/brasil.json', 'dados/fontes.json', 'dados/zonas-SP.json', 'dados/BA.json', 'dados/ES.json', 'dados/MG.json', 'dados/MT.json', 'dados/RR.json', 'mapa/LICENSE.txt', 'marca/logo-box1200.webp', 'marca/archivo.woff2', 'marca/OFL.txt', 'municipios.js'} | {f'mapa/{n}' for n in BIBLIOTECA} | {f'{pasta}{uf}.json' for pasta in ('contornos/', 'dados/mun-') for uf in LUGARES}


class Pagina(unittest.TestCase):
    def test_biblioteca_igual_a_publicada(self):
        for nome, esperado in BIBLIOTECA.items():
            with self.subTest(nome):
                self.assertEqual(base64.b64encode(hashlib.sha256((SITE / 'mapa' / nome).read_bytes()).digest()).decode(), esperado)

    def test_zonas_so_trazem_a_soma_de_quadrados_dentro_do_estado(self):
        z = json.loads((SITE / 'dados/zonas-SP.json').read_text(encoding='utf-8'))
        self.assertEqual(set(z), {'desde', 'ate', 'limite', 'noite', 'celulas'})
        self.assertEqual(z['ate'], json.loads((SITE / 'dados/resumo.json').read_text(encoding='utf-8'))['mes_final'])
        self.assertTrue(50 < len(z['celulas']) < 3000)
        for y, x, n in z['celulas']:
            self.assertTrue(-2540 <= y <= -1970 and -5320 <= x <= -4410 and n >= z['limite'] >= 5)

    def test_so_vai_ao_ar_o_que_esta_na_lista(self):
        achados = {p.relative_to(SITE).as_posix() for p in SITE.rglob('*') if p.is_file() and not p.name.startswith(('._', '.DS_Store'))}
        self.assertEqual(achados, PUBLICO)

    def test_nenhum_dado_com_cara_de_placa_ou_documento(self):
        def textos(v):
            if isinstance(v, str):
                yield v
            for w in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
                yield from textos(w)
        for caminho in (SITE / 'dados').glob('[!.]*.json'):
            suspeitos = [t for t in textos(json.loads(caminho.read_text(encoding='utf-8'))) if dado_pessoal(t)]
            self.assertEqual(len(suspeitos), 0, caminho.name)  # so a quantidade: o texto nao vai para o registro publico

    def test_nada_embutido_na_pagina(self):
        html = (SITE / 'index.html').read_text(encoding='utf-8')
        self.assertNotRegex(html, r'<style|\sstyle=|\son\w+=|javascript:')
        self.assertEqual(re.findall(r'<script[^>]*>([^<]*)</script>', html), [''])
        self.assertNotRegex(html, r'(src|href)="(https?:)?//')
        for nome in ('app.js', 'mapa.js', 'filtros.js', 'municipios.js'):
            self.assertNotRegex((SITE / nome).read_text(encoding='utf-8'), r'innerHTML|outerHTML|insertAdjacentHTML|setHTML|document\.write|\beval\(|new Function')


class Protecoes(unittest.TestCase):
    """O GitHub Pages nao aceita cabecalho proprio: a regra de seguranca vai dentro da pagina, antes de tudo o que ela carrega."""

    def test_regra_na_pagina(self):
        html = (SITE / 'index.html').read_text(encoding='utf-8')
        regra = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
        self.assertLess(regra.start(), re.search(r'<(link|script|img)\b', html).start())
        csp = dict(p.strip().split(' ', 1) for p in regra[1].split(';'))
        self.assertEqual((csp['default-src'], csp['script-src'], csp['style-src'], csp['worker-src'], csp['font-src']), ("'none'", "'self'", "'self'", "'self'", "'self'"))
        self.assertEqual(csp['connect-src'], "'self' https://tiles.openfreemap.org")
        self.assertEqual((csp['base-uri'], csp['form-action']), ("'none'",) * 2)
        self.assertIn('<meta name="referrer" content="no-referrer">', html)
        self.assertIn('<meta name="robots" content="noindex">', html)

    def test_servidor_daqui_entrega_os_modulos(self):
        servidor = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(servir.Pagina, directory=str(SITE)))
        threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        with urllib.request.urlopen(f'http://127.0.0.1:{servidor.server_port}/mapa/maplibre-gl-worker.mjs') as r:
            r.read()
            self.assertEqual((r.headers.get_all('Content-Type'), r.headers['Cache-Control']), (['text/javascript'], 'no-cache'))


class Robo(unittest.TestCase):
    texto = (RAIZ / '.github/workflows/atualizar.yml').read_text(encoding='utf-8')

    def test_acoes_fixadas_por_codigo(self):
        usos = re.findall(r'uses:\s*(\S+)', self.texto)
        self.assertTrue(usos)
        for uso in usos:
            self.assertRegex(uso, r'^actions/[a-z-]+@[0-9a-f]{40}$')

    def test_permissao_minima_e_limites(self):
        self.assertRegex(self.texto, r'(?m)^permissions: \{\}$')
        trabalhos = dict(zip(*[iter(re.split(r'(?m)^  (\w+):\n', self.texto.split('\njobs:\n')[1])[1:])] * 2))
        escreve = {nome: re.findall(r'(?m)^      (\w[\w-]*): write$', corpo) for nome, corpo in trabalhos.items()}
        self.assertEqual(escreve, {'atualizar': ['contents'], 'publicar': ['pages', 'id-token'], 'avisar': []})
        minutos = lambda recuo: [int(n) for n in re.findall(rf'(?m)^ {{{recuo}}}timeout-minutes: (\d+)', self.texto)]
        self.assertEqual(len(minutos(4)), len(trabalhos))
        self.assertEqual(len(minutos(8)), 2)  # uma fonte travada nao gasta o tempo da outra, nem o de publicar
        self.assertLess(sum(minutos(8)) + 5, minutos(4)[0])
        self.assertIn('cancel-in-progress: false', self.texto)
        self.assertNotIn('secrets.', self.texto)
        self.assertNotRegex(self.texto, r'pull_request|run:[^\n]*\$\{\{')

    def test_ordem_dos_passos(self):
        ordem = ['unittest discover', 'robo.atualizar', 'robo.brasil', 'python3 -m unittest testes.test_publicacao', 'git add site/dados robo/controle.json robo/controle-brasil.json', 'git -c user.name', 'git push', 'upload-pages-artifact@',
                 'deploy-pages@', 'robo.biblioteca', 'robo.atraso']
        self.assertEqual(sorted(ordem, key=self.texto.index), ordem)

    def test_fonte_fora_do_ar_nao_tira_o_mapa_do_ar_mas_avisa(self):
        self.assertEqual(self.texto.count('continue-on-error: true'), 2)
        self.assertIn("cron: '17 9 * * 1-5'", self.texto)
        self.assertRegex(self.texto.split('  avisar:')[1], r'ref: main\b')  # o commit do robo, e nao o que disparou a rodada

    def test_so_avisa_de_fonte_parada_ha_dias(self):
        with tempfile.TemporaryDirectory() as d:
            dados = Path(d, 'site/dados')
            dados.mkdir(parents=True)
            datas = {uf: '2026-12-14' for uf in FONTES}
            grava = lambda sp, fontes: (dados.joinpath('verificacao.json').write_text(json.dumps({'verificado_em': sp})), dados.joinpath('fontes.json').write_text(json.dumps(fontes)))
            hoje = datetime.date(2026, 12, 24)
            grava('2026-12-14', datas)
            self.assertEqual(atrasadas(d, hoje), {})
            grava('2026-12-13', {**datas, 'BA': '2026-11-01'})
            self.assertEqual(atrasadas(d, hoje), {'SP': '2026-12-13', 'BA': '2026-11-01'})
            del datas['RR']
            grava('2026-12-24', datas)
            self.assertEqual(atrasadas(d, hoje), {'RR': 'nunca'})
            grava('2026-12-24', {**datas, 'RR': '2026-12-24', 'MT': '2026-01-01'})
            self.assertEqual(atrasadas(d, hoje), {})  # conferida a mao: nao e do robo

    def test_fonte_que_recusa_o_github_fica_fora_do_robo_e_a_pagina_diz(self):
        self.assertIn('python3 -m robo.brasil --automatica', self.texto)
        self.assertEqual(automaticas().keys(), FONTES.keys() - A_MAO)
        na_pagina = re.search(r"const A_MAO = \[(.*?)\]", (SITE / 'app.js').read_text(encoding='utf-8'))[1]
        self.assertEqual(set(re.findall(r'\w+', na_pagina)), A_MAO)

    def test_toda_fonte_do_robo_pode_ser_liberada_a_mao(self):
        opcoes = re.search(r"options: \[(.*?)\]", self.texto)[1]
        self.assertEqual(set(re.findall(r'\w+', opcoes)), {'nenhuma', *automaticas()})

    def test_arquivo_por_municipio_so_tem_o_combinado(self):
        for uf in LUGARES:
            p = json.loads((SITE / f'dados/mun-{uf}.json').read_text(encoding='utf-8'))
            self.assertEqual(p.keys(), {'uf', 'unidade', 'gerado_em', 'inicio', 'mes_final', 'frota_em', 'base', 'sem_municipio', 'cidades', 'texto'}, uf)
            self.assertEqual({c[0]: c[1] for c in p['cidades']}, {c: nome for c, (nome, _, _) in LUGARES[uf].items()}, uf)
            self.assertTrue(all(len(c) == 7 and all(v is None or isinstance(v, int) for v in c[2:]) for c in p['cidades']), uf)
            self.assertEqual(sum('municípios' in t for t in p['texto']) > 0, uf in NOMES)

    def test_versao_da_biblioteca(self):
        self.assertEqual(versao(), '6.21.0')
        self.assertEqual((falhas({}), falhas({'vulns': [{'id': 'GHSA-inventada'}]})), ([], ['GHSA-inventada']))


if __name__ == '__main__':
    unittest.main()
