"""ai_rig をブラウザで開くための小さなサーバー。使い方: python3 tools/serve.py [ポート(8791)]
python3 -m http.server は同時の接続を 5 本しか待たないので、レイヤーの画像を一度に 20 枚以上読むと
接続が切られて loadPuppet が失敗する(window.__rig が無いまま)。待ち行列を広げ、キャッシュも切る。
"""
import json
import re
import sys
from functools import partial
from urllib.parse import parse_qs, urlparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


root = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    # 振り子の調整パネルの「保存」: POST /api/springs?model=ai4 で rig.json の springs の数値だけを書き換える(書く直前に読み直す)
    def do_POST(self):
        u = urlparse(self.path)
        model = parse_qs(u.query).get("model", [""])[0]
        if u.path != "/api/springs" or not re.fullmatch(r"[a-z0-9_]+", model):
            self.send_error(404)
            return
        p = root / "models" / model / "rig.json"
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            rig = json.loads(p.read_text())
            for name, vals in body.items():
                if name in rig.get("springs", {}):
                    for k, v in vals.items():
                        if k in ("gain", "hz", "damping", "maxPx", "idlePx") and isinstance(v, (int, float)):
                            rig["springs"][name][k] = round(v, 4)
            p.write_text(json.dumps(rig, ensure_ascii=False, indent=1))
        except Exception as e:
            self.send_error(400, str(e))
            return
        self.send_response(200)
        self.end_headers()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 256
    daemon_threads = True


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8791
print(f"http://127.0.0.1:{port}/index.html?model=ai4", flush=True)
Server(("127.0.0.1", port), partial(Handler, directory=str(root))).serve_forever()
