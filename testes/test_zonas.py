import datetime
import unittest

from robo import zonas
from robo.motos import Moto

FIM = '2026-10'


def moto(y, x, tipo='roubo', dia='2026-05-10', periodo='noite', local=True):
    return Moto(tipo, 'INVENTADA/UM 160', 160, 'CIDADE INVENTADA', y / 100 + .005 if local else None, x / 100 + .005 if local else None,
                datetime.date.fromisoformat(dia) if dia else None, periodo)


class Zonas(unittest.TestCase):
    def test_quadrado_entra_quando_o_bloco_de_tres_por_tres_chega_ao_limite(self):
        z = zonas.montar([moto(-2360, -4660)] * 60, FIM)
        self.assertEqual(z['celulas'], [[y, x, 60] for y in (-2361, -2360, -2359) for x in (-4661, -4660, -4659)])
        self.assertEqual((z['desde'], z['ate'], z['limite']), ('2024-11', '2026-10', 60))

    def test_um_a_menos_nao_e_zona(self):
        self.assertEqual(zonas.montar([moto(-2360, -4660)] * 59, FIM)['celulas'], [])

    def test_soma_os_vizinhos(self):
        z = zonas.montar([moto(-2360, -4660)] * 30 + [moto(-2360, -4658)] * 30, FIM)
        self.assertEqual({(y, x) for y, x, _ in z['celulas']}, {(y, -4659) for y in (-2361, -2360, -2359)})

    def test_so_roubo_com_local_dentro_dos_24_meses(self):
        base = [moto(-2360, -4660)] * 59
        for fora in (moto(-2360, -4660, tipo='furto'), moto(-2360, -4660, local=False), moto(-2360, -4660, dia='2024-10-31'),
                     moto(-2360, -4660, dia='2026-11-01'), moto(-2360, -4660, dia=None)):
            self.assertEqual(zonas.montar(base + [fora], FIM)['celulas'], [], fora)
        for dentro in ('2024-11-01', '2026-10-31'):
            self.assertEqual(len(zonas.montar(base + [moto(-2360, -4660, dia=dentro)], FIM)['celulas']), 9, dentro)

    def test_parte_da_noite_conta_so_quem_tem_horario(self):
        z = zonas.montar([moto(-2360, -4660, periodo=p) for p in ['noite'] * 5 + ['madrugada'] * 2 + ['tarde'] * 3 + ['sem'] * 50], FIM)
        self.assertEqual(z['noite'], 70)

    def test_sem_horario_nenhum_nao_inventa_parte_da_noite(self):
        self.assertIsNone(zonas.montar([moto(-2360, -4660, periodo='sem')] * 60, FIM)['noite'])

    def test_so_sai_a_soma_nunca_o_boletim(self):
        self.assertEqual(set(zonas.montar([moto(-2360, -4660)] * 60, FIM)), {'desde', 'ate', 'limite', 'noite', 'celulas'})


if __name__ == '__main__':
    unittest.main()
