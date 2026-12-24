// A pagina de verdade num navegador sem janela: falha de rede, busca, voltar. Roda a mao e no publicar.sh, nao no GitHub.
//   node testes/pagina.mjs        (NAVEGADOR=/caminho/do/chrome para escolher outro)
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
const limite = setTimeout(() => { console.error('passou de 60 s'); navegador.kill(); process.exit(1); }, 60000);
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

const casos = {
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
for (const [nome, caso] of Object.entries(casos)) {
  try { await caso(); console.log('ok  ', nome); } catch (erro) { ruins += 1; console.log('RUIM', nome, '\n    ', erro.message.split('\n').slice(0, 14).join('\n     ')); }
}
clearTimeout(limite);
ws.close(); navegador.kill(); servidor.close();
setTimeout(() => { rmSync(perfil, { recursive: true, force: true, maxRetries: 5 }); process.exit(ruins ? 1 : 0); }, 400);
