"""Abre o mapa neste computador, do mesmo jeito que ele vai ao ar: as regras de seguranca estao na propria pagina.

    python3 servir.py            so serve
    python3 servir.py --abrir    serve e abre o navegador
"""
import functools
import http.server
import sys
import webbrowser
from pathlib import Path

SITE = Path(__file__).resolve().parent / 'site'
PORTA = 8137


class Pagina(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.mjs': 'text/javascript'}

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def log_message(self, *a):
        pass


def main():
    endereco = f'http://localhost:{PORTA}/'
    try:
        servidor = http.server.ThreadingHTTPServer(('127.0.0.1', PORTA), functools.partial(Pagina, directory=str(SITE)))
    except OSError:
        servidor = None  # ja esta aberto em outra janela
    print(f'Mapa em {endereco}' + ('' if servidor else ' (já estava aberto)'))
    if '--abrir' in sys.argv:
        webbrowser.open(endereco)
    if servidor:
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
