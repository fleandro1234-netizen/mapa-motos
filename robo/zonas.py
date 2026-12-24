"""Onde uma rota passa por muito roubo: quadrados de 0,01 grau (cerca de 1 km) cujo bloco de 3 por 3 chega ao limite em 24 meses.

Entram os ROUBOS de motos de qualquer cilindrada: so as acima de 400 cc sao poucas e mudam de lugar de um ano para o outro.
Furto fica fora, porque acontece com a moto parada. Quem le este arquivo e o app que monta rota.
"""
import collections

from robo.gerar import _somar_meses, celula

LIMITE = 60
NOITE = ('noite', 'madrugada')  # das 18h as 6h


def montar(motos, fim):
    """fim = ultimo mes completo, "2026-10"."""
    inicio = _somar_meses(fim, -23)
    roubos = [m for m in motos if m.tipo == 'roubo' and m.lat is not None and m.data and inicio <= f'{m.data:%Y-%m}' <= fim]
    bloco = collections.Counter()
    for (y, x), n in collections.Counter(celula(m.lat, m.lon) for m in roubos).items():
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                bloco[y + dy, x + dx] += n
    com_hora = [m.periodo in NOITE for m in roubos if m.periodo != 'sem']
    return {'desde': inicio, 'ate': fim, 'limite': LIMITE, 'noite': round(100 * sum(com_hora) / len(com_hora)) if com_hora else None,
            'celulas': sorted([y, x, n] for (y, x), n in bloco.items() if n >= LIMITE)}
