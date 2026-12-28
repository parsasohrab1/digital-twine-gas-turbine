import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class SpaRequestHandler(SimpleHTTPRequestHandler):
    def _resolve_spa_route(self):
        request_path = urlsplit(self.path).path
        requested_file = Path(self.translate_path(request_path))
        if request_path != "/" and not requested_file.is_file() and not Path(request_path).suffix:
            self.path = "/index.html"

    def do_GET(self):
        self._resolve_spa_route()
        super().do_GET()

    def do_HEAD(self):
        self._resolve_spa_route()
        super().do_HEAD()


if __name__ == "__main__":
    os.chdir("/srv/www")
    ThreadingHTTPServer(("0.0.0.0", 8000), SpaRequestHandler).serve_forever()
