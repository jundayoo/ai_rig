"""ai_rig をブラウザで開くための小さなサーバー。使い方: python3 tools/serve.py [ポート(8791)]
python3 -m http.server は同時の接続を 5 本しか待たないので、レイヤーの画像を一度に 20 枚以上読むと
接続が切られて loadPuppet が失敗する(window.__rig が無いまま)。待ち行列を広げ、キャッシュも切る。
"""
import json
import re
import sys
import threading
import time
from functools import partial
from urllib.parse import parse_qs, urlparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


root = Path(__file__).resolve().parents[1]


# ---- スタジオ(studio.html)の状態。AI が tools/rig.py から POST /api/studio/op で変え、画面が GET /api/studio/state を読む ----
# 状態はこのサーバーのメモリだけに置く(立ち上げ直すと最初に戻る)
STUDIO_PARAMS = ("breath", "angleX", "angleY", "angleZ", "eyeOpenL", "eyeOpenR", "eyeX", "eyeY", "mouthOpen")
OVERLAYS = ("grid", "pivot", "chain", "landmarks", "ref", "refOverlay")
studio_lock = threading.Lock()
studio = {
    "rev": 0,
    "params": {"angleX": 0, "angleY": 0, "angleZ": 0},
    "selected": None,
    "overlays": {"grid": True, "pivot": True, "chain": True, "landmarks": True, "ref": True, "refOverlay": False},
    "say": None,
    "history": [],
    "check": None,
    "reload": 0,
}


def studio_op(o):
    """1 つの操作を状態に入れる。返すのは履歴に書く一言"""
    op = o.get("op")
    S = studio
    if op == "set":
        k, v = o.get("param"), o.get("value")
        if k not in STUDIO_PARAMS:
            raise ValueError(f"知らないパラメータ: {k}(使えるのは {', '.join(STUDIO_PARAMS)})")
        if v is None:
            S["params"].pop(k, None)
            return f"{k} を既定に戻す"
        S["params"][k] = round(float(v), 4)
        return f"{k} = {S['params'][k]:g}"
    if op == "key":
        ax, ay = float(o.get("ax", 0)), float(o.get("ay", 0))
        S["params"]["angleX"], S["params"]["angleY"] = ax, ay
        return f"キー {ax:g},{ay:g}"
    if op == "reset":
        S["params"] = {"angleX": 0, "angleY": 0, "angleZ": 0}
        return "パラメータを全部 0 に"
    if op == "select":
        S["selected"] = o.get("deformer") or None
        return f"デフォーマ {S['selected']} を選ぶ" if S["selected"] else "選ぶのをやめる"
    if op == "overlay":
        n = o.get("name")
        if n not in OVERLAYS:
            raise ValueError(f"知らない重ねる物: {n}(使えるのは {', '.join(OVERLAYS)})")
        S["overlays"][n] = bool(o.get("on", not S["overlays"][n]))
        return f"重ねる物 {n} を {'出す' if S['overlays'][n] else '消す'}"
    if op == "say":
        S["say"] = {"text": str(o.get("text", "")), "t": time.time()}
        return "一言: " + S["say"]["text"]
    if op == "reload":
        S["reload"] += 1
        return "モデルを読み直す"
    if op == "check":
        S["check"] = {**(o.get("result") or {}), "t": time.time()}
        return "点検の結果を更新"
    raise ValueError(f"知らない op: {op}")


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/api/studio/state":
            return super().do_GET()
        since = parse_qs(u.query).get("since", [None])[0]
        with studio_lock:
            body = {"rev": studio["rev"]} if since is not None and since == str(studio["rev"]) else studio
            data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # 振り子の調整パネルの「保存」: POST /api/springs?model=ai4 で rig.json の springs の数値だけを書き換える(書く直前に読み直す)
    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/studio/op":
            return self.studio_post()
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

    def studio_post(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            ops = body if isinstance(body, list) else [body]
            with studio_lock:
                for o in ops:
                    text = studio_op(o)
                    studio["rev"] += 1
                    studio["history"].insert(0, {"t": time.time(), "op": o.get("op"), "text": text})
                del studio["history"][200:]
                data = json.dumps({"ok": True, "rev": studio["rev"]}, ensure_ascii=False).encode()
        except Exception as e:
            data = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False).encode()
            self.send_response(400)
        else:
            self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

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
print(f"http://127.0.0.1:{port}/studio.html?model=ai4", flush=True)
Server(("127.0.0.1", port), partial(Handler, directory=str(root))).serve_forever()
