// Filtra e soma. Sem tela aqui: tudo o que decide um numero esta neste arquivo e tem teste.

export const PADRAO = Object.freeze({ tipo: '', faixas: ['media', 'alta'], marca: '', modelo: '', cidade: '', periodo: '', ano: '' });
const SIMPLES = ['tipo', 'marca', 'modelo', 'cidade', 'periodo', 'ano'];
const MINIMO_POR_AREA = 5;
const BASE_MINIMA = 20; // a mesma do robo: abaixo disso porcentagem engana

const milhar = new Intl.NumberFormat('pt-BR');
export const numero = (n) => milhar.format(n);
export const rotulo = (n) => (n < MINIMO_POR_AREA ? 'menos de 5' : numero(n));
export const poucos = (n) => n < MINIMO_POR_AREA;
/** Para por em ordem sem contar o que a pagina esconde: de 1 a 4 todos empatam. */
export const ordem = (n) => (poucos(n) ? Math.sign(n) : n);
export const mesCurto = (m) => `${'jan fev mar abr mai jun jul ago set out nov dez'.split(' ')[m.slice(5) - 1]}/${m.slice(0, 4)}`;
export const taxa = (v) => v.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
/** Em Sao Paulo cada linha e uma moto; nos outros estados a linha traz quantas, somadas por municipio. */
const peso = (m, i) => m.n?.[i] ?? 1;
export const percentual = (atual, anterior) => (anterior < BASE_MINIMA || (atual > 0 && poucos(atual)) ? null : Math.round(((atual - anterior) * 100) / anterior));

/** Fora de Sao Paulo sao poucas as motos acima de 400 cc: a pagina abre com todas. */
export const padraoDe = (m) => ({ ...PADRAO, faixas: m.n ? opcoesDe(m).faixas : PADRAO.faixas });

export function filtrar(m, f) {
  const faixas = new Set(f.faixas.map((v) => m.faixas.indexOf(v)));
  const tipo = m.tipos.indexOf(f.tipo);
  const periodo = m.periodos.indexOf(f.periodo);
  const cidade = m.cidades.indexOf(f.cidade);
  const modelos = m.modelos.map(([marca, modelo]) => (!f.marca || marca === f.marca) && (!f.modelo || modelo === f.modelo));
  const meses = m.meses.map((mes) => !f.ano || mes.slice(0, f.ano.length) === f.ano);
  const saida = [];
  for (let i = 0; i < m.mes.length; i++) {
    if (faixas.has(m.faixa[i]) && (tipo < 0 || m.tipo[i] === tipo) && (periodo < 0 || m.periodo[i] === periodo) && (cidade < 0 || m.cidade[i] === cidade)
      && modelos[m.modelo[i]] && meses[m.mes[i]]) saida.push(i);
  }
  return saida;
}

export function somar(m, indices) {
  const roubo = m.tipos.indexOf('roubo');
  let n = 0;
  let roubos = 0;
  for (const i of indices) {
    n += peso(m, i);
    if (m.tipo[i] === roubo) roubos += peso(m, i);
  }
  return { n, roubos, furtos: n - roubos };
}

/** [roubos, furtos] para a tela. Se um dos dois tem de 1 a 4, somem os dois: senao bastaria subtrair do total. */
export function partes({ roubos, furtos }) {
  const esconder = [roubos, furtos].some((v) => v > 0 && poucos(v));
  return [roubos, furtos].map((v) => (esconder ? 'oculto' : numero(v)));
}

/** Junta as motos em quadrados. passo 1 = 0,01 grau (1 km); 2 = 2 km; 10 = 10 km. No dado por municipio, um quadrado por cidade, no centro dela. */
export function porArea(m, indices, passo) {
  const areas = new Map();
  let semLocal = 0;
  for (const i of indices) {
    const quantas = peso(m, i);
    if (m.x[i] === null) { semLocal += quantas; continue; }
    const [x, y] = [m.x[i], m.y[i]].map((v) => (m.n ? v / passo - 0.5 : Math.floor(v / passo)));
    const chave = `${x},${y}`;
    let a = areas.get(chave);
    if (!a) areas.set(chave, a = { x, y, n: 0, roubos: 0, furtos: 0, cidades: new Map() });
    a.n += quantas;
    if (m.tipos[m.tipo[i]] === 'roubo') a.roubos += quantas; else a.furtos += quantas;
    a.cidades.set(m.cidade[i], (a.cidades.get(m.cidade[i]) ?? 0) + quantas);
  }
  const lista = [...areas.values()].map(({ cidades, ...a }) => ({ ...a, cidade: m.cidades[[...cidades].sort((p, q) => q[1] - p[1] || p[0] - q[0])[0][0]] }));
  return { semLocal, areas: lista.sort((a, b) => ordem(b.n) - ordem(a.n) || a.x - b.x || a.y - b.y) };
}

/** [[nome, quantas]] da coluna "cidade" ou "modelo", da maior para a menor. */
export function contar(m, indices, coluna) {
  const nomes = coluna === 'modelo' ? m.modelos.map((p) => p.join(' ')) : m.cidades;
  const c = new Map();
  for (const i of indices) c.set(m[coluna][i], (c.get(m[coluna][i]) ?? 0) + peso(m, i));
  return [...c].map(([k, n]) => [nomes[k], n]).sort((a, b) => ordem(b[1]) - ordem(a[1]) || a[0].localeCompare(b[0], 'pt-BR'));
}

export function somarMeses(mes, n) {
  const t = Number(mes.slice(0, 4)) * 12 + Number(mes.slice(5)) - 1 + n;
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`;
}

/** Se a fonte comecou depois dos 12 meses anteriores, "anterior" e null: comparar com zero seria mentira. */
export function comparar12(m, f, mesFinal, primeiroAno) {
  const [ini, antesIni, antesFim] = [-11, -23, -12].map((n) => somarMeses(mesFinal, n));
  let atual = 0;
  let anterior = 0;
  for (const i of filtrar(m, { ...f, ano: '' })) {
    const mes = m.meses[m.mes[i]];
    if (mes === 'antes') continue;
    if (mes >= ini && mes <= mesFinal) atual += peso(m, i);
    else if (mes >= antesIni && mes <= antesFim) anterior += peso(m, i);
  }
  if (`${primeiroAno}-01` > antesIni) return { inicio: ini, atual, anterior: null, pct: null };
  return { inicio: ini, atual, anterior, pct: percentual(atual, anterior) };
}

/** Os 27 estados na base nacional, da maior para a menor taxa por 10 mil veiculos. */
export function porEstado(brasil) {
  return Object.entries(brasil.ufs).map(([uf, { frota, roubo, furto }]) => {
    const [n, antes] = [0, 1].map((j) => roubo[j] + furto[j]);
    return { uf, roubos: roubo[0], furtos: furto[0], n, antes, frota, taxa: (n * 10000) / frota, pct: percentual(n, antes) };
  }).sort((a, b) => b.taxa - a.taxa);
}

// ---------------------------------------------------------------- endereco da pagina

export function opcoesDe(m) {
  return {
    tipo: m.tipos, faixas: m.faixas.filter((_, k) => m.faixa.includes(k)), periodo: m.periodos, cidade: m.cidades, marca: [...new Set(m.modelos.map((p) => p[0]))],
    ano: [...new Set(m.meses.map((x) => (x === 'antes' ? x : x.slice(0, 4))))], modelos: m.modelos,
  };
}

/** Sigla do estado no endereco, ou vazio para o Brasil. */
export function lerLugar(texto, siglas) {
  const uf = new URLSearchParams(texto).get('uf');
  return siglas.includes(uf) ? uf : '';
}

/** So aceita valor que existe nas opcoes; o resto volta ao padrao. */
export function lerURL(texto, opcoes, padrao = PADRAO) {
  const q = new URLSearchParams(texto);
  const f = { ...padrao };
  for (const campo of SIMPLES) {
    const v = q.get(campo);
    if (campo === 'modelo') {
      if (opcoes.modelos.some(([marca, modelo]) => modelo === v && marca === f.marca)) f.modelo = v;
    } else if (opcoes[campo].includes(v)) f[campo] = v;
  }
  const faixas = (q.get('faixas') ?? '').split(',');
  const validas = opcoes.faixas.filter((v) => faixas.includes(v));
  if (validas.length) f.faixas = validas;
  return f;
}

export function escreverURL(f, padrao = PADRAO, uf = '') {
  const q = new URLSearchParams(uf && { uf });
  for (const campo of SIMPLES) if (f[campo]) q.set(campo, f[campo]);
  if (f.faixas.length && f.faixas.join() !== padrao.faixas.join()) q.set('faixas', f.faixas.join());
  const t = q.toString();
  return t && `?${t}`;
}
