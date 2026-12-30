"""Compatible port 8088 host. Keep the old access-log format for the panel decoders."""
import json
import os
import re
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(os.getenv('PAPERHOME_PANEL_ROOT', '/opt/paperhome-tizen'))
CONTROL = Path(os.getenv('PAPERHOME_PANEL_CONTROL', '/etc/paperhome-panel-rollout.json'))
RELEASES = Path(os.getenv('PAPERHOME_PANEL_RELEASES', '/opt/paperhome-panel-releases'))
FILES = {'/sssp_config.xml', '/PaperHomeDiagnostics.wgt'}


def events(body):
    rows = json.loads(body)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 24:
        raise ValueError
    if not all(isinstance(row,str) and len(row)<=4096 and
               re.match(r'^\d{4}-\d\d-\d\dT[\d:.]+Z v[\d.]+ ',row) for row in rows):
        raise ValueError
    return rows


class Panel(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Only the configured displays need cross-origin access (their app is a
        # packaged web page). Everyone else gets no CORS grant.
        if self.client_address[0] in self.config():
            self.send_header('Access-Control-Allow-Origin','*')
        self.send_header('Cache-Control','no-store')
        super().end_headers()

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def config(self):
        try:
            return json.loads(CONTROL.read_text())
        except (OSError,ValueError):
            return {}

    def do_POST(self):
        if self.path!='/diagnostic-batch' or self.client_address[0] not in self.config():
            return self.send_error(403)
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0 < length <= 350000:
                raise ValueError
            batch=events(self.rfile.read(length))
        except (ValueError,RecursionError):
            return self.send_error(400)
        for line in batch:
            self.log_message('"GET /diagnostic?event=%s&t=0 HTTP/1.1" 204 -',quote(line,safe=''))
        self.send_response_only(204)
        self.end_headers()

    def send_head(self):
        if urlsplit(self.path).path not in FILES:
            self.send_response(404)
            self.end_headers()
            return None
        release=self.config().get(self.client_address[0])
        self.directory=str(RELEASES/release if release in ('trial','restore') else ROOT)
        return super().send_head()


if __name__=='__main__':
    ThreadingHTTPServer(('0.0.0.0',8088),Panel).serve_forever()
