"""キャラ(モデル)のフォルダを 1 か所で選ぶ。道具(tools/*.py)は、キャラの場所をここから読む。

使い方: 環境変数 AI_RIG_MODEL にキャラの名前(models/ の下のフォルダ名)を入れて道具を流す。無ければ ai4(あい)。
  AI_RIG_MODEL=<キャラ> uv run … tools/<道具>.py …
`--model` の引数がある道具は、それが優先される(環境変数はその既定値になるだけ)。

NAME = キャラの名前 / DIR = <リポジトリ>/models/<名前> の Path / URL = ブラウザの中で使う相対パス("models/<名前>/")
"""
import os
from pathlib import Path

NAME = os.environ.get("AI_RIG_MODEL") or "ai4"
DIR = Path(__file__).resolve().parents[1] / "models" / NAME
URL = f"models/{NAME}/"


def art(layer):
    """レイヤーの「元の絵」のファイル。分ける道具(kf_irisparts・kf_expreyes)が取っておいた <名前>.orig.png があればそれ、無ければ今の絵。
    絵から形を測る道具(kf_expr など)は、これで読む(分けた後の穴あきの絵から測らない)"""
    p = DIR / layer["file"]; o = p.with_suffix(".orig.png")
    return o if o.exists() else p
