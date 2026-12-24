// A vista por municipio. Todo exemplo e inventado.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { COM_MUNICIPIO, SEM_MUNICIPIO, cor, datasDe, dizer, juntar, porMunicipio, procurar, tetoDe, verPorMunicipio } from '../site/municipios.js';

const pacote = (cidades, unidade = 'motos') => ({ uf: 'SP', unidade, cidades, mes_final: '2026-11' });
const linha = (c, nome, frota, roubo, furto, ra = 0, fa = 0) => [c, nome, frota, roubo, furto, ra, fa];

test('taxa por 10 mil da frota, comparacao e ordem', () => {
  const [a, b, d] = porMunicipio(pacote([linha('1', 'Pequena', 1000, 6, 0, 3, 0), linha('2', 'Grande', 200000, 100, 300, 200, 300), linha('3', 'Zero', 500, 0, 0)]));
  assert.deepEqual([a.nome, a.n, a.taxa, a.antes, a.pct, a.firme], ['Grande', 400, 20, 500, -20, true]);
  assert.deepEqual([b.nome, b.taxa, b.pct, b.firme], ['Pequena', 60, null, false]); // 3 casos antes: porcentagem enganaria
  assert.deepEqual([d.nome, d.n, d.taxa], ['Zero', 0, 0]);
});

test('sem os 12 meses anteriores ou sem frota, nao inventa', () => {
  const [a] = porMunicipio(pacote([linha('1', 'A', 0, 30, 30, null, null)]));
  assert.deepEqual([a.antes, a.pct, a.taxa], [null, null, null]);
  assert.equal(cor(a, 10), cor({ ...a, n: 0 }, 10));
});

test('o teto da cor ignora municipio com poucos casos e o extremo', () => {
  const firmes = Array.from({ length: 20 }, (_, i) => linha(String(i), `F${i}`, 10000, i + 20, 0));
  const lista = porMunicipio(pacote([...firmes, linha('99', 'Minuscula', 100, 6, 0)]));
  assert.equal(tetoDe(lista), 39); // as taxas firmes vao de 20 a 39; a de 600 nao conta
  assert.equal(tetoDe(porMunicipio(pacote([linha('1', 'A', 1000, 6, 0)]))), 60); // sem nenhum firme, vale o maior
  assert.equal(tetoDe(porMunicipio(pacote([linha('1', 'A', 1000, 0, 0)]))), 1);
  const cem = porMunicipio(pacote(Array.from({ length: 100 }, (_, i) => linha(String(i), `F${i}`, 10000, i + 20, 0))));
  assert.equal(tetoDe(cem), 115); // 95 de cada 100
});

test('cor: menos de 5 fica cinza, de 5 a 19 fica apagada, acima do teto nao estoura', () => {
  const m = (n, taxa, firme) => ({ n, taxa, firme });
  assert.equal(cor(m(4, 900, false), 10), cor(m(1, 1, false), 10));
  assert.notEqual(cor(m(0, 0, false), 10), cor(m(1, 1, false), 10));
  assert.equal(cor(m(50, 10, true), 10), '#fff1cf');
  assert.equal(cor(m(50, 999, true), 10), '#fff1cf');
  assert.equal(cor(m(50, 5, true), 10), '#d9a441');
  assert.notEqual(cor(m(10, 5, false), 10), cor(m(50, 5, true), 10));
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(cor(m(10, 10, false), 10).slice(i, i + 2), 16));
  assert.ok(r > g && g > b && r - b > 40, 'apagada, mas ainda dourada: cinza quer dizer sem dado');
});

test('o que aparece ao tocar', () => {
  const de = (...n) => dizer(porMunicipio(pacote([linha('1', 'A', 10000, ...n)]))[0], 'motos');
  assert.deepEqual(de(30, 70, 100, 100), ['100,0 por 10 mil motos', 'Roubos: 30. Furtos: 70.', '100 em 12 meses, até nov/2026, contra 200 nos 12 anteriores (caiu 50%)']);
  assert.deepEqual(de(2, 10, 0, 6), ['12,0 por 10 mil motos', 'Roubos: oculto. Furtos: oculto.', '12 em 12 meses, até nov/2026, contra 6 nos 12 anteriores', 'Poucos casos: a taxa muda muito de um ano para o outro.']);
  assert.deepEqual(de(1, 1, 0, 0), ['Menos de 5 casos em 12 meses, até nov/2026']);
  assert.deepEqual(de(0, 0, 0, 0), ['Nenhum caso em 12 meses, até nov/2026']);
  assert.equal(de(30, 0, 2, 0)[2], '30 em 12 meses, até nov/2026, contra menos de 5 nos 12 anteriores');
  assert.equal(de(30, 0, null, null)[2], '30 em 12 meses, até nov/2026');
});

test('a ordem nao conta quantos sao os "menos de 5"', () => {
  const nomes = (casos) => porMunicipio(pacote(casos.map(([nome, n], i) => linha(String(i), nome, 1000, n, 0)))).map((m) => m.nome);
  assert.deepEqual(nomes([['D', 4], ['B', 1], ['A', 3], ['C', 2], ['Zero', 0], ['E', 5]]), ['E', 'A', 'B', 'C', 'D', 'Zero']);
});

test('ate quando vai cada estado', () => {
  assert.equal(datasDe([['RS', '2025-10'], ['RJ', '2026-11'], ['BA', '2026-11'], ['AC', '2026-11'], ['SP', '2026-10']].map(([uf, mes_final]) => ({ uf, mes_final }))), 'AC, BA e RJ até nov/2026; SP até out/2026; RS até out/2025');
});

test('busca com hifen, apostrofo e a sigla do estado', () => {
  const lista = [["Sant'Ana do Livramento", 'RS'], ['Bom Jesus', 'RS'], ['Bom Jesus', 'BA'], ['Mogi-Guaçu', 'SP']].map(([nome, uf]) => ({ nome, uf }));
  const nomes = (t) => procurar(lista, t).map((m) => `${m.nome}/${m.uf}`);
  assert.deepEqual(nomes('santana do livramento'), ["Sant'Ana do Livramento/RS"]);
  assert.deepEqual(nomes('mogi guacu'), ['Mogi-Guaçu/SP']);
  assert.deepEqual(nomes('Bom Jesus (BA)'), ['Bom Jesus/BA']);
  assert.equal(nomes('bom jesus').length, 2);
  assert.deepEqual(procurar([{ nome: 'Boracéia' }, { nome: 'Nova Borá' }, { nome: 'Borá' }], 'bora').map((m) => m.nome), ['Borá', 'Boracéia', 'Nova Borá']);
});

test('busca sem acento, comeco do nome primeiro', () => {
  const lista = porMunicipio(pacote([linha('1', 'Novo São João', 1, 90, 0), linha('2', 'São João', 1, 1, 0), linha('3', 'Santos', 1, 5, 0)]));
  assert.deepEqual(procurar(lista, ' sao joao ').map((m) => m.nome), ['São João', 'Novo São João']);
  assert.equal(procurar(lista, '').length, 3);
  assert.deepEqual(procurar(lista, 'xyz'), []);
});

test('contorno e numero se juntam pelo codigo', () => {
  const lista = porMunicipio(pacote([linha('350010', 'A', 10000, 30, 0), linha('350020', 'B', 10000, 0, 0)]));
  const geo = { features: ['350020', '350010'].map((c) => ({ type: 'Feature', properties: { c }, geometry: { type: 'MultiPolygon', coordinates: [] } })) };
  const [b, a] = juntar(geo, lista, 30, 'motos', 'SP');
  assert.deepEqual([a.properties.c, a.properties.nome, a.properties.altura, b.properties.altura], ['350010', 'A', 1, 0]);
  assert.match(a.properties.texto, /^30,0 por 10 mil motos\n/);
});

test('quando a pagina abre por municipio', () => {
  assert.equal(verPorMunicipio('', 'RJ'), true); // so tem esse dado
  assert.equal(verPorMunicipio('?uf=SP', 'SP'), false);
  assert.equal(verPorMunicipio('?uf=SP&ver=municipios', 'SP'), true);
  assert.equal(verPorMunicipio('?ver=municipios', ''), true);
  assert.equal(verPorMunicipio('?uf=CE&ver=municipios', 'CE'), false); // nao tem dado
});

test('os 27 estados estao em uma lista ou na outra, e cada arquivo publicado abre', () => {
  const ufs = Object.keys(JSON.parse(readFileSync(new URL('../site/dados/brasil.json', import.meta.url))).ufs);
  assert.deepEqual([...COM_MUNICIPIO, ...Object.keys(SEM_MUNICIPIO)].sort(), ufs.sort());
  for (const uf of COM_MUNICIPIO) {
    const ler = (nome) => JSON.parse(readFileSync(new URL(`../site/${nome}/${uf}.json`.replace('dados/', 'dados/mun-'), import.meta.url)));
    const p = ler('dados');
    const lista = porMunicipio(p);
    const juntos = juntar(ler('contornos'), lista, tetoDe(lista), p.unidade, uf);
    assert.equal(juntos.length, p.cidades.length, uf);
    assert.ok(juntos.every((f) => f.properties.nome && f.geometry.coordinates.length), uf);
    assert.equal(p.unidade, ['RJ', 'RS', 'MS', 'AC'].includes(uf) ? 'veiculos' : 'motos');
    assert.ok(tetoDe(lista) > 0 && Number.isFinite(tetoDe(lista)), `${uf}: ${tetoDe(lista)}`);
    assert.match(p.mes_final, /^20\d\d-\d\d$/);
  }
});
