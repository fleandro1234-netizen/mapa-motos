"""A vista por municipio: as quatro fontes de veiculos, a janela de 12 meses e a taxa pela frota. Todo exemplo e inventado."""
import collections
import datetime
import tempfile
import unittest
from pathlib import Path

from robo import brasil, municipios
from robo.motos import Moto
from robo.municipios import MunicipioDesconhecido, codigo, montar
from testes.planilha_falsa import planilha

HOJE = datetime.date(2026, 12, 24)
RIO, NITEROI, PARATY = (codigo('RJ', n) for n in ('Rio de Janeiro', 'Niterói', 'Paraty'))
MESES = [f'{a}-{m:02d}' for a in (2024, 2025, 2026) for m in range(1, 13)][:35]  # ate 2026-11


def soma(**k):
    return collections.Counter({(RIO, t, mes): 100 if t == 'roubo' else 40 for t in ('roubo', 'furto') for mes in MESES}) + collections.Counter(k.get('mais', {}))


class Nomes(unittest.TestCase):
    def test_grafia_da_fonte_que_nao_e_a_do_ibge(self):
        for uf, fonte, ibge in (('RJ', 'PARATI', 'Paraty'), ('RS', 'SANTANA DO LIVRAMENTO', "Sant'Ana do Livramento"), ('RS', 'DR MAURICIO CARDOSO', 'Doutor Maurício Cardoso'), ('RS', 'FAZENDA VILA NOVA', 'Fazenda Vilanova')):
            with self.subTest(fonte):
                self.assertEqual(municipios.LUGARES[uf][codigo(uf, fonte)][0], ibge)
        self.assertIsNone(codigo('RJ', 'Cidade Que Nao Existe'))

    def test_todo_municipio_tem_frota(self):
        self.assertEqual({uf: len(l) for uf, l in municipios.LUGARES.items()}, {'AC': 22, 'BA': 417, 'ES': 78, 'MG': 853, 'MS': 79, 'MT': 141, 'RJ': 92, 'RR': 15, 'RS': 497, 'SP': 645})
        for uf, lugares in municipios.LUGARES.items():
            frota = municipios.FROTA['ufs'][uf]
            sem = [lugares[c][0] for c in lugares if frota.get(c, [0, 0])[0] <= 0]
            self.assertLessEqual(len(sem), 1, sem)  # municipio criado ha pouco ainda nao aparece na Senatran


class Pacote(unittest.TestCase):
    def test_doze_meses_contra_doze(self):
        d = montar('RJ', soma(mais={(NITEROI, 'roubo', '2025-12'): 30, (NITEROI, 'roubo', '2025-11'): 7, (NITEROI, 'furto', '2024-11'): 900}), HOJE, '2014-01')
        self.assertEqual((d['inicio'], d['mes_final'], d['unidade']), ('2025-12', '2026-11', 'veiculos'))
        por_nome = {c[1]: c for c in d['cidades']}
        self.assertEqual(por_nome['Rio de Janeiro'][3:], [1200, 480, 1200, 480])
        self.assertEqual(por_nome['Niterói'][3:], [30, 0, 7, 0])
        self.assertEqual(por_nome['Rio de Janeiro'][2], municipios.FROTA['ufs']['RJ'][RIO][0])
        self.assertEqual(len(d['cidades']), 92)  # os sem caso tambem vem: zero e informacao
        self.assertEqual(d['texto'][0], 'De dezembro de 2025 a novembro de 2026, foram 1.710 veículos roubados ou furtados em 2 dos 92 municípios. Nos 12 meses anteriores foram 1.687 (subiu 1%).')

    def test_taxa_de_moto_usa_a_frota_de_motos(self):
        d = montar('SP', {(codigo('SP', 'Santos'), 'roubo', m): 9 for m in MESES}, HOJE, '2024-01', 'motos')
        santos = next(c for c in d['cidades'] if c[1] == 'Santos')
        self.assertEqual(santos[2], municipios.FROTA['ufs']['SP'][santos[0]][1])
        self.assertLess(santos[2], municipios.FROTA['ufs']['SP'][santos[0]][0])
        self.assertIn('motos roubadas ou furtadas', d['texto'][0])

    def test_fonte_que_comeca_tarde_nao_compara(self):
        d = montar('RJ', soma(), HOJE, '2025-01')
        self.assertEqual(d['cidades'][0][5:], [None, None])
        self.assertEqual(d['texto'][1], 'Roubos: 1.200. Furtos: 480. Os arquivos usados não trazem os 12 meses anteriores para comparar.')

    def test_mes_pela_metade_espera(self):
        s = soma()
        s[RIO, 'roubo', '2026-11'] = 10
        self.assertEqual(montar('RJ', s, HOJE, '2014-01')['mes_final'], '2026-10')

    def test_mes_que_nao_acabou_espera_mesmo_quase_cheio(self):
        s = soma(mais={(RIO, 'roubo', '2026-12'): 120, (RIO, 'furto', '2026-12'): 20})
        self.assertEqual(montar('RJ', s, HOJE, '2014-01')['mes_final'], '2026-11')
        self.assertEqual(montar('RJ', s, datetime.date(2027, 1, 4), '2014-01')['mes_final'], '2026-12')

    def test_municipio_de_fora(self):
        poucos = montar('RJ', soma(mais={(None, 'roubo', '2026-03'): 5}), HOJE, '2014-01')
        self.assertEqual(poucos['sem_municipio'], 5)
        with self.assertRaises(MunicipioDesconhecido):
            montar('RJ', soma(mais={(None, 'roubo', '2026-03'): 500}), HOJE, '2014-01')

    def test_ranking_de_taxa_ignora_poucos_casos(self):
        d = montar('RJ', soma(mais={(PARATY, 'furto', '2026-03'): 19}), HOJE, '2014-01')
        self.assertNotIn('Paraty', next(t for t in d['texto'] if t.startswith('Maior taxa')))
        d = montar('RJ', soma(mais={(PARATY, 'furto', '2026-03'): 40}), HOJE, '2014-01')
        self.assertIn('Maior taxa entre os municípios com 20 casos ou mais: ', ' '.join(d['texto']))
        self.assertIn('Paraty', next(t for t in d['texto'] if t.startswith('Maior taxa')))

    def test_mes_do_futuro_fica_fora(self):
        d = montar('RJ', soma(mais={(NITEROI, 'roubo', '2027-05'): 4000}), HOJE, '2014-01')
        self.assertEqual(d['mes_final'], '2026-11')
        self.assertEqual(d['base'], 140 * 35)

    def test_sao_paulo_conta_todas_as_motos(self):
        moto = lambda cc, data: Moto('roubo', 'X', cc, 'SANTOS', None, None, data, 'noite')
        por_ano = {2025: [moto(None, datetime.date(2025, 12, 3)), moto(160, datetime.date(2025, 12, 9)), moto(700, datetime.date(2019, 1, 1)), moto(160, None)]}
        self.assertEqual(municipios.contar_motos(por_ano), {(codigo('SP', 'Santos'), 'roubo', '2025-12'): 2, (codigo('SP', 'Santos'), 'roubo', '2019-01'): 1})


class Leitores(unittest.TestCase):
    def escrever(self, nome, texto, codificacao='utf-8'):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name, nome)
        p.write_text(texto, encoding=codificacao)
        return p

    def test_rio_de_janeiro(self):
        p = self.escrever('m.csv', 'fmun_cod;fmun;ano;mes;roubo_transeunte;roubo_veiculo;furto_veiculos\n3303302;Niterói;2026;3;99;7;4\n3303302;Niterói;2026;4;99;0;1\n', 'latin-1')
        self.assertEqual(municipios.rio_de_janeiro(p), {(NITEROI, 'roubo', '2026-03'): 7, (NITEROI, 'furto', '2026-03'): 4, (NITEROI, 'furto', '2026-04'): 1})

    def test_mato_grosso_do_sul_so_ate_o_mes_inteiro(self):
        cab = 'Nº/ANO,FATO,DATA DO FATO,MUNICÍPIO,CÓDIGO IBGE,BAIRRO\n'
        dias = [*(f'{d:02d}/08/2026' for d in range(1, 32)), '05/09/2026', '20/09/2026']
        linhas = ''.join(f'1/2026,X,{d},CAMPO GRANDE,5002704,CENTRO\n' for d in dias)
        roubo, furto = self.escrever('roubo.csv', '\ufeff' + cab + linhas), self.escrever('furto.csv', '\ufeff' + (cab + linhas).replace(',', ';'))
        s = municipios.mato_grosso_do_sul(roubo, furto, HOJE)
        self.assertEqual(s, {('500270', 'roubo', '2026-08'): 31, ('500270', 'furto', '2026-08'): 31})

    def test_mato_grosso_do_sul_com_um_arquivo_atrasado(self):
        cab = 'DATA DO FATO,CÓDIGO IBGE\n'
        mes = lambda m, dias: ''.join(f'{d:02d}/{m:02d}/2026,5002704\n' for d in range(1, dias + 1))
        roubo = self.escrever('roubo.csv', cab + mes(5, 31) + mes(6, 30))
        furto = self.escrever('furto.csv', cab + mes(5, 31) + mes(6, 30) + mes(7, 31) + mes(8, 31))
        s = municipios.mato_grosso_do_sul(roubo, furto, HOJE)
        self.assertEqual(max(mes for _, _, mes in s), '2026-06')  # julho e agosto sem roubo pareceriam queda
        s = municipios.mato_grosso_do_sul(furto, furto, datetime.date(2026, 8, 31))
        self.assertEqual(max(mes for _, _, mes in s), '2026-07')  # em 31 de agosto o mes ainda nao acabou

    def test_rio_grande_do_sul_confere_o_total(self):
        cab = ['Municípios', 'Furtos', 'Furto de Veículo ', ' Roubo de Veículo']
        linhas = [['ACEGUA', '9', '2', '1'], ['SANTANA DO LIVRAMENTO', '9', '3', '0']]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, '2025-02.xlsx')
            planilha(p, [['Secretaria'], cab, *linhas, ['TOTAL RS', '18', '5', '1'], ['Fonte: X']])
            self.assertEqual(municipios.rio_grande_do_sul([p]), {(codigo('RS', 'Aceguá'), 'furto', '2025-02'): 2, (codigo('RS', 'Aceguá'), 'roubo', '2025-02'): 1, (codigo('RS', "Sant'Ana do Livramento"), 'furto', '2025-02'): 3})
            planilha(p, [cab, *linhas, ['Total RS', '18', '6', '1']])
            with self.assertRaisesRegex(municipios.TotalNaoFecha, '2025-02'):
                municipios.rio_grande_do_sul([p])
            planilha(p, [cab, *linhas])
            with self.assertRaises(municipios.TotalNaoFecha):  # sem a linha do total nao da para conferir
                municipios.rio_grande_do_sul([p])

    def test_acre(self):
        self.assertEqual(municipios.acre([[2026, 'fev', 'Furto de veículo', 'Brasiléia', 4], [2026, 'nov', 'Roubo de veículo', 'Rio Branco', 9], [2026, 'nov', 'Roubo de veículo', None, 1]]),
                         {(codigo('AC', 'Brasiléia'), 'furto', '2026-02'): 4, (codigo('AC', 'Rio Branco'), 'roubo', '2026-11'): 9, (None, 'roubo', '2026-11'): 1})


class Enderecos(unittest.TestCase):
    def test_rio_grande_do_sul_acha_o_ano_novo_com_qualquer_dos_nomes(self):
        nomes = ['indicadores-criminais-2022', 'indicadores-criminais-d-2017', 'indicadores-criminais-de-2025', 'indicadores-criminais-de-2024', 'indicadores-criminais-2026', 'outra-coisa']
        self.assertEqual(brasil.RioGrandeDoSul.anos(nomes), ['indicadores-criminais-de-2024', 'indicadores-criminais-de-2025', 'indicadores-criminais-2026'])
        with self.assertRaises(brasil.RodadaRecusada):
            brasil.RioGrandeDoSul.anos([*nomes, 'indicadores-criminais-2026-novo'])

    def test_rio_grande_do_sul_le_o_mes_no_nome(self):
        recursos = [{'name': 'Indicadores Criminais por Município - Jan 2025', 'url': 'https://dados.rs.gov.br/a/jan.xlsx'}, {'name': 'Indicadores Criminais por Município - Abr 2024 ', 'url': 'https://dados.rs.gov.br/b/abr.xlsx'}]
        self.assertEqual(brasil.RioGrandeDoSul.escolher(recursos), {'2025-01.xlsx': 'https://dados.rs.gov.br/a/jan.xlsx', '2024-04.xlsx': 'https://dados.rs.gov.br/b/abr.xlsx'})
        with self.assertRaises(brasil.RodadaRecusada):  # nome novo nao e ignorado: o mapa ficaria sem um mes, calado
            brasil.RioGrandeDoSul.escolher([{'name': 'Planilha nova', 'url': 'https://dados.rs.gov.br/x.xlsx'}])


if __name__ == '__main__':
    unittest.main()
