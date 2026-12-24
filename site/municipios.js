// A vista por municipio: taxa, marca de poucos casos, cor, busca. Sem tela aqui: tudo o que decide um numero tem teste.
import { mesCurto, numero, ordem, partes, percentual, poucos, rotulo, taxa } from './filtros.js';

export const SO_VEICULOS = ['RJ', 'RS', 'MS', 'AC'];
export const COM_MUNICIPIO = ['SP', 'BA', 'ES', 'MG', 'MT', 'RR', ...SO_VEICULOS];
const SOMA_TUDO = 'o estado publica por município, mas soma todos os crimes contra o patrimônio';
const EM_GERAL = 'o estado publica furto e roubo por município, mas não separa os de veículo';
const NAO_ACHEI = 'não encontrei esse dado aberto';
/** Por que o estado fica cinza no mapa por municipio. */
export const SEM_MUNICIPIO = {
  CE: SOMA_TUDO, PE: SOMA_TUDO, PA: EM_GERAL, PR: EM_GERAL, RN: EM_GERAL, TO: EM_GERAL,
  RO: 'o estado publica por município, mas sem o roubo e o furto de veículo', PI: 'o estado publica só o total', AM: 'o estado publica só por zona de Manaus',
  DF: 'o Distrito Federal é um município só, e o número dele é este do mapa por estado',
  AL: NAO_ACHEI, AP: NAO_ACHEI, GO: NAO_ACHEI, MA: NAO_ACHEI, PB: NAO_ACHEI, SC: NAO_ACHEI, SE: NAO_ACHEI,
};
export const RAMPA = ['#6e511d', '#9a7228', '#d9a441', '#f0cb80', '#fff1cf']; // no fundo escuro, mais claro = mais casos
const APAGADA = '#2c1d06'; // marrom, e nao cinza: cinza e o estado sem dado
const SEM_CASO = '#1e1e1e';
const MENOS_DE_5 = '#2f2b24';
const FIRME = 20; // casos em 12 meses; abaixo disso a taxa muda muito de um ano para o outro

/** De 1 a 4 casos todos empatam e ficam pelo nome. */
export const maisCasos = (a, b) => ordem(b.n) - ordem(a.n) || a.nome.localeCompare(b.nome, 'pt-BR');

/** Da maior para a menor quantidade. "ate" e o ultimo mes da conta, que muda de estado para estado. */
export function porMunicipio({ cidades, mes_final: ate }) {
  return cidades.map(([c, nome, frota, roubos, furtos, roubosAntes, furtosAntes]) => {
    const n = roubos + furtos;
    const antes = roubosAntes === null ? null : roubosAntes + furtosAntes;
    return { c, nome, frota, roubos, furtos, n, antes, taxa: frota ? (n * 10000) / frota : null, pct: antes === null ? null : percentual(n, antes), firme: n >= FIRME, ate };
  }).sort(maisCasos);
}

/** Taxa que ganha a cor mais clara: 95 de cada 100 municipios com casos suficientes ficam ate ela. */
export function tetoDe(lista) {
  const taxas = (filtro) => lista.filter((m) => m.taxa && filtro(m)).map((m) => m.taxa).sort((a, b) => a - b);
  const firmes = taxas((m) => m.firme);
  return firmes.length ? firmes[Math.ceil(firmes.length * 0.95)] ?? firmes.at(-1) : taxas(() => true).at(-1) ?? 1;
}

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const misturar = (a, b, t) => '#' + rgb(a).map((v, i) => Math.round(v + (rgb(b)[i] - v) * t).toString(16).padStart(2, '0')).join('');

export function cor(m, teto) {
  if (!m.n || m.taxa === null) return SEM_CASO;
  if (poucos(m.n)) return MENOS_DE_5;
  const t = Math.min(1, m.taxa / teto) * (RAMPA.length - 1);
  const i = Math.min(RAMPA.length - 2, Math.floor(t));
  const viva = misturar(RAMPA[i], RAMPA[i + 1], t - i);
  return m.firme ? viva : misturar(viva, APAGADA, 0.6);
}

const variacao = (pct) => (pct === null ? '' : pct === 0 ? ' (estável)' : ` (${pct > 0 ? 'subiu' : 'caiu'} ${Math.abs(pct)}%)`);

/** As linhas que aparecem ao tocar no municipio. */
export function dizer(m, unidade) {
  const quando = `em 12 meses, até ${mesCurto(m.ate)}`;
  if (!m.n) return [`Nenhum caso ${quando}`];
  if (poucos(m.n)) return [`Menos de 5 casos ${quando}`];
  const [roubos, furtos] = partes(m);
  return [...(m.taxa === null ? [] : [`${taxa(m.taxa)} por 10 mil ${unidade === 'motos' ? 'motos' : 'veículos'}`]),
    `Roubos: ${roubos}. Furtos: ${furtos}.`,
    `${numero(m.n)} ${quando}` + (m.antes === null ? '' : `, contra ${m.antes ? rotulo(m.antes) : 'nenhum'} nos 12 anteriores${variacao(m.pct)}`),
    ...(m.firme ? [] : ['Poucos casos: a taxa muda muito de um ano para o outro.'])];
}

const simples = (t) => t.normalize('NFD').replace(/[\u0300-\u036f'’`]/g, '').replace(/[-\s]+/g, ' ').toLowerCase().trim();

/** Aceita "Bom Jesus" e "Bom Jesus (RS)": ha nomes que se repetem de um estado para o outro. */
export function procurar(lista, texto) {
  const [, nome, uf] = /^(.*?)(?:\s*\(([a-z]{2})\))?\s*$/i.exec(texto);
  const q = simples(nome);
  const achados = lista.filter((m) => simples(m.nome).includes(q) && (!uf || m.uf === uf.toUpperCase()));
  const perto = (m) => (simples(m.nome) === q ? 0 : simples(m.nome).startsWith(q) ? 1 : 2);
  return achados.sort((a, b) => perto(a) - perto(b));
}

/** Os contornos do IBGE com a cor, a altura e o texto de cada municipio. */
export function juntar(contornos, lista, teto, unidade, uf) {
  const por = new Map(lista.map((m) => [m.c, m]));
  return contornos.features.map(({ type, geometry, properties: { c } }) => {
    const m = por.get(c);
    return { type, geometry, properties: { c, nome: m.nome, uf, cor: cor(m, teto), altura: poucos(m.n) ? 0 : Math.min(1, (m.taxa ?? 0) / teto), texto: dizer(m, unidade).join('\n') } };
  });
}

/** "BA, MG e RJ até nov/2026; RS até out/2025": cada estado publica ate uma data. */
export function datasDe(pacotes) {
  const por = {};
  for (const { uf, mes_final: mes } of pacotes) (por[mes] ??= []).push(uf);
  return Object.keys(por).sort().reverse().map((mes) => `${por[mes].sort().join(', ').replace(/, (\w+)$/, ' e $1')} até ${mesCurto(mes)}`).join('; ');
}

/** RJ, RS, MS e AC so tem este dado; nos outros a pessoa escolhe. */
export function verPorMunicipio(texto, uf) {
  return SO_VEICULOS.includes(uf) || (new URLSearchParams(texto).get('ver') === 'municipios' && (!uf || COM_MUNICIPIO.includes(uf)));
}
