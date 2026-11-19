"""ai_rig をブラウザで開くための小さなサーバー。使い方: python3 tools/serve.py [ポート(8791)]
python3 -m http.server は同時の接続を 5 本しか待たないので、レイヤーの画像を一度に 20 枚以上読むと
接続が切られて loadPuppet が失敗する(window.__rig が無いまま)。待ち行列を広げ、キャッシュも切る。
"""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 256
    daemon_threads = True


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8791
root = Path(__file__).resolve().parents[1]
print(f"http://127.0.0.1:{port}/index.html?model=ai4", flush=True)
Server(("127.0.0.1", port), partial(Handler, directory=str(root))).serve_forever()
