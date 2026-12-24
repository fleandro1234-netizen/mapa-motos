import tempfile
import unittest
from pathlib import Path

from robo.motos import cilindrada, extrair, faixa, nome_modelo, periodo, sem_repetir
from robo.planilha import ColunaFaltando, ler
from testes.planilha_falsa import COLUNAS, escrever, linha


class Cilindrada(unittest.TestCase):
    def test_modelos(self):
        casos = [
            # a FZ15 de 150 cc chega com o nome cortado para "FZ1"; a FZ1 antiga tem 998 cc
            ("I/YAMAHA FAZER FZ1", 2023, 150), ("I/YAMAHA FZ1", 2008, 998), ("I/YAMAHA FAZER FZ1", None, None),
            ("YAMAHA/FZ15 FAZER ABS", 2024, 150), ("I/YAMAHA YZFR6 WGPANNIED", 2010, 600),
            ("I/YAMAHA MT 01", 2024, None), ("I/YAMAHA MT 01", 2008, 1670),
            ("YAMAHA/MT03 ABS", 2022, 321), ("YAMAHA/MT07 ABS", 2022, 689), ("YAMAHA/MT09 TRACER", 2020, 890),
            ("YAMAHA/YZF R3 WGP 60TH", 2022, 321), ("YAMAHA/YZF R3 MONSTER", 2020, 321), ("I/YAMAHA YZF R1", 2012, 998),
            ("I/YAMAHA YZF R6", 2010, 600), ("YAMAHA/XJ6 N", 2013, 600), ("YAMAHA/XT 660R", 2014, 660),
            # o numero escrito no nome vale mais que a familia
            ("KAWASAKI/VERSYS-X 300 TR", 2020, 300), ("I/KAWASAKI VERSYS 300 TR", 2021, 300), ("KAWASAKI/VERSYS 1000 ABS", 2019, 1000),
            ("KAWASAKI/VERSYS ABS", 2018, 650), ("HONDA/CB 500 HORNET", 2025, 500), ("HONDA/CB 750 HORNET", 2025, 750),
            ("I/HONDA HORNET", 2010, 600), ("HONDA/VT600C SHADOW", 2003, 600), ("RE/SUPER METEOR 650", 2024, 650),
            ("I/ROYAL ENFIELD CGT 650", 2023, 650), ("I/KTM 890 FACTORY", 2022, 890), ("I/KTM 1290 SUPER ADV S", 2022, 1290),
            # nomes que pareciam Harley, ou grandes, e nao sao
            ("YAMAHA/FLUO 125", 2024, 125), ("DAFRA/CITYCOM HD 300I", 2020, 300), ("KASINSKI/FLASH K 150", 2012, 150),
            ("H/HONDA XL 125 S", 1986, 125), ("TRAXX/JH250GY 5A", 2012, 250),
            ("HARLEY DAVIDSON/FLSTF", 2012, 1200), ("HARLEY DAVIDSON/XL883N", 2012, 883), ("HARLEY-DAVIDSON/FL 115TH", 2018, 1200),
            ("BMW/R1250GS A", 2022, 1250), ("BMW/G310 GS", 2022, 313), ("BMW/R1300GS OPTION 719", 2024, 1300), ("I/BMW K 1300 R", 2010, 1300),
            ("I/BMW 850-R", 1997, 850), ("I/BMW R NINE T URBAN GS", 2018, 1170), ("BMW/316I", 2014, None), ("I/BMW 120I", 2010, None),
            ("KAWASAKI/NINJA ZX-6R", 2020, 636), ("I/KAWASAKI NINJA ZX 10R", 2010, 998), ("KAWASAKI/ER-6N", 2012, 650),
            ("TRIUMPH/BONNEVILLE T100", 2015, 900), ("TRIUMPH/TIGER EXPL XCX", 2016, 1215), ("I/TRIUMPH TIGER1050ABSSE", 2012, 1050),
            ("TRIUMPH/SPEED 400", 2024, 400), ("DUCATI/MULTISTRADA V4 S", 2022, 1158), ("I/ROYAL ENFIELD HIMALAYA", 2021, 411),
            ("HONDA/NX-4 FALCON", 2008, 400), ("HONDA/NC 700X", 2014, 670), ("HONDA/NC 750X", 2020, 745),
            ("JTA/SUZUKI BURGMAN I", 2013, 125), ("HONDA/BIZ 125 ES", 2015, 125), ("HONDA/CG TITAN", 2005, 150),
            ("H/HONDA", 2020, None), ("I/TRIUMPH TIGER", 2010, None), ("SHINERAY/SE2", 2024, None), ("QINGQI MARS 1000W", 2024, None), ("I/WANGPAI WP1500DT-5", 2024, None), ("R/FIAT 418C", 1980, None), ("", None, None),
            # carro digitado como moto nao vira moto grande
            ("FIAT/UNO 1000", 1994, None), ("CHEVROLET/ONIX 1.0MT LS", 2015, None), ("I/MOTOR-CASA CAMINHAO", 2000, None), ("I/CFMOTO CFORCE CF600", 2020, None),
        ]
        for modelo, ano, esperado in casos:
            with self.subTest(modelo=modelo, ano=ano):
                self.assertEqual(cilindrada(modelo, ano), esperado)

    def test_faixas(self):
        casos = [(300, "ate300"), (301, "301a400"), (400, "301a400"), (401, "media"), (700, "media"), (701, "alta"), (None, None)]
        for cc, esperado in casos:
            with self.subTest(cc=cc):
                self.assertEqual(faixa(cc), esperado)


class NomeDoModelo(unittest.TestCase):
    def test_junta_grafias(self):
        casos = [
            ("HONDA/CB 500X", ("Honda", "CB500X")), ("I/HONDA CB 500 X", ("Honda", "CB500X")),
            ("YAMAHA/MT-03", ("Yamaha", "MT03")), ("YAMAHA/MT03 ABS", ("Yamaha", "MT03")),
            ("JTA-SUZUKI/V-STROM650 XT", ("Suzuki", "VSTROM650XT")), ("RE/HIMALAYAN", ("Royal Enfield", "HIMALAYAN")),
            ("I/ROYAL ENFIELD HIMALAYA", ("Royal Enfield", "HIMALAYAN")), ("H-D/RA1250S", ("Harley-Davidson", "RA1250S")), ("HARLEYDAVIDSON/FLHTCI", ("Harley-Davidson", "FLHTCI")),
            ("BRAMONT/TRIUMPH DAYT 675", ("Triumph", "DAYT675")), ("I/ TRIUMPH TIGER 800", ("Triumph", "TIGER800")),
        ]
        for bruto, (marca, chave) in casos:
            with self.subTest(bruto=bruto):
                m, modelo = nome_modelo(bruto)
                self.assertEqual((m, "".join(c for c in modelo if c.isalnum())), (marca, chave))


class Periodo(unittest.TestCase):
    def test_hora_e_descricao(self):
        casos = [("0", "NULL", "madrugada"), ("0.2499", "", "madrugada"), ("0.25", "", "manha"), ("0.5", "", "tarde"),
                 ("0.8333", "NULL", "noite"), ("NULL", "A noite", "noite"), ("", "Pela manhã", "manha"), ("NULL", "De madrugada", "madrugada"),
                 ("", "A tarde", "tarde"), ("NULL", "Em hora incerta", "sem"), ("NULL", "NULL", "sem"), ("1.5", "NULL", "sem")]
        for hora, descr, esperado in casos:
            with self.subTest(hora=hora, descr=descr):
                self.assertEqual(periodo(hora, descr), esperado)


class Extrair(unittest.TestCase):
    def test_localizado_antes_nao_esconde_o_roubo(self):
        linhas = [linha(DESCR_OCORRENCIA_VEICULO="Localizado"), linha(), linha()]
        motos = extrair(linhas).values()
        self.assertEqual([(m.tipo, m.modelo) for m in motos], [("roubo", "HONDA/CB 500X")])

    def test_duas_motos_no_mesmo_boletim(self):
        self.assertEqual(len(extrair([linha(), linha(CONT_VEICULO="2", DESCR_OCORRENCIA_VEICULO="Furtado")])), 2)

    def test_mesmo_boletim_em_dois_arquivos(self):
        de_2025, de_2026 = extrair([linha()]), extrair([linha(), linha(NUM_BO="2")])
        self.assertEqual([len(m) for m in sem_repetir({2026: de_2026, 2025: de_2025}).values()], [1, 1])

    def test_so_moto(self):
        tipos = ["AUTOMOVEL", "QUADRICICLO", "MOTOR-CASA", "BICICLETA", "Motociclo", "Motoneta", "Ciclomoto", "Triciclo"]
        linhas = [linha(NUM_BO=str(i), DESCR_TIPO_VEICULO=t) for i, t in enumerate(tipos)]
        self.assertEqual(len(extrair(linhas)), 4)

    def test_endereco_vedado_e_ponto_fora_do_estado_ficam_sem_local(self):
        linhas = [linha(NUM_BO="1", LOGRADOURO="VEDAÇÃO DA DIVULGAÇÃO DOS DADOS"), linha(NUM_BO="2", LATITUDE="0", LONGITUDE="0"),
                  linha(NUM_BO="3", LATITUDE="NULL"), linha(NUM_BO="4")]
        self.assertEqual([m.lat for m in extrair(linhas).values()], [None, None, None, -23.5512])


class Planilha(unittest.TestCase):
    def test_le_so_as_colunas_permitidas(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "x.xlsx")
            escrever(p, [linha(NOME_MUNICIPIO_CIRC="S.JOSÉ & CIA")])
            lidas = list(ler(p))
        self.assertEqual(lidas[0]["NOME_MUNICIPIO_CIRC"], "S.JOSÉ & CIA")
        self.assertEqual(lidas[0]["DESCR_MARCA_VEICULO"], "HONDA/CB 500X")
        self.assertNotIn("PLACA_VEICULO", lidas[0])
        self.assertNotIn("NUMERO_LOGRADOURO", lidas[0])

    def test_coluna_que_sumiu(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "x.xlsx")
            escrever(p, [linha()], [c for c in COLUNAS if c != "DESCR_MARCA_VEICULO"])
            with self.assertRaisesRegex(ColunaFaltando, "DESCR_MARCA_VEICULO"):
                list(ler(p))


if __name__ == "__main__":
    unittest.main()
