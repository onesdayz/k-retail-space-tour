"""Static server for the tour plus one POST endpoint that the capture page uses to save renders.

Usage: python builder/serve.py [port]   (serves the repository root on 127.0.0.1)
POST /save?name=<file>.png with a data: URL body writes drafts/renders/<file>.png.
"""
import base64, http.server, os, re, sys, time, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "drafts", "renders")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        name = query.get("name", [""])[0]
        if not re.fullmatch(r"[\w.-]+\.png", name):
            self.send_error(400, "bad name"); return
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        os.makedirs(OUT, exist_ok=True)
        data = base64.b64decode(body.split(",", 1)[1])
        for attempt in range(20):                         # OneDrive briefly locks files while syncing
            try:
                with open(os.path.join(OUT, name), "wb") as f:
                    f.write(data)
                break
            except OSError:
                if attempt == 19:
                    raise
                time.sleep(.5)
        self.send_response(204); self.end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
