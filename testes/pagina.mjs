// A pagina de verdade num navegador sem janela: falha de rede, busca, voltar. Roda a mao e no publicar.sh, nao no GitHub.
//   node testes/pagina.mjs [pedaco do nome do caso]        (NAVEGADOR=/caminho/do/chrome para escolher outro)
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, globSync, mkdtempSync, rmSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { homedir, tmpdir } from 'node:os';
import path from 'node:path';

const SITE = path.join(import.meta.dirname, '../site');
const TIPOS = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.woff2': 'font/woff2' };
let quebrado = null; // pedaco do endereco que responde com erro
const servidor = createServer(async (req, res) => {
  const nome = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/\/$/, '/index.html');
  try {
    if (quebrado && nome.includes(quebrado)) throw new Error('de proposito');
    const corpo = await readFile(path.join(SITE, path.normalize(nome)));
    res.writeHead(200, { 'Content-Type': TIPOS[path.extname(nome)] ?? 'application/octet-stream' }).end(corpo);
  } catch { res.writeHead(500).end(); }
});
await new Promise((r) => servidor.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${servidor.address().port}/`;

const binario = [process.env.NAVEGADOR, ...globSync(path.join(homedir(), 'Library/Caches/ms-playwright/chromium_headless_shell-*/*/*headless-shell')), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome'].find((b) => b && existsSync(b));
const perfil = mkdtempSync(path.join(tmpdir(), 'mapa-'));
const navegador = spawn(binario, ['--headless', '--remote-debugging-port=0', `--user-data-dir=${perfil}`, '--use-angle=swiftshader', '--enable-unsafe-swiftshader', 'about:blank']);
const limite = setTimeout(() => { console.error('passou de 180 s'); navegador.kill(); process.exit(1); }, 180000);
const porta = await new Promise((r) => { navegador.stderr.on('data', (d) => { const m = /ws:\/\/127\.0\.0\.1:(\d+)/.exec(d); if (m) r(m[1]); }); });
const alvo = (await (await fetch(`http://127.0.0.1:${porta}/json`)).json()).find((t) => t.type === 'page');
const ws = new WebSocket(alvo.webSocketDebuggerUrl);
await new Promise((r) => { ws.onopen = r; });
let id = 0;
const espera = new Map();
ws.onmessage = (e) => { const m = JSON.parse(e.data); espera.get(m.id)?.(m.result ?? m.error); };
const cdp = (method, params = {}) => new Promise((r) => { espera.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
const js = async (expression) => (await cdp('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result.value;
async function ate(expressao, oque) {
  for (let i = 0; i < 100; i++) { if (await js(`(() => { try { return Boolean(${expressao}); } catch { return false; } })()`)) return; await new Promise((r) => setTimeout(r, 100)); }
  assert.fail(`${oque}: ${JSON.stringify(await tela())}`);
}
const tela = async () => JSON.parse(await js(`JSON.stringify({ titulo: document.getElementById('titulo').textContent, aviso: document.getElementById('aviso').hidden ? '' : document.getElementById('aviso').textContent, lugar: document.getElementById('lugar').value, endereco: location.search, primeira: document.querySelector('#areas button')?.textContent, linhas: document.querySelectorAll('#areas tr').length, total: document.getElementById('n-total').textContent })`));
const abrir = async (endereco) => { await cdp('Page.navigate', { url: base + endereco }); await ate("document.getElementById('legenda-texto').textContent || document.querySelector('.sem-mapa')", `abrir ${endereco}`); };
const escolher = (uf) => js(`{ const s = document.getElementById('lugar'); s.value = '${uf}'; s.dispatchEvent(new Event('change')); }`);
const buscar = (texto) => js(`{ const b = document.getElementById('busca'); b.value = ${JSON.stringify(texto)}; b.dispatchEvent(new Event('input')); document.getElementById('procura').requestSubmit(); }`);
const tituloE = (t) => ate(`document.getElementById('titulo').textContent.includes(${JSON.stringify(t)})`, `titulo com ${t}`);

/** Tela de celular ou de computador, com a letra que a pessoa escolheu no navegador (1 = normal). O zoom de 200% e a tela pela metade. */
const aparelho = async (largura, altura, letra = 1) => {
  await cdp('Emulation.setDeviceMetricsOverride', { width: largura, height: altura, deviceScaleFactor: 1, mobile: largura < 800 });
  const r = await cdp('Page.setFontSizes', { fontSizes: { standard: Math.round(16 * letra), fixed: Math.round(13 * letra) } }); // so aceita inteiro
  assert.equal(r.message, undefined);
};
/** O que sai da tela, sai do cartao, fica com o texto cortado ou encavalado. */
const partidas = () => js(`(() => {
  const ruins = [], faixa = document.createRange();
  for (const e of document.querySelectorAll('h1, h2, .barras span, td button, td small, #numeros span, #numeros strong, #numeros small, #botoes button, #atalhos button, #legenda, #analise li')) {
    if (!e.getClientRects().length) continue;
    const textos = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let t; (t = textos.nextNode());) for (const p of t.data.matchAll(/[\\p{L}\\d.,]+/gu)) {
      faixa.setStart(t, p.index); faixa.setEnd(t, p.index + p[0].length);
      if (new Set([...faixa.getClientRects()].map((r) => Math.round(r.top))).size > 1) ruins.push('palavra partida: ' + p[0]);
    }
  }
  return [...new Set(ruins)];
})()`);
const sobras = () => js(`(() => {
  const ruins = [], largura = document.documentElement.clientWidth, dentro = (a, b) => a.left >= b.left - 1 && a.right <= b.right + 1;
  const visivel = (e) => e.checkVisibility() && e.getBoundingClientRect().width > 1;
  if (document.documentElement.scrollWidth > largura + 1) ruins.push('a pagina rola de lado: ' + document.documentElement.scrollWidth + ' em ' + largura);
  for (const e of document.querySelectorAll('header *, #nota *, form *, main *, footer *')) {
    if (!visivel(e) || (e.id !== 'mapa' && e.closest('#mapa')) || ['OPTION', 'OPTGROUP'].includes(e.tagName)) continue;
    const onde = e.tagName.toLowerCase() + (e.id && '#' + e.id) + ' "' + e.textContent.trim().slice(0, 25) + '"';
    if (!dentro(e.getBoundingClientRect(), (e.parentElement.closest('#numeros > div, main > section, aside, #nota') ?? document.body).getBoundingClientRect())) ruins.push('sai do cartao: ' + onde);
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth && getComputedStyle(e).display !== 'inline' && getComputedStyle(e).overflowX === 'visible') ruins.push('nao cabe: ' + onde);
    const escrito = e.tagName === 'SELECT' ? e.selectedOptions[0]?.text : e.type === 'search' ? e.placeholder : '';
    if (escrito) {
      const c = getComputedStyle(e), regua = document.createElement('canvas').getContext('2d');
      regua.font = c.font;
      if (regua.measureText(escrito).width > e.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) + 1) ruins.push('texto cortado: ' + escrito);
    }
  }
  const legenda = document.getElementById('legenda').getBoundingClientRect();
  for (const b of document.querySelectorAll('#botoes button')) {
    const r = b.getBoundingClientRect();
    if (visivel(b) && legenda.width && r.bottom > legenda.top && r.top < legenda.bottom && r.right > legenda.left && r.left < legenda.right) ruins.push('legenda em cima do botao ' + b.textContent);
  }
  return [...new Set(ruins)];
})()`);
const VISTAS = ['', '?uf=SP', '?uf=MG', '?uf=RJ', '?uf=PE', '?ver=municipios', '?uf=SP&ver=municipios'];

/** Corre na pagina. Vazio quando o texto do lugar esta inteiro, na letra da pessoa, e o municipio no meio do mapa. */
function ondeEsta(letra) {
  const balao = document.querySelector('.maplibregl-popup'), ficha = document.getElementById('ficha');
  if (!balao) return 'nao apareceu';
  const noMapa = balao.getClientRects().length > 0;
  const texto = noMapa ? balao.querySelector('.maplibregl-popup-content') : ficha;
  if (!texto?.textContent.startsWith('São Bernardo do Campo')) return 'sem o nome do lugar';
  const c = texto.getBoundingClientRect(), m = document.getElementById('mapa').getBoundingClientRect();
  const limite = noMapa ? m : { left: 0, top: 0, right: innerWidth, bottom: innerHeight };
  if (c.left < limite.left - 1 || c.right > limite.right + 1 || c.top < limite.top - 1 || (c.bottom > limite.bottom + 1 && (noMapa || c.height < innerHeight))) return `cortado: ${Math.round(c.top)} a ${Math.round(c.bottom)} em ${Math.round(limite.top)} a ${Math.round(limite.bottom)}`;
  if (!texto.contains(document.elementFromPoint(c.left + 20, c.top + 20))) return 'nome tapado por um botao';
  if (parseFloat(getComputedStyle(texto).fontSize) < 14 * letra - 0.5) return `letra de ${getComputedStyle(texto).fontSize}`;
  const [, x, y] = balao.style.transform.match(/translate\((-?[\d.]+)px, ?(-?[\d.]+)px\)/).map(Number);
  if (Math.abs(x / m.width - 0.5) > 0.05 || Math.abs(y / m.height - 0.5) > 0.25) return `municipio fora do meio do mapa: ${Math.round(x)}, ${Math.round(y)}`;
  return '';
}

const casos = {
  async 'a letra escolhida no navegador vale na pagina'() {
    await aparelho(412, 915, 2);
    await abrir('');
    assert.equal(await js("parseFloat(getComputedStyle(document.getElementById('nota-texto')).fontSize)"), 30);
  },
  async 'letra grande, zoom e tela estreita: nada sai do lugar'() {
    const ruins = [];
    for (const vista of VISTAS) {
      await aparelho(1366, 768);
      await abrir(vista);
      for (const [largura, altura, letra] of [[412, 915, 2], [320, 568, 2], [320, 568, 1.5], [360, 640, 1.3], [440, 863, 1.2], [134, 298, 1], [206, 457, 1], [320, 568, 1], [393, 759, 1], [768, 1024, 2], [1180, 820, 2], [844, 390, 2], [640, 360, 2], [667, 375, 1.5], [568, 320, 1], [160, 284, 1.5], [206, 457, 2], [1366, 768, 2], [1366, 768, 1]]) {
        await aparelho(largura, altura, letra);
        await ate(`matchMedia('(width: ${largura}px)').matches && getComputedStyle(document.body).fontSize === '${Math.round(16 * letra)}px'`, `letra ${letra} em ${largura} px`);
        await new Promise((r) => setTimeout(r, 60));
        const achados = [...await partidas(), ...await sobras()].filter((r) => largura / letra > 170 || !/^texto cortado|^palavra partida: .{13}/.test(r)); // com 250% de zoom ou mais, um campo pode terminar em reticencias e um nome comprido pode virar a linha
        ruins.push(...achados.map((r) => `${largura} px, letra ${letra}, ${vista || 'Brasil'}: ${r}`));
      }
    }
    await aparelho(1366, 768);
    assert.equal(ruins.length, 0, `${ruins.length} defeitos\n${ruins.join('\n')}`);
  },
  async 'municipio tocado na tabela: o que se sabe dele aparece inteiro, com qualquer letra e zoom'() {
    const ruins = [];
    for (const [largura, altura, letra] of [[412, 915, 2], [440, 863, 1.2], [320, 568, 1.5], [206, 457, 1], [206, 457, 2], [160, 284, 1.5], [134, 298, 1], [844, 390, 2], [667, 375, 1.5], [568, 320, 1], [768, 1024, 2], [393, 759, 1], [1366, 768, 2], [1366, 768, 1]]) {
      await aparelho(largura, altura, letra);
      await abrir('?uf=SP&ver=municipios');
      await ate("document.querySelector('#areas button:not(:disabled)')", 'mapa pronto');
      await js("(() => { const b = [...document.querySelectorAll('#areas button')].find((b) => b.textContent === 'São Bernardo do Campo'); b.scrollIntoView({ block: 'center' }); b.click(); })()");
      let falta = 'nao apareceu';
      for (let i = 0; i < 40 && falta; i++) { await new Promise((ok) => setTimeout(ok, 100)); falta = await js(`(${ondeEsta})(${letra})`); if (!falta) { await new Promise((ok) => setTimeout(ok, 500)); falta = await js(`(${ondeEsta})(${letra})`); } } // duas vezes: a tela pode estar so de passagem
      if (falta) ruins.push(`${largura} x ${altura}, letra ${letra}: ${falta}`);
    }
    await aparelho(1366, 768);
    assert.deepEqual(ruins, []);
  },
  async 'endereco direto que nao carrega: mostra o Brasil e diz o que faltou'() {
    quebrado = 'mun-RS.json';
    await abrir('?uf=RS');
    const t = await tela();
    assert.match(t.aviso, /^Não consegui carregar Rio Grande do Sul/);
    assert.deepEqual([t.titulo, t.lugar, t.endereco], ['Roubo e furto de veículos: Brasil', '', '']);
    assert.match(t.total, /^\d/);
  },
  async 'troca que nao carrega: fica onde estava, e tentar de novo funciona'() {
    quebrado = null;
    await abrir('?uf=RJ');
    const antes = await tela();
    quebrado = 'mun-RS.json';
    await escolher('RS');
    await ate("!document.getElementById('aviso').hidden", 'aviso da troca');
    const t = await tela();
    assert.deepEqual([t.titulo, t.lugar, t.endereco, t.total], [antes.titulo, 'RJ', '?uf=RJ', antes.total]);
    quebrado = null;
    await escolher('RS');
    await tituloE('Rio Grande do Sul');
    assert.equal((await tela()).aviso, '');
  },
  async 'voltar do navegador que nao carrega nao perde o endereco'() {
    await abrir('?uf=RS');
    await escolher('RJ');
    await tituloE('Rio de Janeiro');
    quebrado = 'mun-RS.json';
    await js('history.back()');
    await ate("!document.getElementById('aviso').hidden", 'aviso ao voltar');
    assert.deepEqual([(await tela()).lugar, (await tela()).endereco], ['RJ', '?uf=RJ']);
    quebrado = null;
    await js('history.back()');
    await tituloE('Rio Grande do Sul');
  },
  async 'busca vazia nao leva a lugar nenhum'() {
    await abrir('?uf=RJ');
    await buscar('');
    assert.equal(await js("Boolean(document.querySelector('.maplibregl-popup'))"), false);
    await buscar('niteroi');
    assert.deepEqual([(await tela()).primeira, (await tela()).linhas], ['Niterói', 1]);
  },
  async 'nome que se repete em dois estados'() {
    await abrir('?ver=municipios');
    await buscar('Bom Jesus (RS)');
    assert.equal((await tela()).primeira, 'Bom Jesus (RS)');
    assert.equal(await js("[...document.querySelectorAll('#areas button')].every((b) => b.textContent.endsWith('(RS)'))"), true);
  },
  async 'voltar ao Brasil volta para a vista de onde a pessoa saiu'() {
    await abrir('?ver=municipios');
    await escolher('RJ');
    await tituloE('Rio de Janeiro');
    await js("document.getElementById('voltar').click()");
    await tituloE('por município: Brasil');
    assert.equal((await tela()).endereco, '?ver=municipios');
  },
  async 'a vista nacional diz ate quando vai cada estado'() {
    await abrir('?ver=municipios');
    assert.match(await js("document.getElementById('nota-texto').textContent"), /RS até out\/2025/);
    assert.match(await js("document.querySelector('#areas small').textContent"), /^até [a-z]{3}\/20\d\d: /);
  },
};

let ruins = 0;
const so = process.argv[2] ?? ''; // so os casos com este pedaco no nome
for (const [nome, caso] of Object.entries(casos).filter(([n]) => n.includes(so))) {
  try { await caso(); console.log('ok  ', nome); } catch (erro) { ruins += 1; console.log('RUIM', nome, '\n    ', erro.message.split('\n').slice(0, 40).join('\n     ')); }
}
clearTimeout(limite);
ws.close(); navegador.kill(); servidor.close();
setTimeout(() => { rmSync(perfil, { recursive: true, force: true, maxRetries: 5 }); process.exit(ruins ? 1 : 0); }, 400);
