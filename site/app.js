import { PADRAO, comparar12, contar, escreverURL, filtrar, lerLugar, lerURL, mesCurto, numero, opcoesDe, padraoDe, partes, porArea, porEstado, poucos, rotulo, somar, somarMeses, taxa } from './filtros.js';
import { criarMapa } from './mapa.js';
import { COM_MUNICIPIO, SEM_MUNICIPIO, SO_VEICULOS, datasDe, juntar, maisCasos, porMunicipio, procurar, tetoDe, verPorMunicipio } from './municipios.js';

const $ = (id) => document.getElementById(id);
const form = $('filtros');
const NOMES = {
  tipo: { roubo: 'Roubo', furto: 'Furto' },
  periodo: { madrugada: 'Madrugada', manha: 'Manhã', tarde: 'Tarde', noite: 'Noite', sem: 'Sem horário' },
};
const TODOS = { ano: 'Todos', tipo: 'Roubo e furto', cidade: 'Todas', marca: 'Todas', modelo: 'Todos', periodo: 'Todos' };
const LINHAS = 8;
const COM_MOTOS = ['SP', 'BA', 'ES', 'MG', 'MT', 'RR']; // os estados que publicam as motos separadas
const A_MAO = ['MT']; // o site do estado nao responde ao robo

let brasil, porTaxa, nomes, conferido; // valem para a pagina toda
let lugar = ''; // sigla do estado, ou vazio para o Brasil
let motos, resumo, opcoes, mapa; // "motos" e "resumo" sao do estado aberto; nulos no Brasil e nos estados sem motos separadas
let municipios = null; // na vista por municipio: { pacotes, lista, features, por, teto }
let busca = '';
let aberto = null; // o endereco do que esta na tela
let falha = ''; // o que nao carregou; some quando outro lugar abre
let brasilPorMunicipio = false; // como o Brasil estava na ultima vez: e para la que o "Voltar" leva
let padrao = PADRAO;
let filtro = PADRAO;
let pedido = 0;
let passo = 10; // tamanho da area na tabela, em centesimos de grau; quem manda e o zoom do mapa
let linhas = LINHAS;

function criar(tag, texto, filhos = []) {
  const e = document.createElement(tag);
  if (texto !== undefined && texto !== null) e.textContent = texto; // nome de cidade e de modelo vem da fonte: sempre texto, nunca HTML
  e.append(...filhos);
  return e;
}
const avisar = (texto) => { $('aviso').hidden = !texto; $('aviso').textContent = texto; };
const data = (iso) => iso.split('-').reverse().join('/');
const quantos = (n) => (n === 0 ? '0' : rotulo(n));
const variacao = (pct) => (pct === null ? '' : pct === 0 ? 'estável' : pct > 0 ? `subiu ${pct}%` : `caiu ${-pct}%`);
const botao = (texto, aoTocar) => {
  const b = criar('button', texto);
  b.type = 'button';
  b.addEventListener('click', aoTocar);
  return b;
};

function preencher(campo, valores, nome = (v) => v) {
  const s = form.elements[campo];
  s.replaceChildren(new Option(TODOS[campo], ''), ...valores.map((v) => new Option(nome(v), v)));
  s.value = filtro[campo];
}

function preencherModelos() {
  const s = form.elements.modelo;
  s.disabled = !filtro.marca;
  form.elements.marca.disabled = motos.modelos.length === 1;
  preencher('modelo', filtro.marca ? motos.modelos.filter((p) => p[0] === filtro.marca).map((p) => p[1]) : []);
  if (motos.modelos.length === 1) form.elements.marca.options[0].textContent = s.options[0].textContent = 'Não informado';
  else if (!filtro.marca) s.options[0].textContent = 'Escolha a marca';
}

function mostrarFiltros() {
  for (const campo of ['ano', 'tipo', 'cidade', 'marca', 'periodo']) form.elements[campo].value = filtro[campo];
  for (const c of form.elements.faixas) {
    c.checked = filtro.faixas.includes(c.value);
    c.parentElement.hidden = !opcoes.faixas.includes(c.value);
  }
  form.querySelector('fieldset').hidden = opcoes.faixas.length === 1;
  preencherModelos();
}

function barras(lista, dados, escrever = rotulo) {
  const maior = dados[0]?.[1] ?? 1;
  lista.replaceChildren(...dados.slice(0, 12).map(([nome, n]) => {
    const p = criar('progress');
    p.max = maior;
    p.value = escrever === rotulo && poucos(n) ? Math.min(maior, 1) : n;
    p.setAttribute('aria-hidden', 'true');
    return criar('li', null, [criar('span', nome), criar('span', escrever(n)), p]);
  }));
}

/** So nas areas de Sao Paulo: nos outros estados a area e a propria cidade. */
function centro(a) {
  const grau = (v) => Math.abs((v + 0.5) * passo / 100).toLocaleString('pt-BR', { maximumFractionDigits: 2, minimumFractionDigits: 2 });
  return `${grau(a.y)} S, ${grau(a.x)} O`;
}

function verNoMapa() {
  $('mapa').scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}

function tabela(areas) {
  $('t-tabela').textContent = motos.n ? 'Cidades em números' : 'Áreas do mapa em números';
  $('t-coluna').textContent = motos.n ? 'Cidade' : 'Área';
  $('tabela-texto').textContent = `${motos.n ? 'As mesmas das colunas em 3D.' : `Quadrados de cerca de ${passo === 10 ? 10 : 2} km, os mesmos das colunas em 3D.`}${mapa ? ' Toque no nome para ver no mapa.' : ''} "Oculto": um dos dois crimes tem menos de 5 casos.`;
  $('areas').replaceChildren(...areas.slice(0, linhas).map((a) => {
    const b = botao(a.cidade, () => {
      mapa.irPara((a.x + 0.5) * passo / 100, (a.y + 0.5) * passo / 100, passo);
      verNoMapa();
    });
    b.disabled = !mapa;
    return criar('tr', null, [criar('td', null, [b, ...(motos.n ? [] : [criar('small', centro(a))])]), ...partes(a).map((t) => criar('td', t)), criar('td', rotulo(a.n))]);
  }));
  $('mais').hidden = areas.length <= linhas;
}

/** Brasil, ou um estado que so tem veiculos em geral. */
function pintarBrasil() {
  const um = porTaxa.find((e) => e.uf === lugar);
  const soma = (campo) => (um ? um[campo] : porTaxa.reduce((s, e) => s + e[campo], 0));
  const [n, antes] = [soma('n'), soma('antes')];
  $('n-total').textContent = numero(n);
  $('n-quando').textContent = `${mesCurto(somarMeses(brasil.mes_final, -11))} a ${mesCurto(brasil.mes_final)}`;
  $('n-roubos').textContent = numero(soma('roubos'));
  $('n-furtos').textContent = numero(soma('furtos'));
  $('n-12').textContent = taxa((n * 10000) / soma('frota'));
  const pct = Math.round(((n - antes) * 100) / antes);
  $('n-12-contra').textContent = `da frota. Nos 12 meses anteriores foram ${numero(antes)} veículos (${variacao(pct)})`;

  const nome = (e) => nomes[e.uf];
  barras($('cidades'), porTaxa.map((e) => [nome(e), e.taxa]), taxa);
  barras($('modelos'), porTaxa.map((e) => [nome(e), e.n]).sort((a, b) => b[1] - a[1]), numero);
  $('t-tabela').textContent = 'Os 27 estados em números';
  $('t-coluna').textContent = 'Estado';
  $('tabela-texto').textContent = `Veículos em geral, de ${$('n-quando').textContent}. Da maior para a menor taxa por 10 mil veículos. Toque no nome para abrir.`;
  $('areas').replaceChildren(...porTaxa.slice(0, linhas).map((e) => criar('tr', null, [
    criar('td', null, [botao(nome(e), () => { irPara(e.uf); verNoMapa(); }), criar('small', `${taxa(e.taxa)} por 10 mil. ${COM_MOTOS.includes(e.uf) ? 'Tem motos separadas.' : SO_VEICULOS.includes(e.uf) ? 'Tem por município.' : ''}`)]),
    ...[e.roubos, e.furtos, e.n].map((v) => criar('td', numero(v)))])));
  $('mais').hidden = porTaxa.length <= linhas;
  $('rodape').textContent = `A taxa divide os casos de 12 meses pela frota de ${mesCurto(brasil.frota_em)}. Estados registram e publicam de jeitos diferentes: compare com cuidado.`;
}

/** Os numeros de um estado por municipio; sem estado aberto, os do Brasil continuam em cima e as listas sao de municipios. */
function pintarMunicipios() {
  const { pacotes: [p], lista } = municipios;
  const quais = lugar && p.unidade === 'motos' ? 'motos' : 'veículos';
  const motosDe = lista.filter((x) => x.unidade === 'motos');
  if (lugar) {
    const soma = (campo) => lista.reduce((s, x) => s + x[campo], 0);
    const [n, antes] = [soma('n'), lista[0].antes === null ? null : soma('antes')];
    const pct = antes === null ? 0 : Math.round(((n - antes) * 100) / antes);
    $('n-total').textContent = numero(n);
    $('n-quando').textContent = `${mesCurto(p.inicio)} a ${mesCurto(p.mes_final)}`;
    $('n-roubos').textContent = numero(soma('roubos'));
    $('n-furtos').textContent = numero(soma('furtos'));
    $('n-12').textContent = taxa((n * 10000) / soma('frota'));
    $('n-12-contra').textContent = `da frota. ${antes === null ? 'Sem os 12 meses anteriores para comparar' : `Nos 12 meses anteriores foram ${numero(antes)} ${quais} (${variacao(pct)})`}`;
    barras($('cidades'), porTaxaMun(lista).map((x) => [x.nome, x.taxa]), taxa);
    barras($('modelos'), lista.map((x) => [x.nome, x.n]), rotulo);
  } else {
    pintarBrasil();
    barras($('cidades'), porTaxaMun(motosDe).map((x) => [titulo(x), x.taxa]), taxa);
    barras($('modelos'), porTaxaMun(lista.filter((x) => x.unidade !== 'motos')).map((x) => [titulo(x), x.taxa]), taxa);
  }
  $('t-tabela').textContent = 'Municípios em números';
  $('t-coluna').textContent = 'Município';
  tabelaDeMunicipios();
  $('rodape').textContent = `A taxa divide os casos de 12 meses pela frota de ${mesCurto(p.frota_em)}. Município com menos de 20 casos fica fora das listas de taxa: dois ou três casos a mais mudariam tudo.`;
}
const titulo = (x) => (lugar ? x.nome : `${x.nome} (${x.uf})`);
const porTaxaMun = (lista) => lista.filter((x) => x.firme && x.taxa !== null).sort((a, b) => b.taxa - a.taxa);

function tabelaDeMunicipios() {
  const { lista } = municipios;
  const achados = busca ? procurar(lista, busca) : lugar ? lista : lista.filter((x) => x.unidade === 'motos').sort(maisCasos);
  $('tabela-texto').textContent = (busca ? `${numero(achados.length)} ${achados.length === 1 ? 'município' : 'municípios'} com "${busca}".` : lugar ? `Os ${numero(lista.length)} municípios, do que tem mais casos ao que tem menos.` : 'Os que têm mais motos levadas, nos seis estados que separam moto. Para ver os outros, escreva o nome no campo Município.')
    + `${mapa ? ' Toque no nome para ver no mapa.' : ''} "Oculto": um dos dois tem de 1 a 4 casos.`;
  $('areas').replaceChildren(...achados.slice(0, linhas).map((x) => {
    const b = botao(titulo(x), () => verMunicipio(x));
    b.disabled = !mapa;
    const detalhe = (lugar ? '' : `até ${mesCurto(x.ate)}: `) + (!x.n ? 'nenhum caso' : poucos(x.n) ? 'menos de 5 casos' : `${x.taxa === null ? 'sem frota' : taxa(x.taxa)} por 10 mil${lugar ? '' : x.unidade === 'motos' ? ' motos' : ' veículos'}${x.firme ? '' : ', poucos casos'}${x.pct === null ? '' : `, ${variacao(x.pct)}`}`);
    return criar('tr', null, [criar('td', null, [b, criar('small', detalhe)]), ...partes(x).map((v) => criar('td', v)), criar('td', quantos(x.n))]);
  }));
  $('mais').hidden = achados.length <= linhas;
}

function verMunicipio(x) {
  mapa?.irAoMunicipio(municipios.por.get(x.c));
  verNoMapa();
}

function pintar() {
  avisar(falha);
  if (municipios) { pintarMunicipios(); return; }
  if (!motos) { pintarBrasil(); return; }
  const indices = filtrar(motos, filtro);
  const soma = somar(motos, indices);
  const [roubos, furtos] = partes(soma);
  const { areas, semLocal } = porArea(motos, indices, passo);

  $('n-total').textContent = quantos(soma.n);
  $('n-quando').textContent = filtro.ano === 'antes' ? `fatos antes de ${resumo.primeiro_ano}` : filtro.ano ? `fatos de ${filtro.ano}` : `boletins de ${resumo.primeiro_ano} em diante`;
  $('n-roubos').textContent = roubos;
  $('n-furtos').textContent = furtos;
  const c = comparar12(motos, filtro, resumo.mes_final, resumo.primeiro_ano);
  $('n-12').textContent = quantos(c.atual);
  $('n-12-contra').textContent = `${mesCurto(c.inicio)} a ${mesCurto(resumo.mes_final)}` + (c.anterior === null ? '. A fonte não traz os 12 anteriores.'
    : `, contra ${quantos(c.anterior)} nos 12 anteriores (${variacao(c.pct) || 'base pequena para porcentagem'})`);

  barras($('cidades'), contar(motos, indices, 'cidade'));
  barras($('modelos'), contar(motos, indices, 'modelo'));
  tabela(areas);

  if (!indices.length) avisar('Nenhuma moto com esses filtros. Mude um filtro ou toque em Limpar.');
  const comLocal = soma.n ? Math.floor((100 * (soma.n - semLocal)) / soma.n) : 0;
  $('rodape').textContent = `${comLocal}% dos casos deste filtro têm local no mapa; os outros entram nos totais e nas listas.`
    + (motos.n ? ' O local é a cidade, marcada no centro do município.' : ` Em ${numero(resumo.sem_leitura)} de ${numero(totalDaBase())} motos da base não deu para ler a cilindrada, e elas ficam fora.`);
  mapa?.mostrar({ calor: porArea(motos, indices, 1).areas, dez: porArea(motos, indices, 10).areas, dois: porArea(motos, indices, 2).areas });
}

const totalDaBase = () => Object.values(resumo.totais).reduce((a, b) => a + b);

/** Leva o mapa ate a area com mais casos da cidade escolhida; sem cidade, volta ao estado. */
function enquadrar() {
  const a = filtro.cidade && porArea(motos, filtrar(motos, filtro), 10).areas[0];
  if (a) mapa?.irPara((a.x + 0.5) / 10, (a.y + 0.5) / 10, 10); else mapa?.verTudo();
}

function mudar(novo) {
  const outraCidade = novo.cidade !== filtro.cidade;
  filtro = novo;
  falha = '';
  linhas = LINHAS;
  history.replaceState(null, '', location.pathname + escreverURL(filtro, padrao, lugar));
  aberto = location.search;
  mostrarFiltros();
  pintar();
  if (outraCidade) enquadrar();
}

function lerFormulario(mudou) {
  const f = { ...padrao };
  for (const campo of ['ano', 'tipo', 'cidade', 'marca', 'modelo', 'periodo']) f[campo] = form.elements[campo].value;
  if (mudou === 'marca') f.modelo = '';
  f.faixas = [...form.elements.faixas].filter((c) => c.checked).map((c) => c.value);
  return f;
}

async function buscar(nome) {
  const r = await fetch(nome);
  if (!r.ok) throw new Error(`${nome}: ${r.status}`);
  return r.json();
}

/** Titulo, datas, aviso e analise do lugar aberto. */
function cabecalho() {
  const nome = nomes[lugar] ?? 'Brasil';
  const p = lugar && municipios?.pacotes[0]; // um estado, por municipio
  const deMotos = p?.unidade === 'motos';
  const analise = p ? p.texto : motos ? resumo.texto : lugar ? [] : brasil.texto;
  $('titulo').textContent = municipios ? `Roubo e furto ${p ? `de ${deMotos ? 'motos' : 'veículos'} ` : ''}por município: ${nome}` : !motos ? `Roubo e furto de veículos: ${nome}` : motos.n ? `Roubo e furto de motos: ${nome}` : `Roubo e furto de motos de média e alta cilindrada: ${nome}`;
  document.title = $('titulo').textContent;
  $('t-total').textContent = motos || deMotos ? 'Motos levadas' : municipios && !lugar ? 'Veículos levados nos 27 estados' : 'Veículos levados';
  $('t-12').textContent = motos ? `12 meses até ${mesCurto(resumo.mes_final)}` : `Por 10 mil ${deMotos ? 'motos' : 'veículos'}`;
  $('t-cidades').textContent = p ? `Municípios com maior taxa por 10 mil ${deMotos ? 'motos' : 'veículos'}` : municipios ? 'Maior taxa por 10 mil motos (seis estados)' : motos ? 'Cidades com mais casos' : 'Estados com maior taxa por 10 mil';
  $('t-modelos').textContent = p ? 'Municípios com mais casos' : municipios ? 'Maior taxa por 10 mil veículos (RJ, RS, MS e AC)' : motos ? 'Modelos mais levados' : 'Estados com mais casos';
  $('modelos').parentElement.hidden = motos?.modelos.length === 1;

  const ate = p ? p.mes_final : motos ? resumo.fato_mais_recente ?? resumo.mes_final : brasil.mes_final;
  const quando = ate.length > 7 ? data(ate) : mesCurto(ate);
  const visto = conferido[motos || p ? lugar : 'BR'];
  const aMao = A_MAO.includes(lugar);
  $('datas').textContent = `${municipios && !lugar ? 'Base nacional' : 'Dados'} até ${quando}. Fonte conferida${aMao ? ' à mão' : ''} em ${data(visto)}.`;
  if (!aMao && Date.now() - Date.parse(visto) > 15 * 864e5) $('datas').textContent += ' Atenção: a atualização automática está atrasada.';
  else if (Date.now() - Date.parse(ate) > 130 * 864e5) $('datas').textContent += ` A fonte não publica fatos novos desde ${quando}.`;

  $('analise-de').textContent = deMotos ? 'Motos de todas as cilindradas.' : motos ? (motos.n ? 'Motos de todas as cilindradas, sem os filtros da página.' : 'Acima de 400 cc, sem os filtros da página.') : municipios && !lugar ? 'Base nacional: os 27 estados, veículos em geral. O mapa e as listas são dos municípios.' : 'Veículos em geral, não só motos.';
  $('analise').replaceChildren(...(analise.length ? analise : analiseDoEstado()).map((t) => criar('li', t)));
  $('nota-texto').textContent = nota(nome);
  $('atalhos').hidden = Boolean(motos || municipios);
  $('voltar').hidden = !lugar;
  form.hidden = !motos;
  $('procura').hidden = !municipios;
  $('trocar').hidden = Boolean(lugar) && !COM_MOTOS.includes(lugar); // so quem tem as duas vistas
  $('trocar').textContent = !municipios ? 'Por município' : lugar ? 'Mapa de calor' : 'Por estado';
}

/** Estado sem motos separadas: o que a base nacional diz dele. */
function analiseDoEstado() {
  const posicao = porTaxa.findIndex((e) => e.uf === lugar) + 1;
  const e = porTaxa[posicao - 1];
  const buracos = brasil.alertas[lugar];
  const media = (porTaxa.reduce((s, x) => s + x.n, 0) * 10000) / porTaxa.reduce((s, x) => s + x.frota, 0);
  return [`Em 12 meses, ${numero(e.n)} veículos roubados ou furtados, contra ${numero(e.antes)} nos 12 anteriores (${variacao(e.pct)}).`,
    `São ${taxa(e.taxa)} por 10 mil veículos da frota. É a ${posicao}ª maior taxa dos 27 estados. No Brasil são ${taxa(media)}.`,
    ...(buracos ? [`Registros muito abaixo do normal em ${buracos.map(mesCurto).join(', ')}: a conta pode estar menor do que a real.`] : []),
    `Por município: ${SEM_MUNICIPIO[lugar]}.`];
}

function nota(nome) {
  if (municipios) return !lugar ? 'Dez estados publicam por município. Em seis a conta é só de motos; em RJ, RS, MS e AC é de veículos em geral. Os outros ficam em cinza: toque para ver o motivo. '
      + `São os 12 meses mais recentes de cada um: ${datasDe(municipios.pacotes)}.`
    : SO_VEICULOS.includes(lugar) ? `${nome}: por município, mas de veículos em geral. O estado não separa moto de carro e caminhão.`
      : 'Motos de todas as cilindradas, por município, em 12 meses.';
  if (!motos) return lugar ? `${nome}: este mapa ainda não traz os dados só de motos. Os números são de veículos em geral. Só de motos, por cidade, há estes:`
    : 'A base nacional traz os 27 estados, mas soma motos, carros e caminhões. Só de motos, por cidade, há estes:';
  if (!motos.n) return 'Só motos acima de 400 cc. Ligue "301 a 400" para somar essas.';
  if (motos.modelos.length === 1) return 'Só motos, por cidade. O estado não informa marca nem modelo: não dá para separar por cilindrada.';
  const acima = somar(motos, filtrar(motos, { ...padrao, faixas: ['media', 'alta'] })).n;
  return `Só motos, por cidade. De ${numero(totalDaBase())} motos, dá para confirmar ${quantos(acima)} acima de 400 cc. Em ${numero(resumo.sem_leitura)} a fonte não permite saber a cilindrada.`;
}

async function buscarMotos(uf) {
  if (uf !== 'SP') return buscar(`dados/${uf}.json`);
  const [m, r] = await Promise.all(['dados/motos.json', 'dados/resumo.json'].map(buscar));
  return { motos: m, resumo: r };
}

async function buscarMunicipios(ufs) {
  const partes = await Promise.all(ufs.map(async (uf) => {
    const [pacote, contornos] = await Promise.all([`dados/mun-${uf}.json`, `contornos/${uf}.json`].map(buscar));
    const lista = porMunicipio(pacote).map((x) => ({ ...x, uf, unidade: pacote.unidade }));
    const teto = tetoDe(lista);
    return { pacote, lista, teto, features: juntar(contornos, lista, teto, pacote.unidade, uf) };
  }));
  const features = partes.flatMap((x) => x.features);
  return { pacotes: partes.map((x) => x.pacote), lista: partes.flatMap((x) => x.lista), features, por: new Map(features.map((f) => [f.properties.c, f])), teto: partes[0].teto };
}


/** Abre o Brasil ou um estado, com os filtros que estiverem no endereco. */
async function abrirLugar(voltando) {
  const meu = ++pedido; // quem tocar em outro estado antes de este chegar fica com o ultimo
  let uf = lerLugar(location.search, Object.keys(nomes));
  let faltou = '';
  let pacote = { motos: null, resumo: null };
  let novos = null;
  try {
    if (verPorMunicipio(location.search, uf)) novos = await buscarMunicipios(uf ? [uf] : COM_MUNICIPIO);
    else if (COM_MOTOS.includes(uf)) pacote = await buscarMotos(uf);
  } catch (erro) {
    if (meu !== pedido) return;
    console.error(erro);
    faltou = `Não consegui carregar ${uf ? nomes[uf] : 'os municípios'}. Confira a internet e tente de novo.`;
    history[voltando ? 'pushState' : 'replaceState'](null, '', location.pathname + (aberto ?? '')); // quem usou o voltar do navegador pode tentar de novo
    if (aberto !== null) { // o que estava na tela continua valendo
      falha = faltou;
      $('lugar').value = lugar;
      avisar(falha);
      return;
    }
    uf = ''; // primeira abertura: o Brasil por estado ja esta carregado
  }
  if (meu !== pedido) return;
  falha = faltou;
  aberto = location.search;
  ({ motos, resumo } = pacote);
  municipios = novos;
  busca = $('busca').value = '';
  lugar = uf;
  if (!uf) brasilPorMunicipio = Boolean(novos);
  linhas = LINHAS;
  $('lugar').value = uf;
  if (motos) {
    opcoes = opcoesDe(motos);
    padrao = padraoDe(motos);
    filtro = lerURL(location.search, opcoes, padrao);
    const anos = opcoes.ano.filter((a) => a !== 'antes').reverse();
    if (opcoes.ano.includes('antes')) anos.push('antes');
    preencher('ano', anos, (a) => (a === 'antes' ? `Antes de ${resumo.primeiro_ano}` : a));
    preencher('tipo', opcoes.tipo, (v) => NOMES.tipo[v]);
    preencher('cidade', opcoes.cidade);
    preencher('marca', [...opcoes.marca].sort((a, b) => (a === 'Outra') - (b === 'Outra') || a.localeCompare(b, 'pt-BR')));
    preencher('periodo', opcoes.periodo, (v) => NOMES.periodo[v]);
    mostrarFiltros();
  }
  if (municipios) $('nomes').replaceChildren(...municipios.lista.map((x) => new Option(titulo(x))));
  cabecalho();
  mostrarNoMapa();
  pintar();
  if (motos && filtro.cidade) enquadrar();
}

function mostrarNoMapa() {
  if (municipios) mapa?.mostrarMunicipios(lugar, municipios.features, { teto: municipios.teto, unidade: municipios.pacotes[0].unidade, motivos: SEM_MUNICIPIO });
  else if (motos) mapa?.entrar(lugar, Boolean(motos.n)); else mapa?.mostrarBrasil(porTaxa, lugar);
}

function irPara(uf, porMunicipioTambem = false) {
  const q = new URLSearchParams({ ...(uf && { uf }), ...(porMunicipioTambem && { ver: 'municipios' }) }).toString();
  history.pushState(null, '', location.pathname + (q && `?${q}`));
  abrirLugar();
}

/** Escreveu o nome inteiro, ou escolheu na lista: o mapa vai ate la. */
function procurarMunicipio(e) {
  busca = $('busca').value.trim();
  linhas = LINHAS;
  const exato = busca ? municipios.lista.find((x) => titulo(x) === busca) ?? (e.type === 'submit' ? procurar(municipios.lista, busca)[0] : null) : null;
  tabelaDeMunicipios();
  if (exato && (e.type === 'submit' || e.type === 'change')) verMunicipio(exato);
}

async function abrir() {
  let estados, sp;
  try {
    [brasil, conferido, estados, sp] = await Promise.all(['dados/brasil.json', 'dados/fontes.json', 'estados.json', 'dados/verificacao.json'].map(buscar));
  } catch (erro) {
    console.error(erro);
    avisar('Não consegui carregar os dados. Confira a internet e abra a página de novo.');
    return;
  }
  conferido.SP = sp.verificado_em;
  porTaxa = porEstado(brasil);
  nomes = Object.fromEntries(estados.features.map(({ properties: p }) => [p.uf, p.nome]));
  const grupo = (rotulo, ufs) => {
    const g = criar('optgroup', null, ufs.map((uf) => new Option(nomes[uf], uf)));
    g.label = rotulo;
    return g;
  };
  const emOrdem = Object.keys(nomes).sort((a, b) => nomes[a].localeCompare(nomes[b], 'pt-BR'));
  $('lugar').replaceChildren(new Option('Brasil', ''), grupo('Só motos', emOrdem.filter((uf) => COM_MOTOS.includes(uf))), grupo('Veículos, por município', emOrdem.filter((uf) => SO_VEICULOS.includes(uf))), grupo('Veículos, só o estado', emOrdem.filter((uf) => uf in SEM_MUNICIPIO)));
  $('atalhos').replaceChildren(...COM_MOTOS.map((uf) => botao(nomes[uf], () => irPara(uf))));
  await abrirLugar();

  const naVista = () => (SO_VEICULOS.includes(lugar) ? brasilPorMunicipio : Boolean(municipios));
  $('lugar').addEventListener('change', (e) => irPara(e.target.value, naVista() && (!e.target.value || COM_MOTOS.includes(e.target.value))));
  $('voltar').addEventListener('click', () => irPara('', naVista()));
  $('trocar').addEventListener('click', () => irPara(lugar, !municipios));
  $('busca').addEventListener('input', procurarMunicipio);
  $('busca').addEventListener('change', procurarMunicipio);
  $('procura').addEventListener('submit', (e) => { e.preventDefault(); procurarMunicipio(e); });
  addEventListener('popstate', abrirLugar);
  form.addEventListener('change', (e) => mudar(lerFormulario(e.target.name)));
  form.addEventListener('submit', (e) => e.preventDefault());
  form.addEventListener('reset', (e) => { e.preventDefault(); mudar({ ...padrao }); });
  $('mais').addEventListener('click', () => { linhas += LINHAS * 2; if (municipios) tabelaDeMunicipios(); else pintar(); });

  mapa = await criarMapa({
    lugar: $('mapa'), botao3d: $('ver3d'), legenda: $('legenda-texto'), estados, aoEscolherEstado: irPara,
    aoMudarEscala: (p) => { passo = p; if (motos) { linhas = LINHAS; tabela(porArea(motos, filtrar(motos, filtro), passo).areas); } },
  });
  mostrarNoMapa();
  pintar();
  if (motos && filtro.cidade) enquadrar();
}

abrir();
