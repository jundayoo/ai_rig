# 引き継ぎ: 口の形・表情の絵を ai4 に入れる(ai_rig)

## 1. 担当した範囲
- mesh-avatar-studio の口(あ・半開きのあ・い・お)と表情の目を ai4 のレイヤーにした(tools/import_mesh_expr.py)【確】
- 怒りの目と眉を Codex で描き直した(make_angry.py)。表情の時のまばたき(exprBlink・closed_*)も作った【確】
- 怒りをむくれ顔にした(make_angry_mouth.py・puff)。ほかに首の headAxis も足した【確】

## 2. 作って入れる順(ai_rig のフォルダで。生成は全部 Codex のサブスクの image_gen)
| 何を | コマンド | 作る物 |
|---|---|---|
| mesh の口・目 | `python3 tools/import_mesh_expr.py` | layers/m_*.png と model.json の項目(mesh 側は読むだけ)【確】 |
| 怒りの目・眉 | `make_angry.py prep` → codex → `make_angry.py add` | m_eyes_angry と m_brow_angry(前髪の上)【確】 |
| 古い表情の閉じ目 | `redraw_closed_eyes.py prep`(びっくりだけは `prep_surprised`)→ codex → `add` | closed_{surprised,sad,half,shy}【確】 |
| むくれ口・頬の赤み | `make_angry_mouth.py prep` → codex → `prep_mouth` → codex → `add` | m_mouth_angry(線だけ)と m_blush_angry【確】 |
- codex の呼び方: `codex exec -s read-only --skip-git-repo-check -i 顔 -i マスク [-i 見本] < prompt.txt`。終わったら `extract_codex_image.py <dir> --since <開始時刻>` で回収する【確】
- 頼み方・マスク・生成した絵は source/expr960/(closed/・pout/)に置いてコミットする。ログはコミットしない【確】
- 新しい表情の足し方【確】
  - rig.json の `expressions.<名前>` に show と hide を書く。必要なら brow・puff も。
  - レイヤーは layers に role を書く(口は mouth、目と眉は feature)。
  - 新しいレイヤーは必ずどれかの show に入れる(下の落とし穴を参照)。
  - まばたきさせたい表情は exprBlink にも足す。
- 新しいキャラの時【覚】
  - import_mesh_expr.py の S/TX/TY(1254 → 960 の拡大と位置)を、目印(瞳 2 つと口の中心)で合わせ直す。
  - BOX(318,150,648,480)は ai4 の顔の切り出し範囲なので、これもキャラごとに変わる。

## 3. 次の人が必ず知るべき事
- どの表情の show にも入っていないレイヤーは、ふつうの顔で常に見える。要らなくなったら、レイヤーごと消す【確】
- 古い表情(eyes_surprised など)は、眉ごと 1 枚の絵。外側は透明で、肌の色が顔よりピンク寄り【確】
- exprBlink: 目の開き(L と R の平均)が at(0.5)未満の間だけ、hide を消して show を出す。重ねずに入れ替える【確】
- 口パク(visemes): mouthOpen が minOpen 未満で閉じ口。closedOnly(m_mouth_angry・m_mouth_sad)は喋る間だけ消える【確】
- import_mesh_expr.py は m_mouth_angry と m_eyes_half を作らない。作ると描き直した物を上書きする【確】
- puff は layers に `puff: true` が付いた部品だけを押す(face・m_blush_angry・ears)。耳を外すと頬が耳たぶを隠す【確】
- 変更前と同じかの確認は、HEAD を git archive したフォルダを RIG で読ませ、51 枚(11 表情 × angleX、目の開き、口、自動、髪)を画素で比べる【確】
- 撮影は headless Chrome(Metal)で canvas を取る。`__rig.state({set, settle})` と `__rig.advance(dt)` を使う(scratchpad の drive.py)【確】

## 4. 落とし穴
| やった事 | 起きた事 | 正しくは |
|---|---|---|
| m_eyes_half を show から外しただけ | ふつうの顔に半目が出た | レイヤーと rig の項目ごと消す【確】 |
| 古い表情の閉じ目に mesh の閉じ目を肌ごと貼った | 額に横の帯、まばたきで色がちらつく | 線だけ取り込み、肌は周りから埋める【確】 |
| 列ごとの縦の塗りで目を埋めた | 鼻の根元に四角い段、ピンクの帯 | ラプラスで埋め、周りの色は下の face と重ねて見る【確】 |
| 埋める範囲を広げた | 眉が欠けて点線になった | 横長の暗い線(眉)を範囲から除く【確】 |
| 描いた絵をそのままマスクで切った | 口がマスクの外(右)に描かれていた | 線の塊を探して口の真ん中へ置き直す(line_mouth)【確】 |
| puff を y 352 から始めた | 頬で輪郭が折れ、耳たぶが隠れた | y 300〜385〜420 で始め、耳も押す【確】 |
| puff 24px | 顔が四角くなった | 20px まで【確】 |
| 位置合わせを肌の所だけでした | 平らな肌はどこでも合い、ずれが上限まで振れた | 元の絵全体で合わせてから、レイヤーのずれを足す【確】 |
| 頬の赤みを色 1 つで作った | 赤みの中の斜線が消えた | 描いた色を解く(blush_rgb)【確】 |
| 赤みの楕円の縁でそのまま切った | 下側が横に切れて見えた | 内側から薄くする【確】 |

## 5. じゅんの一言 → まず疑う所 → 直し方
| じゅんの一言 | まず疑う所 | 直し方 |
|---|---|---|
| 「眠そうなジト目に見える」 | mesh の半目と、前髪に隠れる眉 | 目と眉を描き直す。眉は前髪の上に乗せる【確】 |
| 「表情の時も、まばたきの一瞬だけ閉じ目に差し替える」 | exprBlink の hide と show | 表情ごとに閉じ目を足す【確】 |
| 「Y みたいな口」「見本どおりに」 | 左右対称の ω にしていないか | ⌒ の右端にだけ縦のはね。見本の口を拡大して -i で渡す【確】 |
| 「口膨らますやつや」「もっと膨らませる」 | puff の px と y、耳 | px を上げ、範囲を上から始め、耳も押す【確】 |
| 「^^ に見える」 | 閉じ線が上に弧を描いている | 下向きの弧(真ん中が低い)で頼み直す【確】 |
| 「首も一緒に左右に揺れるのっておかしくない?」 | roles.neck が angleX に全部ついて行く | headAxis で angleX 0.1・angleZ 0.5【確】 |

## 6. やり残し・自信が無い所
- てれの閉じ目のまわりに、うっすら明るい楕円がある(じゅんは今のままでよいと判断)【確】
- ジト目の閉じ目は、眉の下にピンクが少し残る(開いた時と同じ色)【確】
- puff は横の髪に隠れる所が多く、見本ほど劇的ではない【確】
- redraw_closed_eyes.py の位置合わせは、ずれがあると 9 分かかる探し方のまま。合っていれば一瞬で終わる【確】
- headAxis と puff は head.turn(擬似 3D の首振り)のモデルで試していない【確】
- 新しいキャラで S/TX/TY と BOX を作り直す手順は、通して試していない【覚】
