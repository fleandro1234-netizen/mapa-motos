# Créditos e licenças

| O quê | De quem | Licença | Como entrou |
|---|---|---|---|
| Boletins de veículos subtraídos | SSP-SP, portal de transparência | dado público | baixado pelo robô, tratado e somado |
| Roubo e furto de veículos por estado | Ministério da Justiça e Segurança Pública, base nacional | dado aberto (Decreto 8.777/2016, art. 4º) | somado por estado e mês |
| Frota por estado | Senatran, Ministério dos Transportes | dado aberto (mesmo decreto) | `robo/frota.json` |
| Motos por município: BA | SSP-BA, painel público | dado público | só contagem somada |
| Motos por município: ES | Governo do Espírito Santo, dados.es.gov.br | dado aberto | somado por município |
| Motos por município: MG | Observatório de Segurança Pública de Minas Gerais | dado aberto | somado por município |
| Motos por município: MT | SESP-MT, geoportal | dado público | somado por município |
| Motos por município: RR | Polícia Civil de Roraima | dado público | somado por município |
| Municípios, centros e contornos | IBGE, API de localidades e de malhas | dado público | `robo/cidades.json`, `robo/lugares.json` e `site/estados.json` |
| Letra Archivo | The Archivo Project Authors | SIL OFL 1.1 (`site/marca/OFL.txt`) | cópia sem alteração |
| Marca BOX 1200 | BOX 1200 | da empresa, uso só neste mapa | `site/marca/logo-box1200.webp` |
| MapLibre GL JS 6.21.0 | MapLibre contributors | BSD-3-Clause (`site/mapa/LICENSE.txt`) | cópia sem alteração, SHA-256 conferido em teste |
| Fundo do mapa | OpenFreeMap, OpenMapTiles e OpenStreetMap contributors | ODbL (dado) | lido na hora, com crédito no mapa e no rodapé |

Base de ideias: `JH-2002/trajeto-seguro-sp` (robô que acompanha a SSP) e `moraesvictor/mapa-roubo-veiculos-sp` (tratamento da planilha), os dois MIT.
O código daqui foi escrito do zero: comparação linha a linha em 24/12/2026 não achou trecho em comum. O crédito está no rodapé da página.
