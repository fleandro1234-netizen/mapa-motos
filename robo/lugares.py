"""Uma vez so (a divisa nao muda toda semana): contorno dos estados e centro dos municipios, a partir do IBGE.

    python3 -m robo.lugares dados/bruto-ibge

Entrada: malhas v3 do IBGE em GeoJSON, qualidade minima (estados.json e mun-<UF>.json), e localidades.json ([[codigo, nome], ...]).
Saida: site/estados.json (contorno) e robo/lugares.json ({UF: {codigo de 6 digitos: [nome, x, y]}}, em centesimos de grau).
"""
import json
import sys
from pathlib import Path

UFS = {11: ('RO', 'Rondônia'), 12: ('AC', 'Acre'), 13: ('AM', 'Amazonas'), 14: ('RR', 'Roraima'), 15: ('PA', 'Pará'), 16: ('AP', 'Amapá'), 17: ('TO', 'Tocantins'),
       21: ('MA', 'Maranhão'), 22: ('PI', 'Piauí'), 23: ('CE', 'Ceará'), 24: ('RN', 'Rio Grande do Norte'), 25: ('PB', 'Paraíba'), 26: ('PE', 'Pernambuco'), 27: ('AL', 'Alagoas'), 28: ('SE', 'Sergipe'), 29: ('BA', 'Bahia'),
       31: ('MG', 'Minas Gerais'), 32: ('ES', 'Espírito Santo'), 33: ('RJ', 'Rio de Janeiro'), 35: ('SP', 'São Paulo'), 41: ('PR', 'Paraná'), 42: ('SC', 'Santa Catarina'), 43: ('RS', 'Rio Grande do Sul'),
       50: ('MS', 'Mato Grosso do Sul'), 51: ('MT', 'Mato Grosso'), 52: ('GO', 'Goiás'), 53: ('DF', 'Distrito Federal')}


def centro(geometria):
    """Centro da maior parte do municipio (area assinada), em centesimos de grau."""
    maior = (0, 0, 0)
    for poligono in geometria['coordinates'] if geometria['type'] == 'MultiPolygon' else [geometria['coordinates']]:
        a = cx = cy = 0
        for (x0, y0), (x1, y1) in zip(poligono[0], poligono[0][1:]):
            f = x0 * y1 - x1 * y0
            a, cx, cy = a + f, cx + (x0 + x1) * f, cy + (y0 + y1) * f
        if abs(a) > abs(maior[0]):
            maior = (a, cx / (3 * a), cy / (3 * a))
    return round(maior[1] * 100), round(maior[2] * 100)


def main(pasta):
    nomes = {str(c): n for c, n in json.loads((pasta / 'localidades.json').read_text(encoding='utf-8'))}
    lugares = {}
    for uf in ('BA', 'ES', 'MG', 'MT', 'RR'):
        malha = json.loads((pasta / f'mun-{uf}.json').read_text(encoding='utf-8'))
        lugares[uf] = {f['properties']['codarea'][:6]: [nomes[f['properties']['codarea']], *centro(f['geometry'])] for f in malha['features']}
    raiz = Path(__file__).resolve().parent
    (raiz / 'lugares.json').write_text(json.dumps(lugares, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    estados = {'type': 'FeatureCollection', 'features': []}
    for f in sorted(json.loads((pasta / 'estados.json').read_text(encoding='utf-8'))['features'], key=lambda f: f['properties']['codarea']):
        sigla, nome = UFS[int(f['properties']['codarea'])]
        partes = f['geometry']['coordinates'] if f['geometry']['type'] == 'MultiPolygon' else [f['geometry']['coordinates']]
        estados['features'].append({'type': 'Feature', 'properties': {'uf': sigla, 'nome': nome, 'centro': [v / 100 for v in centro(f['geometry'])]},
                                    'geometry': {'type': 'MultiPolygon', 'coordinates': [[[[round(x, 3), round(y, 3)] for x, y in anel] for anel in p] for p in partes]}})
    (raiz.parent / 'site/estados.json').write_text(json.dumps(estados, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print({uf: len(l) for uf, l in lugares.items()}, len(estados['features']))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
