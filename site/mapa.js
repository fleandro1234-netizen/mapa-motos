// O mapa: no Brasil, estados pintados pela taxa; dentro do estado, calor em 2D e colunas em 3D; ou os municipios pintados pela taxa. Recebe tudo ja somado; nao decide numero nenhum.
import { numero, partes, rotulo, taxa } from './filtros.js';
import { RAMPA } from './municipios.js';

const FUNDO = 'https://tiles.openfreemap.org/styles/dark';
const MOLDURA = { top: 60, bottom: 24, left: 16, right: 16 }; // em cima ficam os botoes
const BRASIL = [[-74, -33.8], [-31, 5.3]]; // sem as ilhas do alto mar, com folga para as siglas do litoral
// estado pequeno: a sigla vai para o mar, ao lado da costa; Goias desce para nao bater no Distrito Federal
const SIGLA_NO_MAR = { RN: [-34.8, -5.5], PB: [-34.4, -7.05], PE: [-34.4, -8.6], AL: [-35.2, -10.1], SE: [-36.5, -11.5], ES: [-39.3, -20.2], RJ: [-40.8, -23.2], SC: [-48.1, -27.7] };
const SIGLA_GO = [-50.6, -17.4];
const TROCA = 10; // ate este zoom, colunas de 10 km; dele em diante, de 2 km
// o cinza do mapa do app do BOX (lib/mapa-estilo.ts), posto por cima do fundo escuro do OpenFreeMap
const CINZA = {
  background: '#161616', water: '#070707', waterway: '#070707', landuse_residential: '#1a1a1a', landcover_wood: '#1b1b1b', landuse_park: '#1b1b1b',
  highway_minor: '#303030', highway_major_casing: '#3a3a3a', highway_major_inner: '#3a3a3a', highway_major_subtle: '#3a3a3a',
  highway_motorway_casing: '#4a4a4a', highway_motorway_inner: '#5a5a5a', highway_motorway_subtle: '#5a5a5a', boundary_state: '#4a4a4a',
  place_other: '#9a9a9a', place_suburb: '#9a9a9a', place_village: '#9a9a9a', place_town: '#b8b8b8', place_city: '#d8d8d8', place_city_large: '#f0f0f0', place_state: '#8a8a8a',
};
const ALTURA_BR = 9e5; // metros da coluna mais alta do Brasil no zoom 2; cai pela metade a cada nivel
const PROPRIEDADE = { background: 'background-color', fill: 'fill-color', line: 'line-color', symbol: 'text-color' };
const PORTUGUES = {
  'NavigationControl.ZoomIn': 'Aproximar', 'NavigationControl.ZoomOut': 'Afastar', 'NavigationControl.ResetBearing': 'Voltar para o norte',
  'AttributionControl.ToggleAttribution': 'Créditos do mapa', 'Popup.Close': 'Fechar', 'Map.Title': 'Mapa',
  'CooperativeGesturesHandler.WindowsHelpText': 'Use Ctrl e a roda do mouse para aproximar', 'CooperativeGesturesHandler.MacHelpText': 'Use ⌘ e a roda do mouse para aproximar',
  'CooperativeGesturesHandler.MobileHelpText': 'Use dois dedos para mover o mapa',
};

const CALOR = { intensidade: ['interpolate', ['linear'], ['zoom'], 5, 0.35, 7, 0.6, 9, 1.2, 13, 2.5], raio: ['interpolate', ['exponential', 2], ['zoom'], 5, 9, 8, 18, 10, 34, 13, 190] };

const colecao = (features) => ({ type: 'FeatureCollection', features });
const poligono = (coordinates, properties = {}) => ({ type: 'Feature', properties, geometry: { type: 'Polygon', coordinates } });
const ponto = (coordinates, properties = {}) => ({ type: 'Feature', properties, geometry: { type: 'Point', coordinates } });

/** Quadrado da area, com uma folga de 8% de cada lado para as colunas nao se colarem. De 1 a 4 motos, o desenho e o mesmo: a conta certa nem chega ao mapa. */
export function quadrado(a, passo, meia = 0.42) {
  const [o, l, s, n] = [a.x + 0.5 - meia, a.x + 0.5 + meia, a.y + 0.5 - meia, a.y + 0.5 + meia].map((v) => (v * passo) / 100);
  return poligono([[[o, s], [l, s], [l, n], [o, n], [o, s]]], { n: Math.max(a.n, 4), crimes: a.n < 5 ? '' : 'Roubos: ' + partes(a).join('. Furtos: ') + '.', cidade: a.cidade });
}

async function fundo() {
  try {
    const r = await fetch(FUNDO, { signal: AbortSignal.timeout(8000) });
    if (r.ok) return await r.json();
  } catch (erro) {
    console.warn('Mapa de fundo fora do ar, seguindo só com o contorno do estado.', erro);
  }
  return { version: 8, sources: {}, layers: [{ id: 'fundo', type: 'background', paint: { 'background-color': '#161616' } }] };
}

function semMapa(lugar, botao3d) {
  const p = document.createElement('p');
  p.className = 'sem-mapa';
  p.textContent = 'Este aparelho não conseguiu abrir o mapa. Os números, as listas e a tabela desta página valem do mesmo jeito.';
  lugar.replaceChildren(p);
  botao3d.hidden = true;
  document.getElementById('legenda').hidden = true;
}

/** [[oeste, sul], [leste, norte]] do maior pedaco do estado: ilha no alto mar nao afasta o mapa. */
export function limites(geometria) {
  const caixas = geometria.coordinates.map(([anel]) => {
    const [xs, ys] = [0, 1].map((k) => anel.map((p) => p[k]));
    return [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
  });
  const area = ([[o, s], [l, n]]) => (l - o) * (n - s);
  return caixas.reduce((maior, c) => (area(c) > area(maior) ? c : maior));
}

export async function criarMapa({ lugar, botao3d, legenda, estados, aoMudarEscala, aoEscolherEstado }) {
  let gl, m;
  try {
    const [biblioteca, style] = await Promise.all([import('./mapa/maplibre-gl.mjs'), fundo()]);
    gl = biblioteca;
    m = new gl.Map({
      container: lugar, style, bounds: BRASIL, fitBoundsOptions: { padding: MOLDURA }, maxBounds: [[-100, -48], [-10, 22]], minZoom: 2, renderWorldCopies: false, maxZoom: 13, maxPitch: 60,
      attributionControl: { compact: true }, cooperativeGestures: matchMedia('(pointer: coarse)').matches, locale: PORTUGUES,
    });
    // sem limite de tempo: aba de fundo nao pinta nada, e o mapa so comeca quando a pessoa olha. Sem placa grafica, o new Map ja falha acima.
    await new Promise((pronto) => m.once('style.load', pronto));
  } catch (erro) {
    console.error(erro);
    m?.remove();
    semMapa(lugar, botao3d);
    return null;
  }

  // creditos recolhidos no (i): abertos, ficam por baixo da legenda no celular. A biblioteca os abre quando o fundo chega. O rodape tambem os traz.
  m.once('idle', () => {
    const creditos = lugar.querySelector('.maplibregl-ctrl-attrib');
    creditos?.classList.remove('maplibregl-compact-show');
    creditos?.removeAttribute('open');
  });
  const camadas = m.getStyle().layers;
  for (const { id, type, layout } of camadas) {
    if (CINZA[id]) m.setPaintProperty(id, PROPRIEDADE[type], CINZA[id]);
    if (!id.startsWith('place_')) continue;
    m.setLayoutProperty(id, 'text-field', ['coalesce', ['get', 'name:pt'], ['get', 'name']]);
    if (layout?.['icon-image']) m.setLayoutProperty(id, 'icon-image', ''); // o fundo escuro pede uma bolinha que nao publica
  }
  const temLetras = Boolean(m.getStyle().glyphs);
  const primeiroNome = camadas[camadas.findLastIndex((c) => c.type !== 'symbol') + 1]?.id; // acima das estradas e abaixo dos nomes de cidade
  const cidades = camadas.filter((c) => c.id.startsWith('place_')).map((c) => c.id);
  const vazio = { type: 'geojson', data: colecao([]) };
  m.addControl(new gl.NavigationControl({ visualizePitch: true }), 'top-right');
  m.addSource('fora', vazio);
  m.addSource('estados', { ...vazio, promoteId: 'uf' });
  m.addSource('calor', vazio);
  m.addSource('municipios', { ...vazio, promoteId: 'c' });
  m.addSource('dez', { ...vazio, generateId: true });
  m.addSource('dois', { ...vazio, generateId: true });

  m.addLayer({ id: 'fora', type: 'fill', source: 'fora', paint: { 'fill-color': '#050505', 'fill-opacity': 0.6 } }, primeiroNome);
  m.addLayer({ id: 'divisa', type: 'line', source: 'fora', paint: { 'line-color': '#8a8a8a', 'line-width': 1.2 } }, primeiroNome);
  m.addLayer({
    id: 'calor', type: 'heatmap', source: 'calor',
    paint: {
      'heatmap-weight': ['interpolate', ['linear'], ['get', 'n'], 0, 0, 25, 1],
      'heatmap-intensity': CALOR.intensidade,
      'heatmap-radius': CALOR.raio,
      'heatmap-opacity': 0.85,
      'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(110,81,29,0)', 0.015, RAMPA[0], 0.08, RAMPA[1], 0.25, RAMPA[2], 0.6, RAMPA[3], 1, RAMPA[4]],
    },
  }, primeiroNome);

  for (const [fonte, zoom] of [['dez', { maxzoom: TROCA }], ['dois', { minzoom: TROCA }]]) {
    const destaque = ['boolean', ['feature-state', 'alvo'], false];
    m.addLayer({ id: `toque-${fonte}`, type: 'fill', source: fonte, ...zoom, paint: { 'fill-color': RAMPA[4], 'fill-opacity': ['case', destaque, 0.18, 0] } }, primeiroNome);
    m.addLayer({ id: `coluna-${fonte}`, type: 'fill-extrusion', source: fonte, ...zoom, layout: { visibility: 'none' }, paint: { 'fill-extrusion-opacity': 0.92 } }, primeiroNome);
  }
  const corDoEstado = ['interpolate', ['linear'], ['/', ['get', 'taxa'], ['get', 'maior']], ...RAMPA.flatMap((c, i) => [i / 4, c])];
  const noAlvo = (sim, nao) => ['case', ['boolean', ['feature-state', 'alvo'], false], sim, nao];
  m.addLayer({ id: 'estado', type: 'fill', source: 'estados', paint: { 'fill-color': corDoEstado, 'fill-opacity': noAlvo(1, 0.88) } }, primeiroNome);
  m.addLayer({ id: 'estado-linha', type: 'line', source: 'estados', paint: { 'line-color': '#050505', 'line-width': 1.4 } }, primeiroNome);
  m.addLayer({ id: 'estado-escolhido', type: 'line', source: 'estados', filter: ['==', ['get', 'uf'], ''], paint: { 'line-color': '#ffffff', 'line-width': 3 } }, primeiroNome);
  m.addLayer({ id: 'estado-coluna', type: 'fill-extrusion', source: 'estados', layout: { visibility: 'none' }, paint: { 'fill-extrusion-color': noAlvo('#ffffff', corDoEstado), 'fill-extrusion-opacity': 0.95,
    'fill-extrusion-height': ['interpolate', ['exponential', 0.5], ['zoom'], 2, ['*', ['/', ['get', 'taxa'], ['get', 'maior']], ALTURA_BR], 8, ['*', ['/', ['get', 'taxa'], ['get', 'maior']], ALTURA_BR / 64]] } }, primeiroNome);
  const COR = ['to-color', ['get', 'cor']];
  m.addLayer({ id: 'sem-mun', type: 'fill', source: 'estados', filter: ['has', 'motivo'], paint: { 'fill-color': '#4b4b4b', 'fill-opacity': noAlvo(0.9, 0.55) } }, primeiroNome);
  m.addLayer({ id: 'mun', type: 'fill', source: 'municipios', paint: { 'fill-color': noAlvo('#ffffff', COR), 'fill-opacity': 0.88 } }, primeiroNome);
  m.addLayer({ id: 'mun-linha', type: 'line', source: 'municipios', paint: { 'line-color': '#050505', 'line-width': ['interpolate', ['linear'], ['zoom'], 3, 0.1, 6, 0.6, 9, 1.4] } }, primeiroNome);
  m.addLayer({ id: 'mun-uf', type: 'line', source: 'estados', paint: { 'line-color': '#9a9a9a', 'line-width': 0.8 } }, primeiroNome);
  m.addLayer({ id: 'mun-escolhido', type: 'line', source: 'municipios', filter: ['==', ['get', 'c'], ''], paint: { 'line-color': '#ffffff', 'line-width': 3 } }, primeiroNome);
  m.addLayer({ id: 'mun-coluna', type: 'fill-extrusion', source: 'municipios', layout: { visibility: 'none' }, paint: { 'fill-extrusion-color': noAlvo('#ffffff', COR), 'fill-extrusion-opacity': 0.95,
    'fill-extrusion-height': ['interpolate', ['exponential', 0.5], ['zoom'], 2, ['*', ['get', 'altura'], ALTURA_BR], 10, ['*', ['get', 'altura'], ALTURA_BR / 256]] } }, primeiroNome);
  if (temLetras) {
    m.addSource('siglas', vazio);
    m.addLayer({ id: 'estado-nome', type: 'symbol', source: 'siglas', layout: { 'text-field': ['get', 't'], 'text-font': ['Noto Sans Bold'], 'text-size': ['interpolate', ['linear'], ['zoom'], 2.5, 9, 4, 13, 6, 17], 'text-line-height': 1.1, 'text-anchor': ['get', 'lado'], 'text-padding': 0, 'symbol-sort-key': ['-', 0, ['get', 'taxa']] },
      paint: { 'text-color': '#ffffff', 'text-halo-color': '#050505', 'text-halo-width': 1.6 } });
  }

  let em3d = false;
  let noBrasil = true; // a camera reta e os limites do pais
  let municipal = null; // { uf, teto, unidade } quando os municipios estao pintados
  let moldura = BRASIL;
  const camera = () => (em3d ? { pitch: 52, bearing: noBrasil ? 0 : -14 } : { pitch: 0, bearing: 0 });
  const enquadrar = (limite) => { moldura = limite; m.fitBounds(limite, { ...camera(), padding: MOLDURA, duration: 900 }); };
  let maiores = { dez: 0, dois: 0 };
  let escala = null;
  let maiorTaxa = '';
  let porMunicipio = false;
  const fonteAtual = () => (m.getZoom() < TROCA ? 'dez' : 'dois');

  function escreverLegenda() {
    if (municipal) {
      const { uf, teto, unidade } = municipal;
      const oque = em3d ? 'Altura e cor' : 'Cor';
      legenda.textContent = uf ? `${oque}: ${unidade === 'motos' ? 'motos' : 'veículos'} levados em 12 meses, por 10 mil da frota. De 0 a ${taxa(teto)} ou mais. Apagado: 5 a 19 casos. Escuro: menos de 5, ou nenhum.`.replace('motos levados', 'motos levadas')
        : `${oque}: taxa pela frota, cada estado na própria escala. Cinza claro: estado sem dado por município.`;
      return;
    }
    if (noBrasil) {
      legenda.textContent = `${em3d ? 'Altura e cor' : 'Cor'}: veículos roubados ou furtados em 12 meses, por 10 mil da frota. De 0 a ${maiorTaxa}.`;
      return;
    }
    const km = fonteAtual() === 'dez' ? 10 : 2;
    const semCor = `Sem cor: nenhum caso${porMunicipio ? '' : ' com local'}.`;
    legenda.textContent = em3d
      ? `Altura e cor: motos por ${porMunicipio ? 'município' : `quadrado de ${km} km`}. A mais alta tem ${rotulo(maiores[fonteAtual()])}. ${semCor}`
      : `Calor relativo ao filtro escolhido. ${semCor}`;
  }
  function conferirEscala() {
    if (noBrasil || municipal) { escreverLegenda(); return; }
    const nova = fonteAtual();
    if (nova !== escala) { escala = nova; aoMudarEscala(nova === 'dez' ? 10 : 2); }
    escreverLegenda();
  }

  const popup = new gl.Popup({ closeButton: false, closeOnClick: false, maxWidth: 'min(15rem, 80vw)' });
  // Com letra grande ou zoom o balao nao cabe no mapa: o estilo o esconde e mostra o mesmo texto neste bloco, logo abaixo.
  const ficha = document.createElement('div');
  ficha.id = 'ficha';
  ficha.setAttribute('role', 'status');
  lugar.after(ficha);
  popup.on('close', () => ficha.replaceChildren());
  /** Rola a pagina ate o texto caber na tela, com o tanto de mapa que der. Texto maior que a tela comeca pelo nome. */
  function mostrarFicha(topo) {
    const f = ficha.getBoundingClientRect();
    if (!f.height) return; // o balao coube no mapa
    scrollTo({ top: scrollY + Math.min(f.top, Math.max(topo, f.bottom - innerHeight)), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }
  let alvo = null;
  function soltar() {
    if (alvo) m.setFeatureState(alvo, { alvo: false });
    alvo = null;
    popup.remove();
    m.getCanvas().style.cursor = '';
  }
  function dizer(forte, ...linhas) {
    const caixa = document.createElement('div');
    const titulo = document.createElement('strong');
    titulo.textContent = forte;
    caixa.append(titulo, linhas[0], ...linhas.slice(1).flatMap((t) => [document.createElement('br'), t]));
    popup.setDOMContent(caixa).addTo(m);
    ficha.replaceChildren(...caixa.cloneNode(true).childNodes);
  }
  /** Desce o mapa o tanto que falta para nenhum botao ficar por cima do nome do lugar. */
  function descobrir() {
    const b = popup.getElement().getBoundingClientRect();
    if (!b.height) return; // escondido: o texto esta na ficha
    const tapa = [...botao3d.parentElement.children].map((x) => x.getBoundingClientRect()).filter((x) => x.height && x.left < b.right && x.right > b.left && x.bottom > b.top);
    if (tapa.length) m.panBy([0, b.top - 8 - Math.max(...tapa.map((x) => x.bottom))], { duration: 300 });
  }
  function apontar(e) {
    const camadas = municipal ? [em3d ? 'mun-coluna' : 'mun', 'sem-mun'] : [noBrasil ? (em3d ? 'estado-coluna' : 'estado') : `${em3d ? 'coluna' : 'toque'}-${fonteAtual()}`];
    const f = m.queryRenderedFeatures(e.point, { layers: camadas })[0];
    if (f && noBrasil && !municipal && e.type === 'click') { soltar(); aoEscolherEstado(f.properties.uf); return; }
    if (!f) { soltar(); return; }
    if (alvo?.id !== f.id || alvo?.source !== f.source) {
      soltar();
      alvo = { source: f.source, id: f.id };
      m.setFeatureState(alvo, { alvo: true });
      m.getCanvas().style.cursor = 'pointer';
      const p = f.properties;
      if (p.motivo) dizer(p.nome, `Sem dado por município: ${p.motivo}.`);
      else if (municipal) dizer(municipal.uf ? p.nome : `${p.nome} (${p.uf})`, ...p.texto.split('\n'));
      else if (noBrasil) dizer(p.nome, `${taxa(p.taxa)} por 10 mil veículos`, `Roubos: ${numero(p.roubos)}. Furtos: ${numero(p.furtos)}.`, 'Toque para abrir');
      else dizer(`${rotulo(p.n)} motos`, p.cidade, ...(p.crimes ? [p.crimes] : []));
    }
    popup.setLngLat(e.lngLat);
    if (e.type === 'click') mostrarFicha(0);
  }
  m.on('mousemove', apontar);
  m.on('click', apontar);
  m.on('mouseout', soltar);
  m.on('zoomend', () => { soltar(); conferirEscala(); });

  function virar(ligar) {
    em3d = ligar;
    soltar();
    botao3d.setAttribute('aria-pressed', String(ligar));
    botao3d.textContent = ligar ? 'Voltar ao 2D' : 'Ver em 3D';
    vestir();
    if (noBrasil) enquadrar(moldura); else m.easeTo({ ...camera(), duration: 900 });
    escreverLegenda();
  }
  /** Liga so as camadas do modo atual: Brasil ou estado, 2D ou 3D. */
  function vestir() {
    const paises = noBrasil && !municipal;
    const quadros = !noBrasil && !municipal;
    const todos = noBrasil && Boolean(municipal);
    const visivel = { estado: paises && !em3d, 'estado-linha': paises && !em3d, 'estado-escolhido': paises && !em3d, 'estado-coluna': paises && em3d, 'estado-nome': paises,
      fora: !noBrasil, divisa: quadros, calor: quadros && !em3d, 'toque-dez': quadros, 'toque-dois': quadros, 'coluna-dez': quadros && em3d, 'coluna-dois': quadros && em3d,
      mun: municipal && !em3d, 'mun-linha': municipal && !em3d, 'mun-escolhido': municipal && !em3d, 'mun-coluna': municipal && em3d, 'sem-mun': todos, 'mun-uf': todos };
    for (const id of cidades) visivel[id] = !noBrasil;
    for (const [id, sim] of Object.entries(visivel)) if (m.getLayer(id)) m.setLayoutProperty(id, 'visibility', sim ? 'visible' : 'none');
  }
  /** Escurece o que esta fora da divisa. */
  function cercar(uf) {
    const { geometry } = estados.features.find((f) => f.properties.uf === uf);
    m.getSource('fora').setData(poligono([[[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]], ...geometry.coordinates.map(([anel]) => anel)]));
    return geometry;
  }
  botao3d.addEventListener('click', () => virar(!em3d));
  botao3d.disabled = false;

  return {
    /** Os 27 estados pela taxa; com "uf", o mapa chega perto dele. */
    mostrarBrasil(lista, uf) {
      soltar();
      noBrasil = true;
      municipal = null;
      const maior = lista[0].taxa;
      maiorTaxa = taxa(maior);
      const dados = new Map(lista.map((e) => [e.uf, e]));
      m.getSource('estados').setData(colecao(estados.features.map((f) => ({ ...f, properties: { ...dados.get(f.properties.uf), uf: f.properties.uf, nome: f.properties.nome, maior } }))));
      m.getSource('siglas')?.setData(colecao(estados.features.map(({ properties: p }) => {
        const mar = SIGLA_NO_MAR[p.uf];
        const e = dados.get(p.uf);
        return ponto(mar ?? (p.uf === 'GO' ? SIGLA_GO : p.centro), { t: `${p.uf}${mar ? ' ' : '\n'}${taxa(e.taxa)}`, lado: mar ? 'left' : 'center', taxa: e.taxa });
      })));
      m.setFilter('estado-escolhido', ['==', ['get', 'uf'], uf]);
      m.setPaintProperty('estado', 'fill-opacity', noAlvo(1, uf ? ['case', ['==', ['get', 'uf'], uf], 0.95, 0.35] : 0.88));
      vestir();
      enquadrar(uf ? limites(estados.features.find((f) => f.properties.uf === uf).geometry) : BRASIL);
      escreverLegenda();
    },
    /** Entra no estado: escurece o que esta fora da divisa. As motos vem depois, por "mostrar". */
    entrar(uf, municipios) {
      soltar();
      noBrasil = false;
      municipal = null;
      porMunicipio = municipios;
      escala = null;
      const geometry = cercar(uf);
      // por municipio sao poucos pontos e afastados: calor mais largo e mais forte
      m.setPaintProperty('calor', 'heatmap-intensity', municipios ? 1.6 : CALOR.intensidade);
      m.setPaintProperty('calor', 'heatmap-radius', municipios ? ['interpolate', ['exponential', 2], ['zoom'], 5, 20, 8, 44, 13, 190] : CALOR.raio);
      vestir();
      enquadrar(limites(geometry));
    },
    /** Os municipios ja com cor, altura e texto; sem "uf", os dez estados de uma vez e o motivo de cada um dos outros. */
    mostrarMunicipios(uf, features, { teto, unidade, motivos }) {
      soltar();
      noBrasil = !uf;
      municipal = { uf, teto, unidade };
      m.getSource('municipios').setData(colecao(features));
      m.setFilter('mun-escolhido', ['==', ['get', 'c'], '']);
      if (!uf) m.getSource('estados').setData(colecao(estados.features.map((f) => ({ ...f, properties: { uf: f.properties.uf, nome: f.properties.nome, ...(motivos[f.properties.uf] && { motivo: motivos[f.properties.uf] }) } }))));
      vestir();
      enquadrar(uf ? limites(cercar(uf)) : BRASIL);
      escreverLegenda();
    },
    /** Chega perto de um municipio e abre o que se sabe dele. */
    irAoMunicipio({ geometry, properties: p }) {
      soltar();
      m.setFilter('mun-escolhido', ['==', ['get', 'c'], p.c]);
      const [[o, s], [l, n]] = limites(geometry);
      const { clientWidth, clientHeight } = m.getContainer();
      const padding = Math.min(110, clientWidth * 0.35, clientHeight * 0.35); // com zoom na pagina o mapa fica estreito, e folga maior que ele nao enquadra nada
      m.fitBounds([[o, s], [l, n]], { ...camera(), padding, maxZoom: 10, duration: 900 });
      m.once('moveend', () => { dizer(municipal?.uf ? p.nome : `${p.nome} (${p.uf})`, ...p.texto.split('\n')); popup.setLngLat([(o + l) / 2, (s + n) / 2]); descobrir(); mostrarFicha(lugar.getBoundingClientRect().top); });
    },
    mostrar({ calor, dez, dois }) {
      soltar();
      m.getSource('calor').setData(colecao(calor.map((a) => ponto([(a.x + 0.5) / 100, (a.y + 0.5) / 100], { n: a.n }))));
      for (const [fonte, areas, passo] of [['dez', dez, 10], ['dois', dois, 2]]) {
        const maior = maiores[fonte] = areas[0]?.n ?? 0;
        const teto = Math.max(maior, 6);
        m.getSource(fonte).setData(colecao(areas.map((a) => quadrado(a, passo, porMunicipio ? 0.8 : undefined))));
        const valor = ['get', 'n'];
        // a altura cai pela metade a cada nivel de zoom: a coluna mais alta ocupa sempre o mesmo tanto de tela
        const altura = (km) => ['*', ['/', valor, teto], km * 1000];
        m.setPaintProperty(`coluna-${fonte}`, 'fill-extrusion-height', ['interpolate', ['exponential', 0.5], ['zoom'], 4, altura(640), 13, altura(1.25)]);
        m.setPaintProperty(`coluna-${fonte}`, 'fill-extrusion-color', ['case', ['boolean', ['feature-state', 'alvo'], false], '#ffffff',
          ['interpolate', ['linear'], ['sqrt', ['/', valor, teto]], ...RAMPA.flatMap((c, i) => [i / 4, c])]]);
      }
      // por municipio, a capital tem dezenas de vezes mais que o resto: a raiz deixa as cidades menores aparecerem
      const fatia = ['/', ['get', 'n'], calor.reduce((maior, a) => Math.max(maior, a.n), 2)];
      const peso = porMunicipio ? ['sqrt', fatia] : fatia;
      m.setPaintProperty('calor', 'heatmap-weight', ['min', 1, peso]);
      conferirEscala();
    },
    irPara(lon, lat, passo) {
      m.easeTo({ ...camera(), center: [lon, lat], zoom: passo === 10 ? 9 : 12, duration: 900 });
    },
    verTudo() { enquadrar(moldura); },
  };
}
