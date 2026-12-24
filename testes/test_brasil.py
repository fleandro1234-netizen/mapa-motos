"""O Brasil: base nacional, cinco estados e a rodada em que cada fonte e independente. Todo exemplo e inventado."""
import collections
import contextlib
import datetime
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robo import brasil, estados, municipios, nacional
from robo.atualizar import DownloadCortado, EnderecoRecusado, RodadaRecusada, _exigir_base
from robo.gerar import SaidaProibida, conferir_saida
from testes.planilha_falsa import planilha

HOJE = datetime.date(2026, 12, 24)
MESES = [f'{a}-{m:02d}' for a in (2024, 2025, 2026) for m in range(1, 13)][:35]  # ate 2026-11


def base_nacional(**muda):
    soma = collections.Counter({(uf, t, mes): 10 if t == 'roubo' else 30 for uf in nacional.FROTA['veiculos'] for t in ('roubo', 'furto') for mes in MESES})
    soma.update(muda)
    return soma


class Nacional(unittest.TestCase):
    def test_le_evento_mes_e_ignora_o_resto(self):
        cab = ['uf', 'municipio', 'evento', 'data_referencia', 'total', 'abrangencia']
        linhas = [['AC', 'NÃO INFORMADO', 'Roubo de veículo', '46327', '7', 'Estadual'], ['AC', 'NÃO INFORMADO', 'Roubo de veículo', '46327', '', 'Polícia Federal'],
                  ['AC', 'NÃO INFORMADO', 'Furto de veículo', '46296', '5', 'Estadual'], ['AC', 'NÃO INFORMADO', 'Roubo de carga', '46327', '900', 'Estadual']]
        # total igual ao indice do texto procurado: a linha passa pelo filtro rapido e tem de ser barrada pelo evento
        linhas += [['AC', 'NÃO INFORMADO', 'Roubo de carga', '46327', str(i), 'Estadual'] for i in range(12)]
        with tempfile.TemporaryDirectory() as d:
            for embutido in (True, False):  # o texto pode vir na celula ou por indice
                with self.subTest(embutido=embutido):
                    p = Path(d, 'a.xlsx')
                    planilha(p, [cab, *linhas], embutido=embutido)
                    self.assertEqual(nacional.ler_ano(p), {('AC', 'roubo', '2026-11'): 7, ('AC', 'furto', '2026-10'): 5})

    def test_doze_meses_contra_doze(self):
        soma = base_nacional()
        soma['BA', 'roubo', '2025-12'] += 100  # dentro dos 12 meses
        soma['BA', 'roubo', '2025-11'] += 1000  # nos 12 anteriores
        soma['BA', 'roubo', '2024-11'] += 5000  # antes de tudo
        d = nacional.montar(soma, HOJE)
        self.assertEqual((d['mes_final'], len(d['ufs'])), ('2026-11', 27))
        self.assertEqual((d['ufs']['BA']['roubo'], d['ufs']['BA']['furto']), ([220, 1120], [360, 360]))
        self.assertEqual(d['texto'][0], 'De dezembro de 2025 a novembro de 2026, o Brasil teve 13.060 veículos roubados ou furtados. Nos 12 meses anteriores foram 13.960 (caiu 6%).')
        self.assertIn('Estado que mais caiu: Bahia, de 1.480 para 580 (caiu 61%).', d['texto'][3])
        self.assertIn('não separa moto', d['texto'][-1])

    def test_mes_que_varios_estados_nao_informaram_nao_entra(self):
        soma = base_nacional()
        for uf in ('RR', 'AC', 'AP'):
            soma[uf, 'roubo', '2026-11'] = soma[uf, 'furto', '2026-11'] = 0
        self.assertEqual(nacional.montar(soma, HOJE)['mes_final'], '2026-10')

    def test_mes_pela_metade_espera_a_proxima_rodada(self):
        soma = base_nacional()
        for uf in nacional.FROTA['veiculos']:  # dezembro recem-aberto: cada estado mandou so um pouco
            soma[uf, 'roubo', '2026-12'], soma[uf, 'furto', '2026-12'] = 4, 14
        self.assertEqual(nacional.montar(soma, datetime.date(2027, 1, 4))['mes_final'], '2026-11')
        for uf in nacional.FROTA['veiculos']:  # 70% de um mes normal: passa em cada estado, nao passa no pais
            soma[uf, 'roubo', '2026-12'], soma[uf, 'furto', '2026-12'] = 7, 21
        self.assertEqual(nacional.montar(soma, datetime.date(2027, 1, 4))['mes_final'], '2026-11')

    def test_mes_fora_do_padrao_vira_aviso_e_sai_do_ranking(self):
        soma = base_nacional()
        for mes in MESES:
            soma['AL', 'furto', mes] = 120
            soma['CE', 'roubo', mes] = 300 if mes < '2025-10' else 100  # queda que ficou: e tendencia, nao buraco
        soma['AL', 'furto', '2026-10'] = 10
        soma['AL', 'furto', '2026-08'] = 0
        d = nacional.montar(soma, HOJE)
        self.assertEqual((d['mes_final'], d['alertas']), ('2026-11', {'AL': ['2026-08', '2026-10']}))
        self.assertNotIn('Alagoas, de', ' '.join(d['texto']))
        self.assertIn('Alagoas tem meses com registros muito abaixo do normal', ' '.join(d['texto']))

    def test_buraco_ou_estado_faltando_reprova(self):
        soma = base_nacional()
        soma['RR', 'roubo', '2026-03'] = soma['RR', 'furto', '2026-03'] = 0
        d = nacional.montar(soma, HOJE)  # um estado so nao para o mapa: vira aviso, e a queda dele nao entra no ranking
        self.assertEqual(d['alertas'], {'RR': ['2026-03']})
        self.assertNotIn('Estado que mais caiu', ' '.join(d['texto']))
        for uf in ('AC', 'AP'):
            soma[uf, 'roubo', '2026-03'] = soma[uf, 'furto', '2026-03'] = 0
        with self.assertRaisesRegex(nacional.BaseIncompleta, '2026-03'):
            nacional.montar(soma, HOJE)
        with self.assertRaisesRegex(nacional.BaseIncompleta, 'TO'):
            nacional.montar({k: v for k, v in base_nacional().items() if k[0] != 'TO'}, HOJE)
        with self.assertRaises(nacional.BaseIncompleta):
            nacional.montar(collections.Counter(), HOJE)


class Leitores(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)

    def csv(self, nome, codigo, *linhas):
        p = self.pasta / nome
        p.write_text('\r\n'.join(';'.join(l) for l in linhas), encoding=codigo, newline='')
        return p

    def test_bahia(self):
        linhas = [[2026, 3, 'Roubo', 292740, 'Honda', 'Hornet', 22, 4], [2026, 3, 'Furto', 292740, 'Honda', 'Sem Informação', None, 1]]
        self.assertEqual(list(estados.bahia(linhas)), [('2026-03', 'noite', 'roubo', 'HONDA/HORNET', '292740', 4), ('2026-03', 'sem', 'furto', 'HONDA', '292740', 1)])

    def test_espirito_santo_so_moto_e_sem_repetir(self):
        cab = ['Nº OCORRÊNCIA', 'CÓD. SEQ.', 'DATA DO FATO', 'HORA DO FATO', 'AÇÃO OBJETO', 'MUNICÍPIO', 'TIPO', 'MARCA', 'MODELO']
        moto = ['1', '1', '05/02/2025', '04:10:00', 'ROUBADO', 'SAO MATEUS', 'MOTOCICLETA', 'HONDA', 'CB 500F']
        p = self.csv('es.csv', 'latin-1', cab, moto, moto, ['2', '1', '05/02/2025', '04:10:00', 'FURTADO', 'VITORIA', 'AUTOMÓVEL', 'FIAT', 'UNO'])
        self.assertEqual(list(estados.espirito_santo([p])), [('2025-02', 'madrugada', 'roubo', 'HONDA/CB 500F', '320490', 1)])

    def test_minas_so_moto_dos_ultimos_anos(self):
        cab = ['Ano Fato', 'Mês Numérico Fato', 'Horário Fato', 'Tipo Veículo', 'Situação Veículo', 'Município - Código', 'Qtde Veículos']
        p = self.csv('mg.csv', 'utf-8-sig', cab, ['2026', '7', '12:00:00', 'MOTOCICLETA', 'FURTADO', '310620', '1'], ['2015', '7', '12:00:00', 'MOTOCICLETA', 'FURTADO', '310620', '1'],
                     ['2026', '7', '12:00:00', 'AUTOMÓVEL', 'ROUBADO', '310620', '1'])
        self.assertEqual(list(estados.minas([p])), [('2026-07', 'tarde', 'furto', '', '310620', 1)])

    def test_mato_grosso_e_a_placa_nunca_e_pedida(self):
        item = {'natureza_ocorrencia': 'FURTO', 'modelo_veiculo': 'Honda/CG 160', 'municipio': 'VARZEA GRANDE', 'ano_fato': 2024, 'mes_fato': 5, 'desc_faixa_6hora_fato': '06:00 AS 11:59'}
        self.assertEqual(list(estados.mato_grosso([item])), [('2024-05', 'manha', 'furto', 'HONDA/CG 160', '510840', 1)])
        self.assertNotRegex(brasil.MatoGrosso.campos, r'placa|boletim|\*|latitude|bairro')

    def test_roraima(self):
        cab = ['Município Fato', 'Ano Início Fato', 'Mês Início Fato', 'Turno Início Fato', 'Subgrupo Objeto', 'Marca', 'Grupo Natureza', 'Qtde BO (Env Nat Env Obj)']
        p = self.pasta / 'rr.xlsx'
        planilha(p, [cab, ['Boa Vista', '2025', 'DEZ', 'Matutino', 'Motocicleta/Motoneta', 'YAMAHA/XJ6 N', 'FURTO', '2'], ['Boa Vista', '2025', 'DEZ', 'Matutino', 'Automóvel', 'FIAT/UNO', 'FURTO', '1']])
        self.assertEqual(list(estados.roraima(p)), [('2025-12', 'manha', 'furto', 'YAMAHA/XJ6 N', '140010', 2)])


def caso(mes='2026-05', tipo='roubo', modelo='HONDA/CB 500F', cidade='292740', n=1, periodo='noite'):
    return estados.Caso(mes, periodo, tipo, modelo, cidade, n)


class Pacote(unittest.TestCase):
    def test_soma_por_municipio_e_mede_no_centro(self):
        p = estados.montar('BA', [caso(n=2), caso(), caso(modelo='HONDA/CG', tipo='furto'), caso(modelo='', cidade='290010')], HOJE)
        m = p['motos']
        self.assertEqual(sorted(zip((m['faixas'][f] for f in m['faixa']), (m['cidades'][c] for c in m['cidade']), m['n'], m['x'], m['y'])),
                         [('ate300', 'Salvador', 1, -3851, -1287), ('media', 'Salvador', 3, -3851, -1287), ('sem', 'Abaíra', 1, *estados.LUGARES['BA']['290010'][1:])])
        self.assertEqual((p['resumo']['totais'], p['resumo']['sem_leitura']), ({'2026': 5}, 1))
        conferir_saida(p)
        with self.assertRaises(SaidaProibida):
            conferir_saida({**p, 'motos': {**m, 'bairro': m['n']}})

    def test_mes_do_futuro_e_de_antes_ficam_fora(self):
        p = estados.montar('BA', [caso(), caso(mes='2027-01'), caso(mes='2009-03')], HOJE)
        self.assertEqual(p['motos']['meses'], ['2026-05'])

    def test_municipio_desconhecido(self):
        muitos = [caso(n=200)]
        p = estados.montar('BA', [*muitos, caso(cidade=None)], HOJE)
        self.assertEqual([(c, x) for c, x in zip(p['motos']['cidade'], p['motos']['x']) if x is None], [(p['motos']['cidades'].index('Sem município'), None)])
        with self.assertRaisesRegex(municipios.MunicipioDesconhecido, '3 de 203'):
            estados.montar('BA', [*muitos, caso(cidade='999999', n=3)], HOJE)

    def test_sem_doze_meses_anteriores_nao_compara(self):
        p = estados.montar('MT', [caso(mes=f'2024-{m:02d}', cidade='510340', n=50) for m in range(1, 13)], HOJE)
        self.assertEqual(p['resumo']['texto'], ['De janeiro de 2024 a dezembro de 2024, o estado teve 600 motos de todas as cilindradas roubadas ou furtadas.', 'Roubos: 600. Furtos: 0.',
                                                'A fonte não traz os 12 meses anteriores para comparar.'])

    def test_nome_de_pessoa_no_campo_do_modelo_nao_sai(self):
        p = estados.montar('BA', [caso(modelo='HONDA/CG 160 START', n=9), caso(modelo='HONDA/CG 160 START FULANO')], HOJE)
        self.assertEqual(p['motos']['modelos'], [['Honda', 'CG 160 Start'], ['Honda', 'outro modelo']])

    def test_mes_comecado_nao_fecha_a_janela(self):
        casos = [caso(mes=f'{a}-{m:02d}', n=400 if a < 2025 else 100) for a in range(2022, 2027) for m in range(1, 13) if (a, m) < (2026, 12)]  # o passado cheio nao conta
        self.assertEqual(estados.montar('BA', [*casos, caso(mes='2026-12', n=60)], datetime.date(2027, 1, 4))['resumo']['mes_final'], '2026-11')
        cheio = [*casos, caso(mes='2026-12', n=80)]
        self.assertEqual(estados.montar('BA', cheio, HOJE)['resumo']['mes_final'], '2026-11')  # em 24 de dezembro o mes ainda nao acabou
        self.assertEqual(estados.montar('BA', cheio, datetime.date(2027, 1, 4))['resumo']['mes_final'], '2026-12')

    def test_analise_pesa_as_motos_da_linha(self):
        p = estados.montar('BA', [caso(mes=f'2025-{m:02d}', n=6) for m in range(1, 13)] + [caso(mes=f'2026-{m:02d}', n=5) for m in range(1, 13)], datetime.date(2027, 1, 4))
        self.assertIn('teve 60 motos de todas as cilindradas roubadas ou furtadas. Nos 12 meses anteriores foram 72 (caiu 17%).', p['resumo']['texto'][0])
        self.assertIn('Cidade que mais caiu: Salvador, de 72 para 60 (caiu 17%).', p['resumo']['texto'][2])


class Fontes(unittest.TestCase):
    def test_resposta_do_painel_da_bahia(self):
        ds = {'ValueDicts': {'D0': ['Furto', 'Roubo']}, 'PH': [{'DM0': [
            {'S': [{'N': 'G0'}, {'N': 'G1', 'DN': 'D0'}, {'N': 'M0'}], 'C': [1, 1, 9]}, {'R': 1, 'C': [0, 4]}, {'Ø': 2, 'C': [2, 7]}]}]}
        self.assertEqual(brasil.ler_resposta(ds, 100), [[1, 'Roubo', 9], [1, 'Furto', 4], [2, None, 7]])
        with self.assertRaisesRegex(RodadaRecusada, 'cortada'):
            brasil.ler_resposta(ds, 3)
        with self.assertRaisesRegex(RodadaRecusada, 'cortada'):
            brasil.ler_resposta({**ds, 'RT': [['x']]}, 100)

    def test_minas_pula_versao_sem_os_dois_arquivos(self):
        versao = lambda dia, *nomes: {'published_at': f'2026-12-{dia:02d}', 'assets': [{'name': n, 'browser_download_url': f'https://github.com/{dia}/{n}', 'updated_at': f'{dia}'} for n in nomes]}
        roubo, furto = 'Veiculos.-.Roubo.-.Jan.2015.csv', 'Veiculos.-.Furto.-.Jan.2015.csv'
        self.assertEqual(brasil.Minas.escolher([versao(2, roubo, furto), versao(9, 'Banco.Veiculos.csv', roubo), versao(5, roubo, furto)]),
                         {'roubo.csv': (f'https://github.com/5/{roubo}', '5'), 'furto.csv': (f'https://github.com/5/{furto}', '5')})
        with self.assertRaises(RodadaRecusada):
            brasil.Minas.escolher([versao(9, roubo)])
        m = brasil.Minas()
        m._enderecos = {'roubo.csv': ('https://github.com/r', 'dia 1'), 'furto.csv': ('https://github.com/f', 'dia 2')}
        self.assertEqual(m.versao(HOJE), 'https://github.com/r dia 1 https://github.com/f dia 2')  # trocado com o mesmo nome: a data denuncia
        self.assertEqual(m.enderecos(HOJE), {'roubo.csv': 'https://github.com/r', 'furto.csv': 'https://github.com/f'})

    def test_virada_de_ano_na_base_nacional(self):
        anos = lambda *d: [n[9:13] for n in brasil.Nacional().enderecos(datetime.date(*d))]
        self.assertEqual((anos(2026, 12, 24), anos(2027, 1, 5), anos(2027, 3, 1)), (['2024', '2025', '2026'], ['2024', '2025', '2026'], ['2025', '2026', '2027']))

    def test_endereco_de_fora_e_recusado_sem_mostrar_a_assinatura(self):
        for f in (brasil.EspiritoSanto, brasil.Minas):
            with self.assertRaises(EnderecoRecusado) as erro:
                _exigir_base('https://exemplo.invalid/a.csv?assinatura=ABC', f.base)
            self.assertNotIn('ABC', str(erro.exception))
        for uf, f in brasil.FONTES.items():
            for url in (f().enderecos(HOJE) if uf in ('BR', 'ES', 'RR') else {}).values():
                _exigir_base(url, f.base)


class Resposta(io.BytesIO):
    headers = {'Content-Type': 'text/html; charset=utf-8'}


class Pedido(unittest.TestCase):
    def test_pagina_no_lugar_do_dado_e_tentada_de_novo_e_explicada(self):
        pagina = b'<html><title>Acesso\n negado</title>' + b'x' * 500
        with mock.patch.object(brasil, '_abrir', side_effect=lambda *a: Resposta(pagina)) as abrir, mock.patch('robo.atualizar.ESPERAS', (0, 0)), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(DownloadCortado, r'text/html.*"Acesso negado"$'):
                brasil._pedir('https://exemplo.invalid/', 'https://exemplo.invalid/')
        self.assertEqual(abrir.call_count, 3)
        with mock.patch.object(brasil, '_abrir', side_effect=lambda *a: Resposta(b'{"a": 1}')):
            self.assertEqual(brasil._pedir('https://exemplo.invalid/', 'https://exemplo.invalid/'), {'a': 1})


class Travas(unittest.TestCase):
    def test_mudar_qualquer_leitor_refaz_o_dado(self):
        lidos = []
        with mock.patch.object(Path, 'read_bytes', autospec=True, side_effect=lambda p: lidos.append(p.name) or b''):
            brasil._tratamento()
        self.assertLessEqual({'brasil.py', 'estados.py', 'nacional.py', 'gerar.py', 'motos.py', 'planilha.py', 'municipios.py', 'lugares.json', 'frota.json', 'frota-municipios.json'}, set(lidos))

    base = {'total': 1000, 'ate': '2026-10', 'sem': 10}

    def test_motivos(self):
        for muda, aviso in (({'total': 940}, '940 casos'), ({'ate': '2026-09'}, 'voltou'), ({'sem': 16}, '16%')):
            with self.subTest(muda):
                self.assertRegex(' '.join(brasil.conferir({**self.base, **muda}, self.base)), aviso)
                self.assertEqual(brasil.conferir({**self.base, **muda}, self.base, aceitar=True), [])
        self.assertEqual(brasil.conferir({'total': 1300, 'ate': '2026-11', 'sem': 12}, self.base), [])
        self.assertTrue(brasil.conferir({**self.base, 'total': 0}, None, aceitar=True))


def fonte(versao, casos=None, erro=None):
    class F:
        montou = 0

        def versao(self, hoje):
            return versao

        def montar(self, hoje, pasta, cache):
            F.montou += 1
            if erro:
                raise erro
            return estados.montar('BA', casos or [caso(n=100)], hoje)
    return F


class Rodada(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def rodar(self, **fontes):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = brasil.rodar(self.raiz, HOJE, fontes)
        return codigo, saida.getvalue()

    def ler(self, nome):
        return (self.raiz / nome).read_text(encoding='utf-8')

    def test_uma_fonte_fora_do_ar_nao_derruba_as_outras(self):
        codigo, saida = self.rodar(ES=fonte('1', erro=OSError('fora do ar')), BA=fonte('1'))
        self.assertEqual(codigo, 1)
        self.assertRegex(saida, 'ES: FALHOU')
        self.assertEqual(json.loads(self.ler('site/dados/fontes.json')), {'BA': '2026-12-24'})
        self.assertEqual(json.loads(self.ler('site/dados/BA.json'))['resumo']['totais'], {'2026': 100})
        self.assertEqual(json.loads(self.ler('site/dados/BA.json')).keys(), {'motos', 'resumo'})
        self.assertEqual(json.loads(self.ler('site/dados/mun-BA.json'))['base'], 100)
        self.assertFalse((self.raiz / 'site/dados/ES.json').exists())

    def test_fonte_so_por_municipio_tem_a_mesma_trava(self):
        def rio(versao, n):
            class F:
                versao = lambda self, hoje: versao_
                montar = lambda self, hoje, pasta, cache: {'municipios': municipios.montar('RJ', {('330330', 'roubo', mes): n for mes in MESES}, hoje)}
            versao_ = versao
            return F
        self.assertEqual(self.rodar(RJ=rio('1', 100))[0], 0)
        self.assertFalse((self.raiz / 'site/dados/RJ.json').exists())
        codigo, saida = self.rodar(RJ=rio('2', 50))
        self.assertEqual((codigo, json.loads(self.ler('site/dados/mun-RJ.json'))['base']), (1, 3500))
        self.assertRegex(saida, 'de 3500 para 1750')

    def test_sem_novidade_nao_baixa(self):
        F = fonte('1')
        self.assertEqual((self.rodar(BA=F)[0], self.rodar(BA=F)[0], F.montou), (0, 0, 1))
        with mock.patch.object(brasil, '_tratamento', return_value='outro'):
            self.rodar(BA=F)
        self.assertEqual(F.montou, 2)

    def test_dado_ruim_nao_troca_o_bom(self):
        self.rodar(BA=fonte('1'))
        antes = self.ler('site/dados/BA.json'), self.ler(brasil.CONTROLE)
        codigo, saida = self.rodar(BA=fonte('2', [caso(n=50)]))
        self.assertEqual(codigo, 1)
        self.assertRegex(saida, 'de 100 para 50')
        self.assertEqual((self.ler('site/dados/BA.json'), self.ler(brasil.CONTROLE)), antes)


if __name__ == '__main__':
    unittest.main()
