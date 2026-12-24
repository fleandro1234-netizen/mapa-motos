import collections
import datetime
import json
import unittest

from robo.gerar import CidadeDesconhecida, SaidaProibida, _modelos, celula, comparar, conferir_saida, montar, nome_cidade, texto, ultimo_mes_completo
from robo.motos import Moto, dado_pessoal

HOJE = datetime.date(2026, 11, 26)


def moto(**muda):
    base = dict(tipo='roubo', modelo='HONDA/CB 500X', cc=500, cidade='S.PAULO', lat=-23.5512, lon=-46.6334, data=datetime.date(2026, 10, 31), periodo='noite')
    return Moto(**{**base, **muda})


def linhas(pacote):
    m = pacote['motos']
    return [dict(mes=m['meses'][a], periodo=m['periodos'][b], tipo=m['tipos'][c], faixa=m['faixas'][d], modelo=' '.join(m['modelos'][e]), cidade=m['cidades'][f], y=g, x=h)
            for a, b, c, d, e, f, g, h in zip(*(m[k] for k in ('mes', 'periodo', 'tipo', 'faixa', 'modelo', 'cidade', 'y', 'x')))]


class Lugar(unittest.TestCase):
    def test_area_de_um_quilometro(self):
        for ponto, esperado in [((-23.5512, -46.6334), (-23.555, -46.635)), ((-23.55, -46.63), (-23.545, -46.625)), ((-20.001, -50.999), (-20.005, -50.995))]:
            y, x = celula(*ponto)
            self.assertEqual((round((y + .5) / 100, 3), round((x + .5) / 100, 3)), esperado)

    def test_nome_da_cidade(self):
        casos = {'S.ANDRE': 'Santo André', 'S.ISABEL': 'Santa Isabel', 'S.PAULO': 'São Paulo', 'S.BARBARA D OESTE': "Santa Bárbara d'Oeste",
                 'S.RITA PASSA QUATRO': 'Santa Rita do Passa Quatro', 'PIRAPORA BOM JESUS': 'Pirapora do Bom Jesus', 'CAMPINAS': 'Campinas',
                 'ESPIRITO STO. PINHAL': 'Espírito Santo do Pinhal', 'EUCLIDES DA CUNHA PTA': 'Euclides da Cunha Paulista', 'CIDADE INVENTADA': None}
        for fonte, esperado in casos.items():
            with self.subTest(fonte=fonte):
                self.assertEqual(nome_cidade(fonte), esperado)

    def test_cidade_desconhecida(self):
        pacote = montar({2026: [moto()] * 199 + [moto(cidade='CIDADE INVENTADA')]}, HOJE)
        self.assertEqual(pacote['avisos'], ['1 moto com cidade fora da lista do IBGE: CIDADE INVENTADA'])
        self.assertIn('Cidade Inventada', pacote['motos']['cidades'])
        with self.assertRaises(CidadeDesconhecida):
            montar({2026: [moto()] * 197 + [moto(cidade='CIDADE INVENTADA')] * 3}, HOJE)


class Tempo(unittest.TestCase):
    def test_mes_completo(self):
        d = datetime.date
        for datas, esperado in [([d(2026, 10, 31)], '2026-10'), ([d(2026, 11, 12)], '2026-10'), ([d(2026, 1, 5)], '2025-12'), ([d(2025, 2, 28)], '2025-02')]:
            self.assertEqual(ultimo_mes_completo(datas), esperado)

    def test_data_digitada_errada_nao_muda_o_mes_nem_a_data_do_dado(self):
        d = datetime.date
        cheios = [d(2026, m, dia) for m in range(1, 11) for dia in range(1, 29) for _ in range(10)] + [d(2026, 10, 31)] * 10
        for errada in (d(2026, 11, 26), d(2026, 11, 30), d(2026, 12, 1)):
            with self.subTest(errada=errada):
                self.assertEqual(ultimo_mes_completo(cheios + [errada]), '2026-10')
                p = montar({2026: [moto(data=x) for x in cheios + [errada]]}, d(2026, 12, 24))
                self.assertEqual((p['resumo']['mes_final'], p['resumo']['fato_mais_recente']), ('2026-10', '2026-10-31'))
        comeco = [d(2026, 11, dia) for dia in range(1, 13) for _ in range(10)]
        self.assertEqual(ultimo_mes_completo(cheios + comeco), '2026-10')

    def test_fevereiro_curto_conta_como_completo(self):
        dias = [datetime.date(ano, m, 1) + datetime.timedelta(n) for ano, m, fim in ((2025, 11, 30), (2025, 12, 31), (2026, 1, 31), (2026, 2, 28)) for n in range(fim)]
        self.assertEqual(ultimo_mes_completo(dias), '2026-02')

    def test_mes_de_hoje_nao_e_completo(self):
        dias = [datetime.date(2026, m, d) for m in (10, 11, 12) for d in range(1, 29)]
        self.assertEqual(ultimo_mes_completo(dias, datetime.date(2026, 12, 29)), '2026-11')
        self.assertEqual(ultimo_mes_completo(dias, datetime.date(2027, 1, 5)), '2026-12')

    def test_fato_antigo_e_data_no_futuro(self):
        p = montar({2024: [moto(data=datetime.date(2013, 5, 1)), moto(data=None), moto(data=datetime.date(2027, 5, 1))], 2026: [moto()]}, HOJE)
        self.assertEqual(sorted(l['mes'] for l in linhas(p)), ['2026-10', 'antes', 'antes', 'antes'])
        self.assertEqual(p['resumo']['fato_mais_recente'], '2026-10-31')


class Pacote(unittest.TestCase):
    def test_so_entra_acima_de_300_e_com_leitura(self):
        p = montar({2026: [moto(cc=300), moto(cc=None), moto(cc=301), moto(cc=500), moto(cc=998, lat=None, lon=None)]}, HOJE)
        self.assertEqual(sorted((l['faixa'], l['x']) for l in linhas(p) if l['x']) + [l['faixa'] for l in linhas(p) if l['x'] is None], [('301a400', -4664), ('media', -4664), 'alta'])
        self.assertEqual((p['resumo']['totais'], p['resumo']['sem_leitura']), ({'2026': 5}, 1))

    def test_modelo_com_grafias_diferentes_e_um_so(self):
        p = montar({2026: [moto(modelo='HONDA/CB 500X'), moto(modelo='HONDA/CB 500X'), moto(modelo='I/HONDA CB 500 X')]}, HOJE)
        self.assertEqual(p['motos']['modelos'], [['Honda', 'CB 500X']])

    def test_nome_para_ler(self):
        casos = {'I/ROYAL ENFIELD HIMALAYA': 'Himalayan', 'BAJAJ/DOMINAR D400': 'Dominar D400', 'HARLEY DAVIDSON/FLSTF': 'FLSTF', 'BMW/R1200 GS ADVENTURE': 'R1200 GS Adventure'}
        for bruto, esperado in casos.items():
            self.assertEqual(montar({2026: [moto(modelo=bruto)]}, HOJE)['motos']['modelos'][0][1], esperado)

    def test_nada_identifica_a_moto(self):
        p = montar({2026: [moto()]}, HOJE)
        conferir_saida(p)
        self.assertNotIn('23.5512', json.dumps(p))
        self.assertNotIn('2026-10-31', json.dumps(p['motos']))
        p['motos']['placa'] = ['ZZZ0Z00']
        with self.assertRaisesRegex(SaidaProibida, 'placa'):
            conferir_saida(p)

    def test_a_ordem_da_planilha_nao_aparece(self):
        varias = [moto(cidade=c, tipo=t, periodo=p) for c in ('SOROCABA', 'CAMPINAS') for t in ('furto', 'roubo') for p in ('tarde', 'manha')]
        self.assertEqual(montar({2026: varias}, HOJE), montar({2026: varias[::-1]}, HOJE))

    def test_colunas_de_tamanho_diferente_sao_recusadas(self):
        p = montar({2026: [moto(), moto()]}, HOJE)
        p['motos']['x'].pop()
        with self.assertRaisesRegex(SaidaProibida, 'tamanho'):
            conferir_saida(p)


class TextoLivre(unittest.TestCase):
    """O campo de marca e texto livre na fonte: ja veio placa ali. Toda placa daqui e inventada."""

    def test_reconhece_placa_chassi_e_documento(self):
        for ruim in ('ZZZ9Z99', 'HONDA/ZZZ-9Z99', 'moto placa zzz 9999', 'ZZZ9999/HONDA', '9ZZZZ99Z9ZZ999999', 'HONDA 12345678901', 'BIZ 9999', 'CBR 9999', 'CG 160 ZZZ 9Z 99', 'ZZZ 99 99', 'CG 160 (99) 99999-9999', 'CG 160 9999-9999', 'CG 160 99999 9999'):
            self.assertTrue(dado_pessoal(ruim), ruim)
        for bom in ('HONDA/CBR1000RR', 'SUZUKI/GSX 1300 HAYABUSA', 'HONDA/CB 500X', 'YAMAHA/YZF R1', 'HONDA/CG 160 START', 'DUCATI/MTS 1260', 'BMW/R1250 GS', 'KTM 1290', 'HONDA/BIZ 125 ES'):
            self.assertFalse(dado_pessoal(bom), bom)

    def test_modelo_com_placa_ou_raro_desconhecido_nao_sai(self):
        n = collections.Counter({'HONDA/CB 500F': 1, 'HONDA/ZZZ9Z99': 9, 'ZZZ9Z99': 1, 'F.PROPRIA/FULANO': 4, 'SHINERAY/XY 50': 5, 'HONDA/ABCDE': 2, 'F.PROPRIA/FULANO 125': 1, 'SEM INFORMAÇÃO': 7, 'OUTROS/OUTROS': 7})
        self.assertEqual(_modelos(set(n), n), {
            'HONDA/CB 500F': ('Honda', 'CB 500F'), 'HONDA/ZZZ9Z99': ('Honda', 'outro modelo'), 'ZZZ9Z99': ('Outra', 'outro modelo'), 'F.PROPRIA/FULANO': ('Outra', 'outro modelo'),
            'SHINERAY/XY 50': ('Outra', 'Shineray/XY 50'), 'HONDA/ABCDE': ('Honda', 'outro modelo'), 'F.PROPRIA/FULANO 125': ('Outra', 'outro modelo'), 'SEM INFORMAÇÃO': ('Outra', 'sem modelo'), 'OUTROS/OUTROS': ('Outra', 'sem modelo')})

    def test_nome_digitado_depois_do_modelo(self):
        n = collections.Counter({'HONDA/CG 160 START': 9, 'HONDA/CG 160 START FULANO DE TAL': 1, 'HONDA/CG 150 START': 1})
        livre = _modelos(set(n), n, texto_livre=True)
        self.assertEqual([livre[m][1] for m in n], ['CG 160 Start', 'outro modelo', 'CG 150 Start'])
        self.assertEqual(_modelos(set(n), n)['HONDA/CG 160 START FULANO DE TAL'][1], 'CG 160 Start Fulano DE TAL')  # Sao Paulo usa tabela fixa, nao texto livre

    def test_ultima_trava(self):
        p = montar({2026: [moto()]}, HOJE)
        p['motos']['modelos'] = [['Honda', 'ZZZ9Z99']]
        with self.assertRaisesRegex(SaidaProibida, 'placa') as erro:
            conferir_saida(p)
        self.assertNotIn('ZZZ9Z99', str(erro.exception))


class Analise(unittest.TestCase):
    def test_comparar(self):
        self.assertEqual(comparar(45, 30), 'subiu 50%')
        self.assertEqual(comparar(24, 30), 'caiu 20%')
        self.assertEqual(comparar(30, 30), 'ficou igual')
        self.assertEqual(comparar(1001, 1000), 'ficou praticamente igual')
        self.assertIsNone(comparar(30, 19))
        self.assertEqual(comparar(30, 20), 'subiu 50%')

    def test_texto(self):
        def lote(n, mes, ano, **m):
            return [moto(data=datetime.date(ano, mes, 28), **m)] * n
        dados = lote(30, 10, 2025, cidade='CAMPINAS') + lote(45, 10, 2026, cidade='CAMPINAS') + lote(40, 10, 2025, tipo='furto', modelo='YAMAHA/MT07', cc=689) \
            + lote(20, 10, 2026, tipo='furto', modelo='YAMAHA/MT07', cc=689) + lote(5, 10, 2025, cidade='SOROCABA') + lote(50, 10, 2026, cc=350, cidade='SANTOS')
        frases = texto(montar({2024: [], 2025: dados}, HOJE))
        self.assertEqual(frases, [
            'De novembro de 2025 a outubro de 2026, o estado teve 65 motos acima de 400 cc roubadas ou furtadas. Nos 12 meses anteriores foram 75 (caiu 13%).',
            'Roubos: 45, contra 35 (subiu 29%). Furtos: 20, contra 40 (caiu 50%).',
            'Cidade que mais subiu: Campinas, de 30 para 45 (subiu 50%). Cidade que mais caiu: São Paulo, de 40 para 20 (caiu 50%).',
            'Modelo que mais subiu: Honda CB 500X, de 35 para 45 (subiu 29%). Modelo que mais caiu: Yamaha MT07, de 40 para 20 (caiu 50%).',
            'Período com mais casos: noite, com 100% dos casos que têm horário.',
            'Os meses mais recentes ainda podem subir, porque há boletins registrados depois.',
        ])


if __name__ == '__main__':
    unittest.main()
