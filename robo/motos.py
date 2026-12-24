"""Transforma as linhas da SSP-SP em motos: sem repetidos, com cilindrada, modelo, data e periodo."""
import datetime
import hashlib
import re
import unicodedata
from typing import NamedTuple

TIPOS_DE_MOTO = {'MOTOCICLO', 'MOTONETA', 'CICLOMOTO', 'CICLOMOTOR', 'TRICICLO'}
SITUACOES = {'ROUBADO': 'roubo', 'FURTADO': 'furto'}


class Moto(NamedTuple):
    tipo: str  # "roubo" ou "furto"
    modelo: str  # como veio na fonte
    cc: int | None
    cidade: str  # como veio na fonte
    lat: float | None
    lon: float | None
    data: datetime.date | None
    periodo: str


def extrair(linhas):
    """{chave: Moto}, uma por boletim e veiculo. A situacao e filtrada ANTES de tirar repetidos: o mesmo caso volta como "Localizado"."""
    motos = {}
    for d in linhas:
        tipo = SITUACOES.get(d['DESCR_OCORRENCIA_VEICULO'].upper())
        if not tipo or d['DESCR_TIPO_VEICULO'].upper() not in TIPOS_DE_MOTO:
            continue
        chave = hashlib.sha256('|'.join(d[c] for c in ('NOME_DELEGACIA', 'ANO_BO', 'NUM_BO', 'CONT_VEICULO')).encode()).digest()
        if chave in motos:
            continue
        ano = d['ANO_FABRICACAO']
        lat, lon = _ponto(d)
        motos[chave] = Moto(tipo, d['DESCR_MARCA_VEICULO'], cilindrada(d['DESCR_MARCA_VEICULO'], int(ano) if ano.isdigit() else None),
                          d['NOME_MUNICIPIO_CIRC'], lat, lon, _data(d['DATA_OCORRENCIA_BO']), periodo(d['HORA_OCORRENCIA'], d['DESCR_PERIODO']))
    return motos


def sem_repetir(por_ano):
    """{ano: [Moto]}: o boletim que aparece em dois arquivos fica no mais antigo."""
    vistas, saida = set(), {}
    for ano in sorted(por_ano):
        saida[ano] = [m for chave, m in por_ano[ano].items() if chave not in vistas]
        vistas |= por_ano[ano].keys()
    return saida


def _ponto(d):
    if d['LOGRADOURO'].upper().startswith('VEDA'):
        return None, None
    try:
        lat, lon = float(d['LATITUDE']), float(d['LONGITUDE'])
    except ValueError:
        return None, None
    return (lat, lon) if -25.4 < lat < -19.7 and -53.2 < lon < -44.1 else (None, None)


def _data(serial):
    try:
        return datetime.date(1899, 12, 30) + datetime.timedelta(int(float(serial)))
    except (ValueError, OverflowError):
        return None


def sem_acento(texto):
    return unicodedata.normalize('NFD', texto).encode('ascii', 'ignore').decode()


def periodo(hora, descricao):
    """A hora vale mais; sem ela, vale a descricao do boletim."""
    try:
        h = float(hora)
        if 0 <= h < 1:
            return ('madrugada', 'manha', 'tarde', 'noite')[int(h * 4 + 1e-9)]
    except ValueError:
        pass
    d = sem_acento(descricao).upper()
    return next((p for p in ('madrugada', 'manha', 'tarde', 'noite') if p.upper() in d), 'sem')


# ---------------------------------------------------------------- cilindrada

_NAO_E_MOTO = re.compile(r'^(I/|IMP/|R/)?(FIAT|CHEV|GM\b|VW|VOLKS|FORD|RENAULT|HYUNDAI|TOYOTA|NISSAN|PEUGEOT/(20|30)|CITROEN|JEEP)|HONDA/(FIT|CIVIC|CITY|HR-?V|WR-?V)|MOTOR-?CASA|QUADRICICLO|AUTOMOVEL|CFORCE|OUTLANDER|\d{3,4} ?W\b|WANGPAI|LIFAN 1200DT')
_BMW = re.compile(r'\b([FRKSGC]) ?(\d{3,4})')
_NUMERO = re.compile(r'(?<!\d)(\d{2,4})(?!\d)')
# nomes em que o numero escrito nao e a cilindrada (MT03 = 321) ou engana (R3 WGP 60TH)
_ANTES = [(re.compile(p), cc) for p, cc in [
    (r'MT ?-?0?3\b|(\b|YZF)R3\b', 321), (r'MT ?-?0?7\b|\bR7\b', 689), (r'MT ?-?0?9\b', 890), (r'MT ?-?10\b|(\b|YZF)R1M?\b', 998), (r'(\b|YZF)R6\b', 600), (r'FZ-?15', 150), (r'\bR15\b', 155),
    (r'BONN?EVI?', 900), (r'NC ?-?700', 670), (r'NC ?-?75\d|X-?ADV', 745),
]]
# so quando o nome nao traz numero nenhum
_DEPOIS = [(re.compile(p), cc) for p, cc in [
    (r'\bFZ-?6|XJ-?6', 600), (r'\bFZ-?25', 250), (r'\bER-?6', 650), (r'ZX ?-?6', 636), (r'ZX ?-?10', 998), (r'ZX ?-?4', 399), (r'\bH2', 998),
    (r'VERSYS|VULCAN', 650), (r'TIGER ?EXPL', 1215), (r'TIGER ?(XR|XC)', 800), (r'TIGER ?SPORT|TRIDENT', 660), (r'STREET ?TRIPLE|DAYTONA', 765),
    (r'SPEED ?TRIPLE', 1050), (r'ROCKET', 2300), (r'STREET ?(SCRAMBLER|TWIN|T\b)|TRIUMPH.SCRAMBLER', 900), (r'THRUXTON|SPEED ?TWIN', 1200),
    (r'HORNET', 600), (r'SHADOW', 750), (r'TRANSALP', 700), (r'AFRICA', 1084), (r'GOLD ?WING', 1800), (r'\bNX-?4|FALCON', 400), (r'SAHARA', 300),
    (r'FIREBLADE', 1000), (r'HAYABUSA', 1300), (r'B-?KING', 1340), (r'GSX-?8|GSX-?S8', 776), (r'GLADIUS', 645), (r'BOULEV|MARAUDER', 800), (r'INAZUMA', 250),
    (r'SUPER ?METEOR|INTERCEPTOR|CONTINENTAL', 648), (r'HIMALAYA|SCRAM\b', 411), (r'CLCHROME', 500), (r'ENFIELD? (CLASSIC|BULLET|METEOR|HUNTER)|\bRE/(CLASSIC|METEOR|HUNTER|ROYAL)', 350),
    (r'DUKE II\b', 640), (r'DRAG ?STAR', 650), (r'MID\w*\.? ?(NIGHT)? ?STAR', 950), (r'MULTISTRADA|MTS', 1158), (r'DUCATI|BUELL', 1000), (r'INDIAN', 1200), (r'GUZZI', 750), (r'RSV-?4', 1000),
    (r'T-?MAX', 530), (r'X-?MAX', 250), (r'N-?MAX|AEROX', 160), (r'CITYCOM', 300), (r'MAXSYM', 400), (r'\bPCX|\bADV\b', 150), (r'BURGMAN|MOTTOCA', 125), (r'INTRUDER', 125),
    (r'TWISTER|LANDER|TORNADO', 250), (r'BIZ|\bPOP|\bCG\b|TITAN|\bFAN\b|BROS|\bNXR|START|CARGO|\bLEAD|ELITE|FACTOR\b|CROSSER|YBR|\bNEO|FLUO', 150),
]]
_HARLEY = re.compile(r'HARLEY|\bH-D\b|H\.DAVIDSON')
_MARCA_GRANDE = re.compile(r'TRIUMPH|TRIUNPH|DUCATI|BUELL|INDIAN')  # numero abaixo de 300 no nome e edicao, nao cilindrada


def cilindrada(modelo, ano):
    """Cilindrada em cc lida do texto do modelo; None quando o texto nao permite dizer."""
    m = re.sub(r'\s+', ' ', modelo.upper()).strip()
    if not m or _NAO_E_MOTO.search(m):
        return None
    if re.search(r'\bFZ ?-?1\b', m):  # a FZ15 (150 cc) chega cortada como "FZ1"; a FZ1 de 998 cc saiu de linha antes de 2017
        return None if ano is None else 150 if ano >= 2017 else 998
    if re.search(r'\bMT ?-?01\b', m):  # MT-01 de 1.670 cc ate 2012; depois disso e outra moto com o nome errado
        return 1670 if ano is not None and ano <= 2012 else None
    if 'BMW' in m:
        if re.search(r'NINE ?T|R 12\b', m):
            return 1170
        x = _BMW.search(m) or re.search(r'(\b)(\d{3,4})\b', m)  # carro da BMW traz letra colada no fim: 316I
        return None if not x else 313 if x.group(2) == '310' else int(x.group(2))
    grande = bool(_HARLEY.search(m) or _MARCA_GRANDE.search(m))
    for padrao, cc in _ANTES:
        if padrao.search(m):
            return cc
    numeros = [int(n) for n in _NUMERO.findall(m.split('/', 1)[-1])]
    numeros = [n for n in numeros if (300 if grande else 49) <= n <= 2300 and not 1980 <= n <= 2030]
    if numeros:
        return numeros[0]
    for padrao, cc in _DEPOIS:
        if padrao.search(m):
            return cc
    return 1200 if _HARLEY.search(m) else None


def faixa(cc):
    if cc is None:
        return None
    return 'ate300' if cc <= 300 else '301a400' if cc <= 400 else 'media' if cc <= 700 else 'alta'


# ---------------------------------------------------------------- texto livre

_PLACA_NOVA = re.compile(r'[A-Z]\W*[A-Z]\W*[A-Z]\W*\d\W*[A-Z]\W*\d\W*\d(?!\W*\d)')  # com espaco em qualquer lugar
_PLACA_ANTIGA = re.compile(r'(?<![A-Z])([A-Z]{3})[\s./-]{0,2}(\d{4}|\d\d\W\d\d)(?!\d)')
_CHASSI_OU_DOCUMENTO = re.compile(r'\b(?=[A-Z0-9]*\d{5})[A-Z0-9]{17}\b|\d{7}|9\d{4}\W?\d{4}|\d{4}-\d{4}|\d{3}\.\d{3}\.\d{3}-\d\d')
# tres letras e quatro numeros tambem e nome de moto grande (CBR 1000): so passam estas, com numero de cilindrada
_NOME_DE_MOTO = set('BMW CBR CRF CTX FJR FZS GSX GTL GTR KTM MTS RSV SMT TIG VFR VMX VTX XJR XTZ XVS XVZ YZF ZRX ZZR'.split())


def dado_pessoal(texto):
    """O campo de marca e digitado a mao na delegacia, e ja veio placa ali. Na duvida, responde que sim: perde-se um nome, nunca um caso."""
    t = sem_acento(texto).upper()
    antiga = any(letras not in _NOME_DE_MOTO or not numeros.isdigit() or not 900 <= int(numeros) <= 2500 for letras, numeros in _PLACA_ANTIGA.findall(t))
    return bool(antiga or _PLACA_NOVA.search(t) or _CHASSI_OU_DOCUMENTO.search(t))


# ---------------------------------------------------------------- nome para mostrar

_MARCAS = [(re.compile(p), nome) for p, nome in [
    (r'ROYAL ENFIELD?|R\.? ?ENFIELD|^(I/)?RE\b(/ROYAL)?', 'Royal Enfield'), (r'HARLEY[- ]?D(AVIDSON)?\b|H-D|H\.DAVIDSON', 'Harley-Davidson'),
    (r'TRIUMPH|TRIUNPH', 'Triumph'), (r'KAWASAKI|KAWAZAKI', 'Kawasaki'), (r'HONDA', 'Honda'), (r'YAMAHA', 'Yamaha'), (r'SUZUKI', 'Suzuki'), (r'BMW', 'BMW'),
    (r'DUCATI', 'Ducati'), (r'KTM', 'KTM'), (r'BAJAJ', 'Bajaj'), (r'DAFRA', 'Dafra'), (r'ZONTES', 'Zontes'), (r'KASINSKI', 'Kasinski'), (r'BUELL', 'Buell'),
    (r'HUSQVARNA', 'Husqvarna'), (r'APRILIA', 'Aprilia'), (r'INDIAN', 'Indian'), (r'GUZZI', 'Moto Guzzi'), (r'MV ?AGUSTA', 'MV Agusta'), (r'BENELLI', 'Benelli'), (r'CFMOTO', 'CFMoto'),
]]
_IMPORTADOR = re.compile(r'^(I|IMP|H|Y|JTA|JTZ|AVA|BRAMONT)\b[/ -]*')
_ACABAMENTO = re.compile(r'\b(ABS|NULL|DCT|LE)\b')
_GRAFIA = {'HIMALAYA': 'HIMALAYAN'}
_SEM_NOME = re.compile(r'(SEM|NAO) ?(INFORMA|MODELO|MARCA)|(OUTR[OA]S?|DESCONHECID[OA]|IGNORAD[OA])\b')


def nome_modelo(bruto):
    """("Honda", "CB 500X"): junta as grafias do mesmo modelo; a chave de comparacao ignora espaco e hifen."""
    m = re.sub(r'\s+', ' ', bruto.upper()).strip()
    marca = ''
    for padrao, nome in _MARCAS:
        if padrao.search(m):
            marca, m = nome, padrao.sub(' ', m, count=1)
            break
    m = _ACABAMENTO.sub(' ', _IMPORTADOR.sub('', m.strip()))
    m = re.sub(r'\s+', ' ', m).strip(' /-')
    if not marca and _SEM_NOME.match(sem_acento(m)):
        return 'Outra', 'sem modelo'
    return marca or 'Outra', _GRAFIA.get(m, m) or 'sem modelo'
