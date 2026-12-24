import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { PADRAO, comparar12, contar, escreverURL, filtrar, lerLugar, lerURL, opcoesDe, padraoDe, partes, porArea, porEstado, rotulo, somar } from '../site/filtros.js';
import { quadrado } from '../site/mapa.js';

// dado inventado: 8 motos
const M = {
  meses: ['antes', '2024-10', '2025-10', '2025-11', '2026-10'], periodos: ['madrugada', 'manha', 'tarde', 'noite', 'sem'], tipos: ['roubo', 'furto'],
  faixas: ['301a400', 'media', 'alta'], modelos: [['BMW', 'R1250 GS'], ['Honda', 'CB 500X'], ['Yamaha', 'MT03']], cidades: ['Campinas', 'São Paulo'],
  mes: [4, 4, 4, 3, 2, 1, 0, 4], periodo: [3, 3, 1, 4, 3, 3, 3, 0], tipo: [0, 0, 1, 0, 0, 1, 0, 0], faixa: [1, 1, 1, 1, 2, 2, 2, 0],
  modelo: [1, 1, 1, 1, 0, 0, 0, 2], cidade: [1, 1, 1, 1, 0, 0, 0, 1], x: [-4664, -4663, -4664, null, -4707, -4707, null, -4664], y: [-2356, -2356, -2355, null, -2291, -2291, null, -2356],
};
const f = (muda) => ({ ...PADRAO, ...muda });

test('ao abrir entra so acima de 400 cc', () => {
  assert.deepEqual(filtrar(M, PADRAO), [0, 1, 2, 3, 4, 5, 6]);
  assert.deepEqual(filtrar(M, f({ faixas: ['301a400'] })), [7]);
});

test('cada filtro corta o que diz', () => {
  const casos = [[{ tipo: 'furto' }, [2, 5]], [{ cidade: 'Campinas' }, [4, 5, 6]], [{ marca: 'Honda' }, [0, 1, 2, 3]], [{ marca: 'BMW', modelo: 'R1250 GS' }, [4, 5, 6]],
    [{ periodo: 'manha' }, [2]], [{ ano: '2025' }, [3, 4]], [{ ano: 'antes' }, [6]], [{ ano: '2026', tipo: 'roubo', cidade: 'São Paulo' }, [0, 1]], [{ faixas: [] }, []]];
  for (const [muda, esperado] of casos) assert.deepEqual(filtrar(M, f(muda)), esperado, JSON.stringify(muda));
});

test('rotulo esconde contagem pequena', () => {
  assert.deepEqual([1, 4, 5, 1234].map(rotulo), ['menos de 5', 'menos de 5', '5', '1.234']);
});

test('roubos e furtos: a parte pequena nao sai por subtracao', () => {
  const p = (roubos, furtos) => partes({ n: roubos + furtos, roubos, furtos });
  assert.deepEqual(p(42, 2), ['oculto', 'oculto']);
  assert.deepEqual(p(4, 1200), ['oculto', 'oculto']);
  assert.deepEqual(p(3, 0), ['oculto', 'oculto']);
  assert.deepEqual(p(1200, 5), ['1.200', '5']);
  assert.deepEqual(p(44, 0), ['44', '0']);
  assert.deepEqual(p(0, 0), ['0', '0']);
});

test('soma do filtro separa roubo de furto', () => {
  assert.deepEqual(somar(M, filtrar(M, PADRAO)), { n: 7, roubos: 5, furtos: 2 });
  assert.deepEqual(somar(M, []), { n: 0, roubos: 0, furtos: 0 });
});

test('o mapa recebe o mesmo desenho para 1, 2, 3 ou 4 motos', () => {
  const area = (n) => quadrado({ x: 1, y: 1, n, roubos: n, furtos: 0, cidade: 'Campinas' }, 10);
  assert.deepEqual(area(1), area(4));
  assert.notDeepEqual(area(4), area(5));
});

test('area: junta pela escala, e a soma mais os sem local fecha com o total', () => {
  const todas = filtrar(M, PADRAO);
  for (const passo of [1, 2, 10]) {
    const r = porArea(M, todas, passo);
    assert.equal(r.areas.reduce((s, a) => s + a.n, 0) + r.semLocal, todas.length, `passo ${passo}`);
  }
  assert.deepEqual(porArea(M, todas, 10), { semLocal: 2, areas: [
    { x: -471, y: -230, n: 2, roubos: 1, furtos: 1, cidade: 'Campinas' }, { x: -467, y: -236, n: 3, roubos: 2, furtos: 1, cidade: 'São Paulo' }] });
  // -4664 e -4663 caem no mesmo quadrado de 2 km; -2356 e -2355 tambem. Em 1 km sao quatro lugares.
  assert.deepEqual([1, 2, 10].map((p) => porArea(M, todas, p).areas.length), [4, 2, 2]);
});

test('contagem em ordem, com empate pelo nome', () => {
  assert.deepEqual(contar(M, filtrar(M, PADRAO), 'cidade'), [['Campinas', 3], ['São Paulo', 4]]); // de 1 a 4 empatam
  assert.deepEqual(contar({ ...M, n: M.mes.map((_, i) => (M.cidades[M.cidade[i]] === 'São Paulo' ? 9 : 2)) }, filtrar(M, PADRAO), 'cidade'), [['São Paulo', 36], ['Campinas', 6]]);
  assert.deepEqual(contar(M, [0, 4], 'modelo'), [['BMW R1250 GS', 1], ['Honda CB 500X', 1]]);
});

test('12 meses contra os 12 anteriores, sem o filtro de ano', () => {
  assert.deepEqual(comparar12(M, f({ ano: '2024' }), '2026-10', 2024), { inicio: '2025-11', atual: 4, anterior: 1, pct: null });
  const cem = { ...M, mes: Array(130).fill(4).fill(2, 30), periodo: Array(130).fill(3), tipo: Array(130).fill(0), faixa: Array(130).fill(1), modelo: Array(130).fill(1), cidade: Array(130).fill(1), x: Array(130).fill(null), y: Array(130).fill(null) };
  assert.deepEqual(comparar12(cem, PADRAO, '2026-10', 2024), { inicio: '2025-11', atual: 30, anterior: 100, pct: -70 });
  const baseDeDez = { ...cem, mes: Array(130).fill(4).fill(2, 120) };
  assert.deepEqual(comparar12(baseDeDez, PADRAO, '2026-10', 2024), { inicio: '2025-11', atual: 120, anterior: 10, pct: null });
  const tres = { ...cem, mes: Array(130).fill(2).fill(4, 0, 3) };
  assert.equal(comparar12(tres, PADRAO, '2026-10', 2024).pct, null, 'com 1 a 4 casos a porcentagem entregaria a conta');
});

// dado inventado de um estado por municipio: 4 linhas que valem 38 motos
const E = {
  meses: ['2025-10', '2026-10'], periodos: M.periodos, tipos: M.tipos, faixas: ['sem', 'ate300', '301a400', 'media', 'alta'], modelos: [['Honda', 'CB 500F'], ['Honda', 'CG']], cidades: ['Abaíra', 'Salvador'],
  mes: [1, 1, 0, 1], periodo: [3, 3, 1, 4], tipo: [0, 1, 0, 0], faixa: [3, 1, 1, 1], modelo: [0, 1, 1, 1], cidade: [1, 1, 1, 0], x: [-3851, -3851, -3851, -4166], y: [-1287, -1287, -1287, -1325], n: [2, 25, 10, 1],
};

test('linha com peso: toda conta soma motos, nao linhas', () => {
  const todas = filtrar(E, padraoDe(E));
  assert.deepEqual(todas, [0, 1, 2, 3], 'nos estados por municipio a pagina abre com todas as cilindradas');
  assert.deepEqual(somar(E, todas), { n: 38, roubos: 13, furtos: 25 });
  assert.deepEqual(contar(E, todas, 'cidade'), [['Salvador', 37], ['Abaíra', 1]]);
  assert.deepEqual(comparar12(E, padraoDe(E), '2026-10', 2022), { inicio: '2025-11', atual: 28, anterior: 10, pct: null });
  assert.deepEqual(porArea({ ...E, x: [null, ...E.x.slice(1)] }, todas, 10).semLocal, 2);
});

test('por municipio, o desenho fica no centro da cidade em qualquer escala', () => {
  for (const passo of [1, 2, 10]) {
    const [a] = porArea(E, [0, 1, 2, 3], passo).areas;
    assert.deepEqual([(a.x + 0.5) * passo, (a.y + 0.5) * passo].map(Math.round), [-3851, -1287], `passo ${passo}`);
    assert.deepEqual([a.n, a.roubos, a.furtos, a.cidade], [37, 12, 25, 'Salvador']);
  }
});

test('fonte que comecou depois: sem os 12 meses anteriores nao ha comparacao', () => {
  assert.deepEqual(comparar12(E, padraoDe(E), '2026-10', 2025), { inicio: '2025-11', atual: 28, anterior: null, pct: null });
});

test('opcoes so com cilindrada que existe no dado', () => {
  assert.deepEqual(opcoesDe(E).faixas, ['ate300', 'media']);
  assert.deepEqual(padraoDe(M).faixas, ['media', 'alta']);
});

test('estados pela taxa, com a conta de cada um', () => {
  const b = { ufs: { AA: { frota: 100000, roubo: [30, 10], furto: [70, 40] }, BB: { frota: 1000000, roubo: [100, 100], furto: [200, 300] } } };
  assert.deepEqual(porEstado(b), [{ uf: 'AA', roubos: 30, furtos: 70, n: 100, antes: 50, frota: 100000, taxa: 10, pct: 100 }, { uf: 'BB', roubos: 100, furtos: 200, n: 300, antes: 400, frota: 1000000, taxa: 3, pct: -25 }]);
});

test('lugar no endereco: so sigla que existe', () => {
  assert.deepEqual(['', '?uf=BA', '?uf=ba', '?uf=XX', '?uf=constructor', '?tipo=furto'].map((t) => lerLugar(t, ['BA', 'SP'])), ['', 'BA', '', '', '', '']);
  assert.equal(escreverURL({ ...padraoDe(E), tipo: 'furto' }, padraoDe(E), 'BA'), '?uf=BA&tipo=furto');
  assert.deepEqual(lerURL('?uf=BA&faixas=media', opcoesDe(E), padraoDe(E)), { ...padraoDe(E), faixas: ['media'] });
});

test('endereco da pagina: lista fechada', () => {
  const o = opcoesDe(M);
  assert.deepEqual(lerURL('', o), PADRAO);
  assert.deepEqual(lerURL('?cidade=Campinas&tipo=furto&faixas=alta,301a400&ano=2025', o), f({ cidade: 'Campinas', tipo: 'furto', faixas: ['301a400', 'alta'], ano: '2025' }));
  for (const ruim of ['?cidade=<img src=x onerror=alert(1)>', '?tipo=__proto__', '?faixas=tudo', '?ano=1999', '?marca=Honda&modelo=R1250 GS'.replace('Honda', 'Nada'), '?cidade=constructor', '?%E0%A4%A']) {
    assert.deepEqual(lerURL(ruim, o), PADRAO, ruim);
  }
  assert.deepEqual(lerURL('?marca=Honda&modelo=R1250 GS', o), f({ marca: 'Honda' }));
});

test('endereco vai e volta igual', () => {
  const o = opcoesDe(M);
  for (const muda of [{}, { cidade: 'São Paulo', periodo: 'noite' }, { faixas: ['301a400', 'media', 'alta'] }, { marca: 'BMW', modelo: 'R1250 GS', ano: 'antes' }]) {
    assert.deepEqual(lerURL(escreverURL(f(muda)), o), f(muda));
  }
  assert.equal(escreverURL(PADRAO), '');
});

const n = (v) => v.toLocaleString('pt-BR');

test('dado publicado: totais da ultima rodada', () => {
  const real = JSON.parse(readFileSync(new URL('../site/dados/motos.json', import.meta.url)));
  const resumo = JSON.parse(readFileSync(new URL('../site/dados/resumo.json', import.meta.url)));
  const c = comparar12(real, PADRAO, resumo.mes_final, resumo.primeiro_ano);
  assert.ok(resumo.texto[0].includes(`teve ${n(c.atual)} motos`) && resumo.texto[0].includes(`foram ${n(c.anterior)}`), 'a tela e a analise escrita tem de dizer o mesmo numero');
});

for (const uf of ['BA', 'ES', 'MG', 'MT', 'RR']) test(`dado publicado, ${uf}: tela e analise dizem o mesmo`, () => {
  const { motos, resumo } = JSON.parse(readFileSync(new URL(`../site/dados/${uf}.json`, import.meta.url)));
  const c = comparar12(motos, padraoDe(motos), resumo.mes_final, resumo.primeiro_ano);
  assert.ok(resumo.texto[0].includes(`teve ${n(c.atual)} motos`), resumo.texto[0]);
  assert.equal(resumo.texto[0].includes('anteriores'), c.anterior !== null);
  if (c.anterior !== null) assert.ok(resumo.texto[0].includes(`foram ${n(c.anterior)}`), resumo.texto[0]);
});

test('dado publicado, Brasil: 27 estados e o total da analise', () => {
  const estados = porEstado(JSON.parse(readFileSync(new URL('../site/dados/brasil.json', import.meta.url))));
  const { texto } = JSON.parse(readFileSync(new URL('../site/dados/brasil.json', import.meta.url)));
  assert.equal(estados.length, 27);
  assert.ok(texto[0].includes(`teve ${n(estados.reduce((s, e) => s + e.n, 0))} veículos`));
  assert.ok(texto[2].includes(estados[0].taxa.toFixed(1).replace('.', ',')) && texto[2].includes(estados[26].taxa.toFixed(1).replace('.', ',')));
});

test('a ordem das listas nao conta quantos sao os "menos de 5"', () => {
  const casos = [['A', 1, 400], ['B', 4, 300], ['C', 9, 500], ['D', 2, 100], ['F', 3, 200]]; // nome, motos, posicao
  const T = { ...E, cidades: casos.map(([nome]) => nome), mes: casos.map(() => 1), periodo: casos.map(() => 3), tipo: casos.map(() => 0), faixa: casos.map(() => 1), modelo: casos.map(() => 1), cidade: casos.map((_, i) => i), x: casos.map(([, , x]) => x), y: casos.map(() => 0), n: casos.map(([, n]) => n) };
  const todas = [0, 1, 2, 3, 4];
  assert.deepEqual(porArea(T, todas, 1).areas.map((a) => a.cidade), ['C', 'D', 'F', 'B', 'A']); // o de 9 na frente, os outros pela posicao
  assert.deepEqual(contar(T, todas, 'cidade').map(([nome]) => nome), ['C', 'A', 'B', 'D', 'F']); // e aqui pelo nome
});
