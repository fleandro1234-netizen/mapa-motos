# Mapa de roubo e furto no Brasil

Página: https://fleandro1234-netizen.github.io/mapa-motos/

- Os 27 estados, pela taxa de roubo e furto de veículos por 10 mil da frota.
- Só motos, por cidade, modelo e cilindrada: São Paulo, Bahia, Espírito Santo, Mato Grosso e Roraima. Minas Gerais, sem modelo.
- Por município, pela taxa sobre a frota: esses seis, só com motos, e Rio de Janeiro, Rio Grande do Sul, Mato Grosso do Sul e Acre, com veículos em geral.

`site/dados/zonas-SP.json`: quadrados de cerca de 1 km em São Paulo com 60 roubos de moto ou mais no entorno de 3 km, em 24 meses. É o que o aplicativo lê para avisar na rota.

Todo dia útil um robô confere as fontes públicas, refaz as contas e publica. Se algo não fecha, o dado anterior fica no ar; se uma fonte
passa dez dias sem responder, a rodada termina vermelha. O robô descarta placa, boletim, dia e endereço na leitura, e nada disso entra aqui.

Abrir neste computador: `python3 servir.py --abrir`. Testes: `python3 -m unittest discover -s testes -t .` e `node --test testes/*.test.js`.

Fontes e licenças: [CREDITOS.md](CREDITOS.md).
