import contextlib
import datetime
import functools
import hashlib
import http.server
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

from robo import atualizar
from robo.atualizar import EnderecoRecusado, RodadaRecusada, alvos, conferir, medir, rodar
from robo.motos import Moto
from testes.planilha_falsa import COLUNAS, escrever, linha

HOJE = datetime.date(2026, 11, 26)
SERIAL = {ano: str((datetime.date(ano, 10, 31) - datetime.date(1899, 12, 30)).days) for ano in (2024, 2025, 2026, 2027)}


def indice(anos, prefixo='assets/'):
    return {'data': [{'nome': 'Celulares subtraídos', 'lista': [{'periodo': '2026', 'arquivo': 'assets/Celulares_2026.xlsx'}]},
                     {'nome': 'Veículos subtraídos', 'lista': [{'periodo': str(a), 'arquivo': f'{prefixo}VeiculosSubtraidos_{a}.xlsx'} for a in anos]}]}


def situacao(sem_leitura=0, muda=None, **anos):
    """a2025=(1000, '2025-12'): 1.000 motos em cada contagem; muda={'2025': {'com_local': 0}} troca uma delas."""
    return {'sem_leitura': sem_leitura, 'anos': {a[1:]: {'motos': n, 'grandes': n, 'com_local': n, 'com_data': n, 'mes_local': 80, 'mes_leitura': 98, 'ate': ate, **(muda or {}).get(a[1:], {})}
                                                 for a, (n, ate) in anos.items()}}


class Alvos(unittest.TestCase):
    def test_tres_mais_recentes(self):
        self.assertEqual([a for a, _ in alvos(indice([2026, 2025, 2024, 2023]))], [2026, 2025, 2024])
        self.assertEqual(alvos(indice([2026]))[0][1], 'https://www.ssp.sp.gov.br/assets/VeiculosSubtraidos_2026.xlsx')

    def test_endereco_de_fora_e_recusado(self):
        for ruim in ('https://exemplo.test/', '//exemplo.test/', 'http://www.ssp.sp.gov.br/'):
            with self.subTest(ruim=ruim), self.assertRaises(EnderecoRecusado):
                alvos(indice([2026], ruim))


    def test_nome_de_arquivo_diferente_para_o_robo(self):
        for periodo, arquivo in (('2027', 'VeiculosSubtraidos_2027_v2.xlsx'), ('2027 parcial', 'VeiculosSubtraidos_2027.xlsx'), ('2027', 'VeiculosSubtraidos_2026.xlsx')):
            i = indice([2026, 2025, 2024])
            i['data'][1]['lista'].insert(0, {'periodo': periodo, 'arquivo': f'assets/{arquivo}'})
            with self.subTest(arquivo=arquivo), self.assertRaisesRegex(RodadaRecusada, 'formato'):
                alvos(i)


class Travas(unittest.TestCase):
    cheio, parcial = '2025-12', '2026-10'

    def test_variacao(self):
        casos = [((1000, 940), True), ((1000, 960), False), ((1000, 1060), True), ((1000, 1040), False)]
        for (antes, depois), reprova in casos:
            with self.subTest(antes=antes, depois=depois):
                self.assertEqual(bool(conferir(situacao(a2025=(depois, self.cheio)), situacao(a2025=(antes, self.cheio)))), reprova)

    def test_ano_corrente_pode_crescer_mas_nao_cair(self):
        self.assertEqual(conferir(situacao(a2026=(700, '2026-11')), situacao(a2026=(500, self.parcial))), [])
        self.assertEqual(len(conferir(situacao(a2026=(400, '2026-11')), situacao(a2026=(500, self.parcial)))), 4)  # uma por contagem

    def test_virada_do_ano_compara_so_anos_em_comum(self):
        antes = situacao(a2024=(9, '2024-12'), a2025=(1000, self.cheio), a2026=(900, '2026-11'))
        self.assertEqual(conferir(situacao(a2025=(1000, self.cheio), a2026=(990, '2026-12'), a2027=(5, '2027-01')), antes), [])

    def test_cada_contagem_tem_a_trava(self):
        antes = situacao(a2025=(1000, self.cheio), a2026=(900, self.parcial))
        for contagem in ('motos', 'grandes', 'com_local', 'com_data'):
            for ano, valor in (('2025', 940), ('2025', 1060), ('2026', 850)):
                with self.subTest(contagem=contagem, ano=ano, valor=valor):
                    novo = situacao(muda={ano: {contagem: valor}}, a2025=(1000, self.cheio), a2026=(900, self.parcial))
                    self.assertRegex(' '.join(conferir(novo, antes)), f'{ano}: foi de')
                    self.assertEqual(conferir(novo, antes, aceitar=True), [])
            zerado = situacao(muda={'2026': {contagem: 0}}, a2025=(1000, self.cheio), a2026=(900, self.parcial))
            self.assertRegex(conferir(zerado, None)[0], '2026: nenhuma')
            self.assertTrue(conferir(zerado, antes, aceitar=True))

    def test_mes_novo_com_defeito_nao_se_esconde_no_total(self):
        def lote(mes, n, **muda):
            return [Moto(**{**dict(tipo='roubo', modelo='HONDA/CB 500X', cc=500, cidade='S.PAULO', lat=-23.5, lon=-46.6, data=datetime.date(2026, mes, 1 + i % 28), periodo='noite'), **muda}) for i in range(n)]
        hoje, base = datetime.date(2026, 11, 26), lote(9, 5000)
        for nome, novas, aviso in (('sem local', lote(10, 400, lat=None, lon=None), 'com local'), ('sem leitura', lote(10, 400, cc=None), 'cilindrada'), ('sem data', lote(10, 400, data=None), 'com data')):
            with self.subTest(nome):
                novo = {'anos': {'2026': medir(base + novas, 2026, hoje)}, 'sem_leitura': 0}
                self.assertRegex(' '.join(conferir(novo, None)), aviso)
                self.assertEqual(conferir(novo, None, aceitar=True), [])
        # normal: 7 de cada 10 com local, e um mes de poucas motos nao decide nada
        normal = base + lote(10, 280) + lote(10, 120, lat=None, lon=None) + lote(11, 50, lat=None, lon=None)
        self.assertEqual(conferir({'anos': {'2026': medir(normal, 2026, hoje)}, 'sem_leitura': 0}, None), [])

    def test_dado_nao_anda_para_tras(self):
        antes = situacao(a2026=(900, self.parcial))
        self.assertEqual(conferir(situacao(a2026=(900, '2026-07')), antes), ['2026: o último mês completo voltou de 2026-10 para 2026-07'])
        self.assertEqual(conferir(situacao(a2026=(900, '2026-07')), antes, aceitar=True), [])

    def test_ano_que_some_do_indice(self):
        tres = situacao(a2024=(1000, '2024-12'), a2025=(1000, self.cheio), a2026=(900, self.parcial))
        for restou in ({'a2026': 900}, {'a2024': 1000, 'a2025': 1000}, {'a2024': 1000, 'a2026': 900}):
            with self.subTest(restou=restou):
                novo = situacao(**{a: (n, self.parcial) for a, n in restou.items()})
                self.assertRegex(' '.join(conferir(novo, tres, aceitar=True)), r'20\d\d: sumiu do índice da SSP')

    def test_primeira_rodada_e_leitura(self):
        self.assertEqual(conferir(situacao(23, a2026=(1000, self.parcial)), None), [])
        self.assertEqual(len(conferir(situacao(51, a2026=(1000, self.parcial)), None)), 1)
        self.assertEqual(len(conferir(situacao(a2026=(0, self.parcial)), None)), 4)

    def test_aceitar_variacao_so_libera_a_variacao(self):
        antes = situacao(a2025=(1000, self.cheio))
        self.assertEqual(conferir(situacao(a2025=(900, self.cheio)), antes, aceitar=True), [])
        self.assertEqual(len(conferir(situacao(90, a2025=(900, self.cheio)), antes, aceitar=True)), 1)


class Servidor(http.server.SimpleHTTPRequestHandler):
    cortar = {}  # {'.xlsx': 2}: as duas primeiras respostas desse tipo chegam pela metade
    desviar = ''
    derrubar = 0  # quantas conexoes cortar antes de responder

    def parse_request(self):
        if type(self).derrubar:
            type(self).derrubar -= 1
            self.close_connection = True
            return False
        return super().parse_request()

    def do_GET(self):
        if type(self).desviar and self.headers['Host'].startswith('127.') and self.path.endswith('.xlsx'):
            self.send_response(302)
            self.send_header('Location', type(self).desviar + self.path)
            http.server.BaseHTTPRequestHandler.end_headers(self)
        else:
            super().do_GET()

    def end_headers(self):
        p = Path(self.translate_path(self.path))
        if p.is_file():
            self.send_header('ETag', hashlib.md5(p.read_bytes()).hexdigest())
        super().end_headers()

    def copyfile(self, origem, destino):
        dados = origem.read()
        self.server.baixados.append(self.path)
        tipo = Path(self.path).suffix
        if type(self).cortar.get(tipo):
            type(self).cortar[tipo] -= 1
            dados = dados[:-20]
        destino.write(dados)

    def log_message(self, *a):
        pass


class Rodada(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.web, self.raiz = Path(pasta.name, 'web'), Path(pasta.name, 'projeto')
        (self.web / 'assets').mkdir(parents=True)
        (self.raiz / 'site/dados').mkdir(parents=True)
        (self.raiz / 'robo').mkdir()
        self.servidor = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Servidor, directory=str(self.web)))
        self.servidor.baixados = []
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.addCleanup(Servidor.cortar.clear)
        self.addCleanup(setattr, Servidor, 'desviar', '')
        self.addCleanup(setattr, Servidor, 'derrubar', 0)
        esperas = unittest.mock.patch('robo.atualizar.ESPERAS', (0, 0))
        esperas.start()
        self.addCleanup(esperas.stop)
        self.base = f'http://127.0.0.1:{self.servidor.server_port}/'
        self.publicar({2024: 30, 2025: 30, 2026: 30})

    def publicar(self, quantos, colunas=COLUNAS, **muda):
        (self.web / 'indice.json').write_text('\ufeff' + json.dumps(indice(quantos)), encoding='utf-8')
        for ano, n in quantos.items():
            escrever(self.web / f'assets/VeiculosSubtraidos_{ano}.xlsx', [linha(ANO_BO=str(ano), NUM_BO=str(i), **{'DATA_OCORRENCIA_BO': SERIAL[ano], **muda}) for i in range(n)], colunas)

    def rodar(self, hoje=HOJE, **k):
        self.servidor.baixados.clear()
        with contextlib.redirect_stdout(io.StringIO()) as s:
            codigo = rodar(self.raiz, hoje, base=self.base, indice='indice.json', processos=1, **k)
        self.saida = s.getvalue()
        return codigo

    def foto(self):
        return {str(p.relative_to(self.raiz)): p.read_bytes() for p in sorted(self.raiz.rglob('*')) if p.is_file()}

    def test_primeira_rodada_grava_tudo(self):
        self.assertEqual(self.rodar(), 0)
        self.assertEqual(sorted(self.foto()), ['robo/controle.json', 'site/dados/motos.json', 'site/dados/mun-SP.json', 'site/dados/resumo.json', 'site/dados/verificacao.json', 'site/dados/zonas-SP.json'])
        self.assertEqual(len(json.loads(self.foto()['site/dados/motos.json'])['mes']), 90)

    def test_sem_mudanca_nao_baixa_e_so_troca_a_data(self):
        self.rodar()
        antes = self.foto()
        self.assertEqual(self.rodar(datetime.date(2026, 12, 7)), 0)
        self.assertEqual(self.servidor.baixados, ['/indice.json'])
        depois = self.foto()
        self.assertEqual(json.loads(depois.pop('site/dados/verificacao.json')), {'verificado_em': '2026-12-07'})
        antes.pop('site/dados/verificacao.json')
        self.assertEqual(depois, antes)

    def test_um_ano_mudou_baixa_os_tres(self):
        self.rodar()
        self.publicar({2024: 30, 2025: 30, 2026: 40})
        self.assertEqual(self.rodar(), 0)
        self.assertEqual(len([b for b in self.servidor.baixados if b.endswith('.xlsx')]), 3)
        self.assertEqual(json.loads(self.foto()['robo/controle.json'])['anos']['2026']['motos'], 40)

    def test_tratamento_mudou_refaz_sem_planilha_nova(self):
        self.rodar()
        controle = self.raiz / 'robo/controle.json'
        velho = json.loads(controle.read_text(encoding='utf-8'))
        controle.write_text(json.dumps({**velho, 'tratamento': 'versao antiga'}), encoding='utf-8')
        self.assertEqual(self.rodar(), 0)
        self.assertEqual(len([b for b in self.servidor.baixados if b.endswith('.xlsx')]), 3)
        self.assertEqual(json.loads(controle.read_text(encoding='utf-8')), velho)

    def test_mudar_a_conta_das_zonas_refaz_o_dado(self):
        with tempfile.TemporaryDirectory() as d:
            copia = Path(shutil.copytree(Path(atualizar.__file__).parent, Path(d, 'robo')))
            with unittest.mock.patch.object(atualizar, '__file__', str(copia / 'atualizar.py')):
                antes = atualizar._versao_do_tratamento()
                (copia / 'zonas.py').write_text('LIMITE = 1', encoding='utf-8')
                self.assertNotEqual(atualizar._versao_do_tratamento(), antes)

    def test_falhas_deixam_tudo_identico(self):
        self.rodar()
        antes = self.foto()
        sem_modelo = [c for c in COLUNAS if c != 'DESCR_MARCA_VEICULO']
        for nome, preparar, aviso in [
            ('coluna sumiu', lambda: self.publicar({2024: 30, 2025: 30, 2026: 31}, sem_modelo), 'DESCR_MARCA_VEICULO'),
            ('ano sumiu', lambda: self.publicar({2024: 30, 2026: 31}), '2025: sumiu'),
            ('ano encolheu', lambda: self.publicar({2024: 30, 2025: 20, 2026: 30}), '2025'),
            ('planilha vazia', lambda: self.publicar({2024: 30, 2025: 30, 2026: 0}), '2026'),
            ('local ilegivel', lambda: self.publicar({2024: 30, 2025: 30, 2026: 30}, LATITUDE='-23,55'), 'com local'),
            ('data ilegivel', lambda: self.publicar({2024: 30, 2025: 30, 2026: 30}, DATA_OCORRENCIA_BO='31 de outubro'), 'com data'),
            ('moto grande sumiu', lambda: self.publicar({2024: 30, 2025: 30, 2026: 30}, DESCR_MARCA_VEICULO='HONDA/CG 160 FAN'), 'acima de 300'),
            ('indice quebrado', lambda: (self.web / 'indice.json').write_text('<html>manutencao</html>'), 'indice'),
        ]:
            with self.subTest(nome):
                preparar()
                self.assertEqual(self.rodar(), 1)
                self.assertIn(aviso, self.saida)
                self.assertEqual(self.foto(), antes)
                self.publicar({2024: 30, 2025: 30, 2026: 30})

    def test_download_cortado(self):
        self.rodar()
        antes = self.foto()
        self.publicar({2024: 30, 2025: 30, 2026: 40})
        Servidor.cortar['.xlsx'] = 3
        self.assertEqual(self.rodar(), 1)
        self.assertRegex(self.saida, r'chegaram \d+ de \d+ bytes')
        self.assertEqual(self.foto(), antes)
        Servidor.cortar.update({'.xlsx': 2, '.json': 2})
        self.assertEqual(self.rodar(), 0)

    def test_desvio_para_outro_site_e_recusado(self):
        self.rodar()
        antes = self.foto()
        self.publicar({2024: 30, 2025: 30, 2026: 40})
        Servidor.desviar = self.base.rstrip('/').replace('127.0.0.1', 'localhost')
        self.assertEqual(self.rodar(), 1)
        self.assertIn('EnderecoRecusado', self.saida)
        self.assertEqual(self.foto(), antes)

    def test_conexao_derrubada_insiste_tres_vezes(self):
        Servidor.derrubar = 2
        self.assertEqual(self.rodar(), 0)
        antes = self.foto()
        Servidor.derrubar = 3
        self.assertEqual(self.rodar(), 1)
        self.assertEqual(self.foto(), antes)

    def test_falha_no_meio_da_gravacao_desfaz_tudo(self):
        self.rodar()
        antes = self.foto()
        self.publicar({2024: 30, 2025: 30, 2026: 40})
        trocar, feitas = os.replace, []

        def quebra(de, para):
            feitas.append(para)
            if len(feitas) == 3:
                raise OSError('disco cheio')
            trocar(de, para)
        with unittest.mock.patch('robo.atualizar.os.replace', quebra):
            self.assertEqual(self.rodar(), 1)
        self.assertEqual(len(feitas), 3)
        self.assertEqual(self.foto(), antes)

    def test_aceitar_variacao(self):
        self.rodar()
        self.publicar({2024: 30, 2025: 20, 2026: 30})
        self.assertEqual(self.rodar(), 1)
        self.assertEqual(self.rodar(aceitar=True), 0)


if __name__ == '__main__':
    unittest.main()
