# ai_rig

あいの PSD を、Live2D を使わずにブラウザ(依存なしの WebGL)で動かす。呼吸・まばたき・口パク・髪揺れ・首振り・目線。

## 開く

```
cd ~/dev/tools/ai_rig
python3 -m http.server 8000
```

http://localhost:8000/ を開く。右のパネルでスライダー・自動・マウス追従・マイクで口パク(押した時だけ許可を求める)・背景の色。

### URL の引数

| 引数 | 意味 |
|---|---|
| `transparent=1` | 背景を透明にしてパネルを消す(OBS のブラウザソース用) |
| `ui=0` | パネルを消す |
| `size=1080` | キャンバスの大きさ(画素)を固定 |
| `seed=7` | 乱数の種(まばたき・目線・揺れの予定が決まる) |
| `t=3.5` | その時刻まで決まった刻みで進めて止める(撮影用) |
| `set=angleX:0.8,mouthOpen:0` | 値を手動で固定 |
| `auto=0` | 自動を切る |
| `follow=0` / `follow=1` | マウス追従 |
| `bg=gray` / `bg=%23e6e6e6` | 背景(gray white green dark blue か色) |

## 外から動かす

```js
import { loadPuppet } from './runtime/puppet.js';
const puppet = await loadPuppet(canvas, { seed: 1 });
puppet.set('mouthOpen', 0.6);   // 手動の値(自動より優先)
puppet.release('mouthOpen');    // 自動に戻す
puppet.lookAt(0.3, -0.2);       // 視線と首を向ける(null で解除)
puppet.update(dt); puppet.render();
```

パラメータ: `breath` `angleX` `angleY` `angleZ`(-1〜1)、`eyeOpenL` `eyeOpenR` `mouthOpen`(0〜1)、`eyeX` `eyeY`(-1.5〜1.5。±1 = ふだんの振り切り = `eyes.iris.px`。マウス追従・よそ見は ±1 の中のまま。その先は、仕草の `gazeX`・`gazeY` と外からの `set` だけが使う。黒目は白目の形で切り抜かれるので、はみ出さずに欠ける)。
`update(dt)` は 1/120 秒以下の刻みで物理を回し、乱数は種つきなので、同じ種・同じ dt の列なら毎回同じ絵になる。
開いた index.html では `window.__rig`(advance / state / hairPeak)で撮影できる。

身振り(F39): `puppet.gesture('wave')`(手を振る)・`puppet.gesture('peace')`(ピース)。ビューアーではボタンか、キー Q / W、URL の `?gesture=wave`。途中で別の身振りを出しても跳ばずにつながる。腕を直に動かすなら `puppet.set('armR_shoulder', 度)` など(`armR_*` = あいの右腕、`armL_*` = 左腕。`shoulder`・`elbow`・`wrist` は度、`hand` は 0 = 下ろした手・1 = 開いた手・−1 = ピース、`short` は前腕の縮み)

## rig.json(数値の調整はここだけ)

`models/ai/rig.json`。座標はキャンバス(1254x1254)の画素。

- `head`: 首の支点・頭の中心と半径・角度 1 あたりの動き(px / 度)
- `roles`: レイヤーの種類ごとの動き。`head` = 頭について行く割合(数字か [[y,重み],…] の y のランプ)、`depth` = 視差(頭を楕円の球とみなし手前ほど大きく)、`hangY` = これより下は平行移動で垂れる、`edgeMin` = 輪郭での視差
- `layers`: PSD のレイヤー名 → role。`eye` / `eyeMask` / `iris` / `mouth` / `patch`(閉じ差分)/ `spring`(髪のばね)/ `springMix`(左右のばねを x で混ぜる)/ `cell`(格子の細かさ)
- `<名前>__review` は名前の同じ親と同じ動きになる。名前で決まらない物だけ `reviewParents`
- `ghostFade`: 目・口を閉じる時だけ薄くする範囲(review の拾い残しの線を消す)
- `underlays`: 縮めた目・口の下に閉じ差分を肌として敷く
- `head.turn`(ai4 から): 擬似 3D の首振り。Live2D のキーフォームと同じで、`keys` = [元の位置, angleX/Y が 1 の時の位置](頭の楕円 `ell` の半径を 1 とした座標)の間をつなぐ。肌・髪・耳・首は網ごと写し、目・眉・鼻・口・頬の赤みは `sticker`(形を保ったまま位置だけ動く。手前の目は `nearEye` 倍、奥の目は `farEye` [横, 縦] 倍)。数字は目標の動画を測って決めた(`docs/qa/headturn/measure.md`)。役ごとの `ell`(髪は一回り大きい殻)・`keys`・`soft`(髪: 縮みをならす)は `roles` に。`head.turn` が無いモデルは前の視差のまま
- ai4 の首振りの数字は、じゅんの見本 4 枚(`source/angle_refs`)を測って合わせた(`docs/qa/headturn/refs_measure.md`)。首は `pinchUp`(上を向くとあごの下で細く)と `bendTop`(左右で上の端だけあごの方へ)
- 紐など服の部品は `tools/split_strings.py` で切り出し、ばねに `drive`(揺らす元の役)と `drivePoint` を書くと頭の動きに遅れて揺れる
- `visemes`(ai4): 口パクの絵(mesh-avatar-studio で描いた あ・半開きのあ・い・お)。mouthOpen が `minOpen` 未満は閉じ口、上は母音の絵 1 枚に重ねずに入れ替える。母音は `puppet.setVowel('a'|'i'|'u'|'e'|'o')`(u は お を細く、e は 半開きのあ を広く)。画面では母音のボタンと a/i/u/e/o のキー
- `brows`(ai4): 表情の `brow: { y, tilt }` で眉のレイヤーを上下・傾ける(+tilt で眉頭が下がる)
- ai4 の angry(おこ)の目と眉は `tools/make_angry.py`(prep → Codex の image_gen で前髪なしの顔とマスクから描く → add)。眉 `m_brow_angry` は前髪の上に乗る(漫符のように前髪越しに見える)
- ai4 の angry の口とほっぺは `tools/make_angry_mouth.py`(prep → Codex の image_gen で強い頬の赤み、prep_mouth → 見本どおりの口(⌒ の右端にだけ小さなはね) → add)。口 `m_mouth_angry` は描いた線だけ、赤み `m_blush_angry` は顔と一緒に動く膜。ほっぺの輪郭のふくらみはメッシュで `expressions.angry.puff`(layers の `puff: true` の部品 = 顔・頬の赤み・耳を頬の高さだけ外へ押す)。確認の絵 `docs/qa/mouth_expr/angry3.png`・`angry3.mp4`
- ai4 の `m_*` のレイヤーは `python3 tools/import_mesh_expr.py` で mesh-avatar-studio の projects/ai から作る(元の絵と ai4 は同じ絵の 0.4231 倍。確認の絵は `docs/qa/mouth_expr/`)
- `exprBlink`(ai4): 表情の時のまばたき。目の開き(eyeOpenL/R の平均)が `at` 未満の一瞬だけ、表情の目のレイヤー(`hide`)を消して閉じ目(`show`)に入れ替える(重ねない)。目を開いている時・表情でない時は前と同じ。閉じ目は angry・sad2・surprise2 が mesh の `m_eyes_closed`、古い表情(surprised・sad・half・shy)は `tools/redraw_closed_eyes.py`(prep → Codex の image_gen でその表情のまま目を閉じた絵 → add)で描いた閉じ目の線だけを取り込み、目の所の肌は周りの肌からなめらかに埋めた `closed_*`(眉は残る。確認の絵は `docs/qa/blink/`。前の作り方 `make_closed_eyes.py` は目の範囲を出すのに使う)
- `exprEyes`・`exprParts`(ai4・ai4t。F47。`tools/kf_exprparts.py add` が書く。手で直さない): 表情の目は部品の層(`<表情>_eyewhite`・`_eyelash`・`_eyebrow`。画像生成した「分解された目」)で出し、黒目は、ふつうの顔の黒目 3 層(虹彩・瞳孔・ハイライト)をそのまま使う。`exprEyes.<表情>` = `{ white, iris: [[dx, dy, sx, sy] 画面左の目, 右の目], gaze: [左, 右, 上, 下] }`。その表情の目が出ている間(モーフの切り替えの後)だけ: 黒目を `iris` の位置・大きさに置く → 表情の白目 `white` の濃さで切り抜く → 目線の値は `gaze` の幅に縮める(まつ毛・まぶたの線が無い縁は、黒目がはみ出さない幅)→ モーフの途中は、その表情の部品と同じ場で動く。白目・まつ毛の層は `eye: true`(まばたきで、ふつうの目と同じように縮む。黒目も一緒に縮む)。目の開きが `exprBlink.at` を切ると閉じ目の絵に入れ替わり、その間は黒目も消える。目線・瞳孔の大きさ・ハイライト・奥行き・ゆれ(`irisFx`)は、ふつうの顔と同じ設定のまま効く。これらの表情の `hide` には黒目の層を書かない。`exprParts.<表情>` = `{ src: 元の 1 枚絵の層(model.json で見えなくしてある), keeps_brow, sheet: 生成の絵, fit: 位置合わせの数字 }`。`exprEyes` の無い表情(^^ のほほえみ)は今までどおり黒目を消す。`exprClosed.<元の閉じ目の層>` = `{ line, sheet, fit }`: 表情の時の閉じ目も、生成した線だけの層 `<元の層>_line` に替えた(`exprBlink` の `show` はこれ。元の閉じ目は肌の当て布と眉つきの 1 枚絵で、おでこに当て布の色が出ていた)。閉じ目の間も、眉は表情の眉の部品を出したまま。^^ のほほえみは、まつ毛の線だけの層 `smile_eyelash`(黒目は今までどおり消す)
- `exprNew`(ai4・ai4t。F48。`tools/kf_exprnew.py add` が書く): 後から足した表情(doya = ドヤ顔・cry = うるうる)の出どころ。`<表情>` = `{ sheet = 画像生成した顔の絵, fit = 下敷きへの位置合わせ(scale・shift・score = 変えていない所の線の重なり・skin_err = 肌の色の差 / 255・tears = 涙の粒の絵の合わせ) }`。作りは今ある表情と同じ(目 = 部品の層 + ふつうの黒目・モーフ、口 = 閉じ口の絵、閉じ目 = `m_eyes_closed_line`)。うるうるは `expressions.cry.iris.wobble`(黒目のゆらゆら)と、涙の粒の層 `cry_tears`
- 組み合わせの表情(`expressions.<名前>.mix` = `{ eye, brow, mouth, other: ほかの表情の名前 }`): 自分の絵は持たず、部品ごとに、ほかの表情を出す(`runtime/puppet.js` の `_exprMix`。書いていない部品は `other`)。`jito`(ジト目 + への字口。呆れ・見下ろし)= 目と眉は `half`・口は `sad2`(4 キャラ)。`setExpression('jito')` で出る
- `fluff.<層>`(ai5・ai6。F56。`tools/kf_hairsheet.py add` が `place.json` の `fluff` から書く): 髪のふわふわ(じゅん「後ろ髪がペラっぺらやなー / 髪の毛巻いてふわふわしてるのに固定されちゃってるから違和感ある」)。今までの揺れ(`springs`)は層を 1 枚の板として横にずらすだけなので、層を横に `bands` 本の束に分けて(`x` [左, 右])、束ごとに少しずつ違う動きを足す(`y` [動き始め, 毛先]・`exp` = 毛先ほど大きく): `idle { px, py, speed }` = じっとしていても束ごとに別々にゆらゆら、`follow { hz [遅い束, 速い束], zeta, gain }` = 揺れた時に束ごとに違う速さのばねで後を追う、`bounce { hz, zeta, gain, max, in }` = 毛先の縦のはずみ(入力 = 首の上下・体の前後・呼吸・かしげ)。無ければ今までどおり。`roles.backHair.glue`: ai5・ai6 は body(後ろ髪も体の左右・前後について行く。F55)
- `roles.frontLong`・`layers.<束>.hangX`(ai5・ai6。F54。`tools/kf_hairsheet.py add` が `place.json` の `roles` から書く): 体の前に垂れる髪の束の役。後ろ髪と同じ「頭について行く割合」で、体の側の親 `glue` を `body`(体の左右・前後。服と同じ)にする = 体を向けると服と一緒に動く。`tiltDrop` = 首をかしげた時、束の根元 (`hangX`, `hangY`) がかしげで上下する量 × この値だけ、垂れた所(頭について行かない分)も上下する(かしげた側は下がって長く・反対側は上がって短く見える。1 = 根元と同じ量)。じゅん「合格!」
- `drops`(ai4・ai4t。F48。`tools/kf_exprnew.py add / drops` が書く。値は道具の `DROPS`): しずく(涙の粒)のプルプル(じゅん「涙もなんかもっといい感じにプルプルしたりできる?」→ 比べ動画 `docs/qa/cubism/choice_tears.mp4` から「B ぷるん」)。`<層>` = `{ pivots = 粒ごとの [真ん中 x, y, 半径 横, 縦], anchor = 付け根(ここを止めて伸び縮み), idle = ふだんのふるえ, jiggle = 首・体・まばたきで遅れて揺れる(ばね), drip = ふくらんで落ちてまた湧く(今は入れていない。比べ動画の C) }`。1 枚の層に粒がいくつあってもよい。無ければ動かない
- `mouthParts`(ai4・ai4t。F49。`tools/kf_mouthparts.py add` が書く。手で直さない): 口を、母音ごとの 1 枚絵の入れ替え(`visemes`)でなく、部品を曲げて作る。`layers` = 部品の層(line 閉じた口の線・inner 口の中・tongue 舌・teeth 上の歯・gloss 線の下の光)、`hinge` = 付け根の高さ(閉じた口の線の真ん中)、`line { hw, curve }`・`inner { cx, hw, up, down, top, bottom }` = 線と、開いた口の縁の形、`geom.<母音>` = `[[開き, 半分の幅, 上へ, 下へ], …]`(今の口パクの絵から測った口の穴の大きさ。開き 0 は閉じた口の線)、`teeth.<母音>` = 歯を出すか。動かし方: 口の中は、閉じた口の線の形の上に 上へ・下へ 開く(0 で線に畳まれて消える)。線は上の縁に乗る。歯は上の縁に沿い、舌は下の縁に付いて縦に縮み、どちらも口の中の形で切り抜く。母音が変わる間は、前の形と次の形の間を通る(絵の入れ替えが無い)。`on: false` で今までの絵の入れ替えに戻る(今は true: じゅんが比べ動画 `docs/qa/cubism/choice_mouth_parts.mp4` から「B 部品の口」を選んだ)。表情の口: `forms.<表情>` = その表情の口の形(`tools/kf_mouthparts.py forms` が、画面に出した口から測る。線の口 = `curve`・`hw`・`cx` / 穴の口 = `hole` [半分の幅, 上へ, 下へ])。表情の重みで、閉じた口の線をその形に曲げる・穴の口に開く。forms のある表情は口の絵を出さず、その表情のまま喋れる。`formsKeep` = 絵のまま出す表情と理由(おこ = 右端のチョン)。`formsOn: false` の間は使わない(今は true: じゅんが比べ動画 `docs/qa/cubism/choice_mouth_forms.mp4` から「全部 B にする」を選んだ)
- role の `headAxis` `{ angleX, angleY, angleZ }`: その部品が頭の向きにどれだけついて行くか(省くと 1 で前と同じ)。ai4 の首は `angleX: 0.1, angleZ: 0.5`(左右に振っても首はほぼ動かさず、あごだけが首の上を横へ動く。確認の絵は `docs/qa/neck/`)。`head.turn` の時は平行移動の分だけに効く
- `springs`: 髪のばね。`hz` 揺れの速さ、`damping`、`gain` 首の動きへの反応、`maxPx` 最大の振れ、`pin` 服より下は止める、`idlePx` 自動の時のそよぎ
- `breath`(F68。じゅん「呼吸は胸が動いた方がいいんじゃない?」): 胸がふくらむ呼吸。`px` = いっぱいに吸った時(`breath` = 1。深呼吸・あくび)に肩と胸の上が持ち上がる px、`idle` = ふだんの呼吸の深さ(0〜1。弱 0.3 / 中 0.45 / 強 0.65。じゅんの選び = 強 0.65)。`chest`(数字は px に対する割合。形は `runtime/deformers.js` の `breathForm`)= `liftY` より上は丸ごと上がり、そこから絵の下の端 `bottomY` へ 0 / `widen` = 胸の高さ(`widenY` [上, 山, 下])で体の真ん中 `cx` から外へ広がる量(胴の端 `halfW` で最大・`outer` [内, 外] の外で 0 = 画面の端は動かない)/ `shoulder` = 肩の先が余分に上がる量。`head` { `px`, `lag` } = 頭の上下(頭の側の木は `breathHead` の子。胸・肩より小さく、`lag` 秒遅れて動く。首と垂れた髪は、頭の側と体の側の間をグルーでつなぐ)。腕は肩の点の動きに固いまま乗り、下ろしている時だけ点ごとに動く(胸の横の広がりで、胴との境目が開かない)。`chest` を消すと前の呼吸(`topY` より上が丸ごと `px` 上下)に戻る(`headTilt`・`neckTilt` の親も `breath` に戻す)
- `auto`: 呼吸の周期・まばたきの間隔・首のゆらぎ・目線の予定・追従のなめらかさ

## 首振り(ai4): パーツごとのデフォーマとキーフォーム

ai4 の首振り(angleX / angleY)は、Cubism と同じ考え方の「パーツごとの形」で動かす。rig.json の `"cubism": "cubism.json"` が入口(この行を消すと前の小さい視差に戻る)。

- 仕組み(`runtime/puppet.js` の `_buildKf` / `_kfPoint`): レイヤーは親のデフォーマに入り、デフォーマは親子にできる
  - `warp` = 格子(`box` `cols` `rows`)。`forms["ax,ay"]` = angleX, angleY がその値の時の、格子の点のずれ
  - `rotation` = 支点まわりの回転(`pivot`、`forms` の `angle` `dx` `dy` `scale`)
  - キーは -1 / 0 / +1。間は折れ線ではなく形を保つ 3 次(PCHIP)でつなぐので、正面を通る時に動きの角が出ない。無い斜めのキーは 2 軸の足し合わせ
  - `parts[レイヤー]` に `deformer` のほか、キーごとの濃さ `alpha` と描く順 `order`(数字か `"above:レイヤー名"`)
  - 表情・目(irisFx)・口パク・ぷくー顔は、デフォーマの前(絵の元の位置)でかかるので、そのまま横を向く。ばね(髪・紐)を振る元の動きは、実際に描く動き(キーフォーム)そのもの(c2bf366)
- 形は手でいじらず、見本 4 枚(`source/angle_refs`)から解く: `tools/kf_tool.py build`
  - 見本と正面の見本から、目の箱・鼻・口・あごの先・あごの線・髪と肌の境目を自動で拾う(`tools/kf_detect.py`。色のクラス分け)
  - 手で読んだ目印・止める点・デフォーマの並びは `models/ai4/keyforms.src.json`(これが元。`cubism.json` は作られる物)
  - `follow.ratio`(今 0.45): 頭についた髪(後ろ髪の上の方・前髪の外の線とてっぺん・頭のてっぺんの髪・顔の隠れた上の縁)が頭と一緒に動く量 = 目の動き × ratio。垂れた所は role の `head` の決まり(y 400〜498)で 0 へ薄れる。見本の後ろ髪の輪郭は向きでほとんど動かないので、大きくするほど見本の輪郭からは離れる(0 で動かない)
  - `refs.shift`: その見本だけ置く位置をずらす。上向きの見本は襟の高さをあいの襟にそろえて置く(+12px)。そろえないと、あごが襟の上に出すぎて首が長く見える
  - パーツごとの格子を最小二乗で解く(目印を通り、間はなめらか)。あごの線と髪の境目は、近い点どうしを合わせ直しながらくり返す
  - `check` = 本物のパペットで目印のずれ(px)の表と、折り返し(網の裏返り・つぶれ)の点検。`match` = 見本とあいを色のクラス分けの絵で並べる
  - 奥の横の房のように絵が細く縮む所で線が点々にならないよう、`cubism` のあるモデルは WebGL2 の時だけミップマップ+異方性フィルタで描く(LOD を -0.75 寄せて、全体を 0.6 倍くらいまで縮めて映すだけなら前と同じ元の絵のまま)
  - `tools/kf_tool.py build --symmetric`: 左右の形を「横 a と、裏返した横 b の真ん中」にそろえる(見本 2 枚は向きの大きさが違う。既定はそろえず、見本ごとに合わせる)
  - `nose.wrap`(0.6): 鼻の回り込み(鼻の横の動きのうち、目の真ん中の動きを超える分)に掛ける倍率。`mouth.chinRatio`: 下向きの閉じ口の線の高さ(口→あご ÷ 正面 = 0.67)
  - 垂れた後ろ髪: `parts` の `body: true`(頭について行かない所にもキーフォームを足す)と `follow.neckY / tipY / tip / spread`(首の高さまで頭と同じ量、毛先で 25%)
  - 首の見える長さ: `rig.json` の `body.liftY`(首より下を丸ごと上へ寄せる px)
  - 斜めのキー(±1, ±1): `tools/kf_goal.py analyze` → `fit` で、目標の動画(`source/goal_video`)の各コマから目印と向きを推定し、比を (ax, ay) の式にして「2 軸の足し合わせとの差」を `goal_keys.json` に書く。`build` がそれを顔・目・鼻・口・耳・首のデフォーマに足す(髪は足し合わせのまま。`goal.gain` 0 で前と同じ)
  - 決まりと理由のまとめは `docs/rigging_rules.md`、じゅんの指摘の台帳は `docs/findings/`
- 描き足し: `tools/kf_hidden.py`(下を向いて前髪が下がった時に空く所 = 頭のてっぺんの髪 `hair top`。Codex の image_gen で描き、前髪のすぐ下の層に入れる。正面では前髪の下に全部隠れる。描かせた時の絵と文は `source/hidden/hair_top/`)
- 表情の目の絵の外の端の髪の切れ端は `tools/kf_trim_eye_patches.py` で消してある(`import_mesh_expr.py` で作り直したら流し直す)
- 確認: `tools/kf_qa.py video / sheet / alive / numbers / shape / compare / ratios / fareye / gaps` と `tools/kf_goal.py compare / sheet / video` → `docs/qa/cubism/`(前後の動画・要所のコマ・振り子とまばたき・数字の表・首の長さと後ろ髪・顔の中の比・奥の目の隠れ・髪の間の透け・動画との比べ)。`--before <git の版>` で前の版と並べる。撮る・測るのは画面に出さないパペット(`tools/kf_cdp.py`)なので、開いている画面は変わらない

```
uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py build
uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py sheet --out docs/qa/cubism/sheet.png
```

## 道具(解析: 拾った目印・健診・OK の守り・動画の動き)

指摘ごとに足した点検(`kf_qa.py` の 16 個など)を、1 コマンドで全体を見る・戻りを見つける・拾い間違いに気づくための道具。どれも既存の道具を呼ぶだけで、モデルの設定は書き換えない。撮る・測るのは画面に出さないパペット(`kf_cdp.py`)。版は git の rev(`work` = 作業ツリー)。共通の小物は `tools/kf_lab.py`(版ごとのファイルの書き出し・点検の表の読み取りと比べ)。

```
R="uv run -q --with websockets --with pillow --with numpy --with scipy python"   # zsh では関数にするか、そのまま打つ
$R tools/kf_detectsheet.py [--rev <版>] [--model ai4]          # 見本 9 枚に、拾った目印を色分けで描いた 1 枚 → docs/qa/detect/detect_<版>.png
$R tools/kf_report.py --before <版> [--after <版>]             # 健診 → docs/qa/report/<日付>_<前>_<後>/index.md(絵・全部の数字・動いた所の要約)
$R tools/kf_golden.py check --rev <版>                          # じゅんが OK した所の数字が崩れていないか(崩れ = 終了コード 1)
$R tools/kf_golden.py record --from <版> [--only <項目>]         # 記録し直す(じゅんの OK をもらった時)。add で項目を足す
$R tools/kf_lockflow.py check|sway|spill|refs|sheet [--before <版>]   # 横の房の見えている動き(房の画素全体。止めた形 / 動かしている間 = 揺れもの込み)。向いている側の房が頭と逆なら終了コード 1
$R tools/kf_neck_jaw.py [check] [--before <版>] [--rev <版>] [--out 絵.png] [--sheet 絵.png]   # 斜め上の、あごの下と首のつなぎ目(見本 / 前 / 後 の表と絵。check = 見本との差)
uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_motion.py \
   --video <動画> --regions <四角の json> [--rev <版>] [--out docs/qa/motion/<名前>]  # 参考動画とあいの、髪の動き方の数字を並べる
uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_eyes.py video|puppet [--rev <版>]|report
   # 目標の動画とあいの目まわり(まばたき・開く時の跳ね・黒目の中の揺れ・層の視差・表情の切り替え)→ docs/qa/motion/goal_eyes.md
```

- `kf_sweep.py`(全身の見回り。F63・F64 で じゅんが実物で見つけた物を先に見つける): キャラをいろいろな姿(首の向き 9 × かしげ 3 × 目の開閉・体の向きを首に合わせた物・マウス追従の四隅を 4 秒・揺さぶりの途中 3 コマ = 69 姿。頭のてっぺんの上まで撮る)にして、4 種類を拾う。① 縁の段: 首だけを映して左右の縁を行ごとに拾い、1〜2 行で、まわりの傾きから外れて横へ跳ぶ量(0.8px から。顔に隠れている行も見る・首の付け根のぼけた縁と角は見ない)② まっすぐな切れ目: 髪の層の絵の中の「1 画素で 0 → 不透明に変わる、まっすぐな辺」(四角く消した跡・箱の端で切れた所)に印を付け、その辺が、上の層に隠れず・外側と色が違って最終の絵に出ている長さ(5px から)③ ツノ: 目より上の、髪の層を合わせた影絵の輪郭から、幅 61px より細く上へ突き出す高さ(12px から)④ 半透明の重なり: 目より手前の髪の層の半透明(濃さ 20〜200 / 255。縁の 1 画素の帯は除く)の面が、目(まつげ・白目・黒目)に重なる画素(10 画素のかたまりから)。`AI_RIG_MODEL=ai6 $R tools/kf_sweep.py --out <フォルダ>`(`--models ai4,ai4t,ai5,ai6` で続けて・`--rev <版>` でその版・`--only 1,3` で種類を絞る)。出力 = 見つけた所ごとの切り抜き(4 倍・赤い枠。種類 1 は「最終の絵 | 首だけ」)・`report.md`(姿・種類・層・座標・数字)・`report.json`。何も無ければ「見つからない 0 件」、見つけたら終了コード 1。`--quick` = 15 姿の早い版(`kf_health.py` の「見回り(quick)」)。`--selftest` = わざと壊した 4 つの版(首の縁に段 `1f7aad2`・房が頭の上へ突き抜けた版・房の上の端を四角く消した `d1b098e`・目じりに半透明 `d23df3a`)で 4 種類とも拾えるか(しきい値を変えたら必ず流す)。画面に出さないパペット(key `sweep…`・1 キャラ 1 体)で撮り、層を 1 つだけ映す・印の絵に差し替える、はそのパペットの中だけ(モデルのファイルは書き換えない)。拾わない物: 縁がぼけた平らな端(頭の上へ出れば ③ が拾う)・位置のずれが無い「折れ」だけの縁(絵師が描いた角と数字で見分けられない)・横へ出る毛
- `kf_where.py`(絵か、デフォーマか): 画面の 1 点 `--at X,Y`(960×960 の px)と姿 `--pose '{"angleX":1}'`(省くと正面)を指すと、① その点に描かれている層(上から・不透明度・色。8px 以内に縁がある層も)② 各層の元の絵の座標を逆算して、正面と指定の姿の切り抜きを並べ、縁の段(px)を比べる(正面にもある = 絵 / 姿だけ = 動かし方)③ 親のデフォーマの鎖・箱の外か・効いている設定(head の坂・glue・tiltDrop・turnSquash・lid・fluff など)④ angleX・angleY・angleZ・bodyX・bodyY を 0 → 1 にした時の、縦 6px おき 20 点の動き(2px 以上の急な変わりに ◀)を、report.md と標準出力に出す。`--rev <版>` でその版、`--layer 名前` で層を 1 枚に絞る。出力は既定で docs/qa/where/。画面に出さないパペット(key `where`)で撮り、揺れもの(ばね)は止めた形。`AI_RIG_MODEL=ai6 $R tools/kf_where.py --at 440,360 --pose '{"angleX":1,"angleZ":1,"bodyX":0.9}'`
- `kf_hairhit.py`(ひもの物理の点検。じゅん「髪と手は絶対に貫通させないように」→ 決まり: 「髪が手に運ばれない」が上・横切る手は髪の手前を通る): 仕草(あくび・考える・照れ隠し・びっくり・目をこする)× 手(右・左・両手)× 顔の向き 5 つを、画面に出さないパペットで 1/30 秒刻みに流し、手の円と長い髪の束の節の当たりを表で出す(マス = めり込み / ひもの物理が無かったら / 髪が押されて動いた量 +(手前 N)= 当たりを外した手が髪の手前を通った時の重なり)。合格 = 当たりが効いている円へのめり込み 1px 以下・ずれが `rope` の `give` の上限 + 10px 以下(引っかかり無し)・1 コマの髪の動き 40px 以下。手前を通ったマスの数と重なりの最大は別に出す(めり込みに数えない)。外れ = 終了コード 1。`$R tools/kf_hairhit.py --model ai6`(`--seeds 11,3,7` = 種を変えて続けて・`--trace yawn:r:正面` = コマごと・`--selftest` = わざと ひもの物理を止めて外れが出るか)
- `kf_layers.py [--rev 版]`(キャラは `AI_RIG_MODEL`)= 描く順番の点検。仕草の全コマで、どのレイヤーを・どの順に・何回描いたかを記録して、決まり(同じ絵を 2 回描かない・手は前腕の袖より先・手前に出した物は置き場所より後)と照らす。健康診断に入っている
- `kf_handfit.py [--rev 版] [--all]`(キャラは `AI_RIG_MODEL`)= 手のおさまりの点検。顔の前へ手を出す仕草の全コマで、手首の折れ(25 度まで)・手首が袖口の幅のどこから出るか・手首の太さ・行き先(口・目)とのずれを顔の向き 5 通りで測る。健康診断に入っている
- `kf_handcover.py build|check`(キャラは `AI_RIG_MODEL`)= 袖に手を入れた手(袖先の絵)用。`build` = 前腕の袖口を隠す布のレイヤー `hand_sleevecuff-*` を作る(前腕の袖と同じ動き・その手の時だけ出る。描く順番は 前腕の袖 → 隠す布 → 袖先の手)。`check` = 袖口が 2 つ見えないか(前腕の袖口を覆えている割合)。健康診断に入っている
- ひもの物理(髪の束・紐など「ひも状の部品」が、近づいた当たり相手の円に押されてよけ、離れたら揺れて戻る): 計算 = `runtime/rope.js`(節のつながりを位置で解く。GL なし・`tests/rope.test.mjs`)、設定 = `rig.json` の `rope`(対象のばねの並び・太さ・束の真ん中の線・当たらない高さ・当たり相手の円・押せる量の上限 `give`・押せる速さの上限 `pushMax`。意味は `rope._doc`)、読み口 = `puppet.ropeHit()`。今は ai5・ai6 の長い髪の束(`longL`・`longR`)× 手。当たり相手に触れていない間は、今までの揺れと 1px も変わらない。相手が ひもを運びそうになったら(ずれが `give` に近づく・速すぎて付いて行けない)、その円の当たりをなめらかに外して手前を通し、円が ひもから離れてから当て直す
- `kf_detectsheet.py`: 目の箱・黒目・まぶた・鼻・口・あごの先・あごの線・顔の肌の輪郭・髪の境目・髪の外の線・keyforms の目印の目標(自動 = 緑の + / 手 = 紫の ×)。あごのまわりは右下に拡大し、白い輪 = 顔の肌のいちばん低い所。拾えない点と怪しい点(あごの先がいちばん低い所から離れている = F21 の型)は赤字で一覧。`--rev` でその版の `kf_detect.py` と見本で拾う(直す前の拾い方を見る)。Chrome は使わない
- `kf_report.py`: ① 9 方向とマウス追従の角 4 つ(rig.json の `auto.follow` の式どおりの angleZ・目線)を「見本 / 前 / 後 / 差」で ② `kf_tool.py check`(目印のずれ・折り返し)・`kf_qa.py` の numbers shape ratios gaps fareye diag outline lockgap mirror cheek maxref alive・`kf_neck_art.py check` を前と後で流して 1 つの表に ③ 前 → 後で動いた数字だけを大きい順に。物差し(道具のコード)はどちらも作業ツリーの今の物、設定と見本はそれぞれの版の物。`--only cheek,diag` で絞る。1 回 1 分くらい
- `kf_golden.py`: `docs/findings/golden.json` に「どの台帳番号の・何の数字を・どの版で・どれだけの幅で守るか」を書く。測り方は 3 種類(既存の点検の表のセル / パペットの点の位置や動き / 設定ファイルの値。書き方は道具の先頭)。直しを入れる前後に `check` を流し、崩れた項目は台帳の `jun_ok` を見て、わざと変えたのか戻りなのかを決める。わざと変えてじゅんの OK をもらったら `record` し直す
- `kf_eyes.py`: video = 目標の動画の全コマから黒目・瞳孔・ハイライト・まつ毛・眉・口・ほお紅を色で拾って数字だけ書く(3〜4 分。一時フォルダ)/ puppet = あいに同じ形の刺激(自動の目線の段・自動のまばたき・全部の表情の切り替え・黒目の中の効果)を入れて同じ数字と要所のコマ / report = 2 つを同じ物差し(まばたきの 90→10→90%・開いた後の行き過ぎ → ばねの hz と ζ・頭が止まった時の平均・表情の目印の 10→90%・途中の値を通るコマ・部品のずれ)で並べる。目標は数字とグラフだけ(模様の絵も残さない)
- `kf_eyes.py pupil [--before <版>] [--rev <版>]`(F32): 首を 9 方向に向けて止めた時(キーだけ・マウス追従の角)の、瞳孔の中心 − 黒目の箱の中心(黒目の幅の %。向いている方向 +)を、見本とあいで同じ拾い方(黒目の内側のいちばん暗いかたまり)で並べる。決まり = 横・斜めで、向いている方向と反対側の目(大きく見える方)の瞳孔が 0 以上・見本との差 10% 以内(外れ = 終了コード 1)。暗いかたまりには瞳孔の横の虹彩の暗い模様がつながって入ることがあるので、瞳孔の大きさの窓(黒目の幅 × 0.2・高さ × 0.25)の中だけで重心を取り直す(F38。黒目の中を変形でずらす版と、瞳孔の層だけを動かす版で、同じ瞳孔の位置に同じ値が出るように)。設定は `rig.json` の `irisFx.lag.away`(反対側の目だけ、止まった時の首と逆向きのずれに掛ける倍率。0 = ずらさない・無ければ 1)。縦の表(F33): 瞳孔の縦の位置(黒目の高さの %。下 +)と正面からの動き。決まり = 下・右下・左下のキーで、瞳孔が正面より 4% を超えて上へ寄らない(設定 `irisFx.lag.down` = 下を向いた時の縦のずれに掛ける倍率)。`kf_lab` の点検 `pupil` として `kf_golden.py`・`kf_report.py` からも流れる
- `kf_lowerlash.py make|check [--out 絵.png] [--old <前の絵> <細かさ> <層の左の x>]`(F34): 下まつ毛(下まぶたの線と毛先)を、元の 1 枚絵(`refs.original`、無ければ `refs.front`)からパーツに起こす。`make` = 元の絵を ai4 の 4 倍で読み、目の開き(白目 + 黒目)の下の縁の帯(縁の上 1.5px 〜 下 7px)で、肌より暗い・赤茶の画素を拾って 1 本ずつの線に読む(長いかたまり = 下まぶたの線: 中心線を 2 次の曲線で・太さは真ん中の中央値・両端をとがらせる / 短いかたまり = 毛先: 根元の太さから目尻の側へとがる三角)。「横 = 目の開きの幅の中の割合・縦 = 縁からの距離」でパーツの白目の下の縁へ写し、ai4 の 8 倍の細かさ(`R`)で `layers/eyelash_lower.png` に描く(層の大きさは ai4 の座標のまま。`model.json` の w・h と絵の画素数は違ってよい = 実行時は層の大きさに貼る)。目尻の上まつ毛の尾は読まない・パーツにもう線がある所(黒目の下の縁)の手前で線をとがらせて終える・色は元の絵の線の芯の色(濃さの倍率は掛けない)。`check` = (1) 元の絵 / 層なし / パーツ の線の画素(パーツが元の絵の 0.7〜1.4 倍)(2) 見る画面のいちばん大きい時(`ZOOM` 3.86 倍)の大きさでの粗さ: かけらの数(線の本数より多い = 途切れ)・にじみ・いちばん濃い所・太さのガタガタ・層の細かさ(外れ = 終了コード 1)。新しい層は `rig.json` の `layers`(`eye: true` = まばたきで一緒に閉じる)・各表情の `hide`・`exprMorph.base`、`keyforms.src.json` と `cubism.json` の `parts`(`eyes` のデフォーマ)に足す
- `kf_irisparts.py make|check|sheet [--out 絵.png]`(F38): 黒目の絵(1 枚。最初の make で `layers/irides.orig.png` に残す)を 虹彩 `irides`・瞳孔 `irides_pupil`・ハイライト `irides_hl` の 3 層に分ける(生成 AI は使わない)。瞳孔 = 暗い縁の外側の位置を行・列ごとに読み(縁のいちばん暗い所と外の虹彩の、半分の明るさの所)、なめらかな 1 つの閉じた形に当てる(ハイライトの下に隠れた上の端は、左右の縁からつなぐ)。色 = 中の色(縁から 3px より内側に当てた、場所の 2 次式)× 縁の暗さ(縁からの距離ごとの倍率を元の絵から読む)+ 見えている所の残りの差。ai4 の 8 倍(`R`)で描く / ハイライト = 白くて縁のはっきりした点(縁の内と外の白さの差が `HL_STEP` 140 より上。それより下 = ぼけた光 = 虹彩に残す)。濃さ = (白さ − 下の色の白さ)÷(いちばん白い所 − 下の色の白さ)を 8 倍に広げ、白の量が元と同じになる高さの線を輪郭にして描く / 虹彩 = 穴を、まわりの色から内側へ延ばして埋める(黒目の中は横へ・縁の近くは縁に沿って)。`make` は 3 枚と `model.json` を書き、瞳孔の形の箱の真ん中と半分の大きさを表に出す(`rig.json` の `irisFx.pupil.centers` / `r` に写す = 瞳孔を拡大する時の真ん中)。`check` = (1) 3 層を正面で重ねた絵と元の黒目の画素差(全部の平均 3 以下・輪郭の通らない所の 99% が 16 以下) (2) 虹彩の埋めた所に、まわりの色の範囲から外れた画素(残った瞳孔・白い点)0 個、瞳孔を 6px ずらす / 0.3〜2 倍にした時に見えてくる所に残った瞳孔 0 個、穴の縁の色の段がまわりの 2 倍以下 (3) 見る画面のいちばん大きい時の縁のにじみ 0.45 以下 (4) 切り抜きの楕円(`rig.json` の `layers.<層>.clip`)が黒目の絵の中。外れ = 終了コード 1。動きの設定は `rig.json` の `_irisPartsDoc`
- `kf_hl.py video|model|report`(F46): 1 本目の見本の動画(`source/goal_video/goal.mp4`)の、ハイライトと瞳孔の動きを細かく測る(数字だけ。3〜4 分)。黒目の基準 = 濃い縁の左右の端の真ん中(横)・うすいマゼンタまで入れた面の下の端(縦)。ハイライト = 白さの重み付きの重心(まわりが黒目の色の粒だけ)・瞳孔 = 黒目をそろえた小さい絵の中で、基準の模様がいちばん合う所と倍率(= 大きさ)。`model` = 33 秒ぜんぶで「動かす元(目線・首の向き・目の開き)× 倍率」に合わせた倍率と、遅れ方(そのまま / 何コマか遅れ / ばね)・1 秒ごとの流れ。`report` = 止まっている時の関係・まばたきの後(場所と大きさ。1 回ごとのばらつきも)・首が止まった後。`KF_HL_REF=<フォルダ>` を付けると、場所を決めるための基準の絵を一時的に書き出す(見たら捨てる)
- `kf_hl2.py [動画]`(F46): 2 本目の見本(`source/goal_video2/goal2.mp4`。目のアップ)の、目の中の層ごとの動く量(黒目 1 に対して何倍か)と遅れ。数字だけ
- `kf_exprparts.py prep|gen|add|check|sheet [表情…] [--dir 置き場] [--rev 版] [--out 絵.png]`(F47): 表情の目を「分解された目」として画像生成で作り、部品ごとの層として入れる。表情の目の 1 枚絵(眉・まつ毛・白目・黒目がくっついた絵)を色で切り抜かない(じゅん「切り抜ききつくない?笑」「分解された目を画像生成するのよ」)。`prep` = 生成に渡す絵(`source/expr_parts/<キャラ>/`: 髪を消した目のアップ `tgt_`・それを 3 段に並べた下敷き `tri_`・ふつうの目の「下敷き | 分けた例」`ex_pair.png`・頼み方 `prompt.txt`)。`gen <表情…>` = Codex の無料の image_gen で 1 つずつ生成(`codex exec -s read-only`。下敷きの絵の「形を動かさずに、眉だけ / まつ毛とまぶたの線だけ / 白目だけ を 3 段に残す」頼み方。数分 / 1 表情)。`add` = 3 段を的の絵に位置合わせ(まつ毛 = 倍率と位置、白目・眉 = 位置。生成は段ごとに少し上下にずれる)して、層 `<表情>_eyebrow`・`_eyelash`・`_eyewhite`(モデルの 4 倍の細かさ)として layers・model.json・keyforms.src.json・cubism.json・rig.json に入れる。小さい島と、まつ毛に混ざった前髪の色は消す。黒目は生成しない(ふつうの顔の黒目 3 層を使う。置き場所は元の 1 枚絵の黒目に重ねて測る)。元の 1 枚絵の層は消さずに見えなくする(`kf_expr.py` が測る時の手本)。`check` = 位置合わせの重なり・元の絵の目の開いている所を白目が覆う割合・白目に残った青・まつ毛に残った髪の色・小さい島(外れ = 終了コード 1)。`sheet` = 元の絵 / 今のパペット / 部品 を並べた絵(じゅんに部品を見せる)。ai4t は `--dir source/expr_parts/ai4` で同じ生成の絵から入れる。表情の目のほかに、同じやり方で 2 種類: (a) 黒目の無い目の絵(^^ の笑い目)→ まつ毛の線だけの層 `<表情>_eyelash`、(b) 表情の時の閉じ目の絵(名前 = 元の閉じ目の層。例 `closed_surprised`・`m_eyes_closed`)→ 線だけの層 `<元の層>_line`(`rig.json` の `exprClosed`。`exprBlink` の `show` をこれに替える。眉・肌の当て布を持たせず、眉は表情の眉の部品を出したまま)。`prep` は、まだ 1 枚絵のままの物を全部出す(入れた後の物を作り直す時は、名前と `--rev <1 枚絵が出る版>`)
- `kf_exprnew.py prep|gen|tears|add <表情…> [--dir 置き場]`(F48): まだ無い表情を足す(じゅん「まだない他の表情は?」→ ドヤ顔・うるうる)。ふつうの顔(髪なし)を下敷きに、画像生成(Codex の無料の image_gen)でその表情の顔の絵を 1 枚作り(`prep` → `gen`。目・眉・口だけ変える)、下敷きに位置合わせして、目と眉の 1 枚絵 `m_eyes_<表情>`・眉の線 `m_brow_<表情>`(測る手本。画面に出さない)・口の線 `m_mouth_<表情>`(その表情の閉じ口。喋る間は消える)を層にする(`add`。rig.json の expressions・exprBlink・visemes.closedOnly・exprNew も書く)。涙の粒のある表情は `tears` で「涙だけ消した顔」(目の手本)と「涙の粒だけの透明な絵」(層 `<表情>_tears`)を生成する(色で切り抜かない)。表情の中身(頼み方・ラベル)は道具の `NEW`。続き = `kf_expr.py apply --only <表情,…>` → `morph --write --only <表情,…>`(足した表情だけ書く。今ある表情の値・場・exprMorph.base は動かさない)→ `kf_exprparts.py prep → gen → add → check → sheet`。別のキャラへ同じ絵で入れる時は `AI_RIG_MODEL=<キャラ>` と `--dir`
- `kf_mouthparts.py prep|gen|parts|sheet|add [--dir 置き場] [--out 絵.png]`(F49): 口を「分解された口」として画像生成で作り、部品の層にする(じゅん「口のデフォーマはまだだっけ?」→「やる」)。開いた口(あ)と閉じた口のアップを 2 × 2 に並べた下敷きから、「口の中 / 上の歯 / 舌 / 閉じた口の線」の 4 つを生成(`prep` → `gen`。色で切り抜かない)→ 的の絵に位置合わせ(`parts`)→ `sheet --out <絵>` をじゅんに見せる → `add` で層 `mouth_line`・`mouth_inner`・`mouth_tongue`・`mouth_teeth`・`mouth_gloss` と、動かし方の数字(rig.json の `mouthParts`: 閉じた口の線の形・開いた口の縁の形・母音ごとの口の穴の大きさ = 今の口パクの絵を撮って測る)を書く。入れた直後は `mouthParts.on: false`(今までの絵の入れ替えのまま)。じゅんが比べて良いと言ってから true にする
- `kf_tool.py diagv`・keyforms.src.json の `diag.vertical`・`diag.verticalKeep`(F51): **不採用**(じゅん「顔も前の方がいいわ笑」2026-11-23)。斜めのキーの縦の動きだけを 2 軸の足し合わせへ寄せる(斜め下で頭が縦に伸びるのを消す)。どのキャラの設定にも書いていない = 効いていない。道具に残してあるだけ
- `kf_hairsheet.py cut|ref|fit <名前> [--out 絵.png] [--grid]`(F50): 髪のパーツ分解の絵(1 枚に部品が並んだ絵。背景は透明)から部品を切り出して、キャラの頭に組み立てる(じゅん「ちょっと大きさとか違うかもしれんけど違和感ないように作ってみて」)。置き場 = `source/hair_sheet/<名前>/`(`sheet.png` = パーツの絵・`full.png` = 完成の見本・`sheet.json` = 切り出す範囲・`place.json` = 部品ごとの 倍率・基準の点・位置・回す角度・重ねる順)。`cut` = 絵の透明度のまま切り出す(まわりの薄い光は落とす。凡例の板に隠れた所は反対側の裏返し)、`ref` = 見本を両目の位置でキャラの顔に重ねる、`fit` = 髪を消したキャラに部品を組んだ止まった絵(見本と並べる。じゅんに見せる絵)、`measure` = 見本の見えている髪(毛の線のある所で拾う)と組んだ髪を数字で比べる(重なり・てっぺん・高さごとの左右の端)、`add` = 置き方のまま、部品を層としてキャラに入れる(`AI_RIG_MODEL=<新しいキャラ>`。`place.json` の `rig`・`hide`・`springs`)。**部品を作り直す**(じゅん「ぜんぜんあかんな / パーツ作り直してもいいよ」。パーツの絵が見本と別に描かれた絵で、大きさ合わせでは見本の形にならない時): `gen` = 見本(顔に重ねた絵)を下敷きに、髪の層を 1 つずつ画像生成で作る(見本と同じ位置・大きさ・形で、隠れた所は描き足す)→ `autoplace` = 切り出して、見本に重なる 倍率と位置 を探して `place.json` に書く(前髪・編み込み = 線の形の一致、リボン = 色の箱、後ろ髪・前に垂れる束 = 見本の髪との重なり。`--with opencv-python-headless` も)→ `fit`。置き場 `source/hair_sheet/jun6b/`。置き方の調整: `s` 倍率・`sy` 縦だけ伸ばす・`taper` 横の幅を高さで変える・`rot` 回す・`calm` 巻き(うねり)を弱める。**ai5 = ai4 の髪を、じゅんの髪パーツ 6 層に入れ替えたキャラ**(`models/ai5`。画面の衣装の切り替え「ウェーブ髪」)。**ai6 = 毛先だけ巻いた髪**(`models/ai6`。「毛先カール」。ai5 の後ろ髪と前に垂れる束だけ、じゅんが選んだ見本 案 2a から作り直した。`source/hair_sheet/tips2a/`。F53)。髪の別の版を作る流れ: 見本を画像生成で数案 → じゅんが選ぶ → `gen --parts <変わる層>` → `autoplace`(生成が下敷きと同じ場所に描いた層は `sheet.json` の `identity`)→ `fit` を見せる → `add`
- 目の奥行きとゆれ(F46。`rig.json` の `irisFx.depth`・`irisFx.sway`・`irisFx.hl.follow`・`irisFx.hl.centers`。意味は `rig.json` の `_irisDepthDoc`・`_irisSwayDoc`): 奥行き = 手前の層ほど大きく動かす(ハイライトは目線で黒目の 1.46 倍・首を向けた方へ・まぶたの開きについて上下)。ゆれ = Live2D の「ゆれる瞳」の作り(目の開閉を入力にした 2 段の振り子。ゆれ 1 = 縦・ゆれ 2 = 横の伸び縮み)を、まつげ・瞳孔・虹彩・ハイライトの組ごとに持つ。まつげは目じりを大きく・ハイライトは大きさが変わる。どれも設定が無ければ動かない
- `kf_arms.py register|cut|shape|refs|rest|seams|frames`(F39。`--with opencv-python-headless` も要る): 腕と手。切り方・関節・見本は `models/ai4/arms.src.json`(絵から測って書く。左右別々)。`register` = 生成した絵(腕を抜いた胴・下へ描き足した絵・角度ごとの見本 `refs`)を画面の座標に写す行列を、下ろした姿の絵と特徴点で合わせて求める / `cut [--debug 絵]` = 部品の絵を書く(袖 = 今の絵 `layers/topwear.pre_arms.png` から付け根の線で切る。袖口と下ろした手 = 描き足した絵。開いた手・ピース = 手の一覧を前腕の向きに回して手首に置く。肩と肘は「線 + 円」で重ねる。胴 = 袖を抜いて、隠れる肩を腕なしの胴の絵で埋める)+ `model.json` のレイヤー・`rig.json` の `arms` と `layers` / `shape` = 見本から、肩の角度ごとの袖の形(腕の軸に直角な 下の縁・上の縁)と脇の布(胴の横の線が外へ出る量)を測って `rig.json` の `arms.<側>.shape`・`web` に書く。見本の無い側は反対側から写す / `refs [--out 絵]` = 見本と、同じ角度にした今の腕を比べる(服の輪郭の重なり・輪郭のずれ・足りない所 / 余る所・脇の位置・腕の太さ・腕の長さ) / `rest` = 腕を下ろした姿が、腕を付ける前の版(`BASE`)と同じ絵か(つなぎ目の円と描き足した所は別に数える。合格: 平均 1 以下・99% が 8 以下・8 より大きい点 200 個以下) / `seams [--selftest] [--only 層…]` = 肩 −30〜170°・肘 0〜160°(前腕の縮みあり・呼吸・首振りも)で、つなぎ目の太さ(2 つの部品の奥の点が、何 px 細らせるまでつながっているか。60px 以上)とひび(100 点以下)。その関節の 2 つの部品だけを描いて測る。`--selftest` = 部品を 1 つ消して外れが出ることを確かめる / `frames` = 身振りを 1/60 秒きざみで進め、手が画面の左右・上の端から出ていないか(全部のコマ)・目と口に重なっていないか(コマの絵を `docs/findings/evidence/` に置く)。外れ = 終了コード 1。動かす側は `runtime/arms.js`(関節 `armPoint`・袖の形 `shapeWarp`・脇の布 `webShift`)・`runtime/gestures.js`(身振りの型と出す係)。テストは `node --test tests/*.mjs`。設定の説明は `rig.json` の `_armsDoc`・`_armShapeDoc`・`_gesturesDoc`
- `kf_arms.py deform [--rev <版>] [--side r,l] [--no-acts] [--debug <フォルダ>]`(F39 じゅんの赤丸「結局俺が気になるのはデフォーマ」): 腕を曲げた時の絵の崩れを数字で出す。肩 45〜150 度(肘 0)で、袖と胴だけを描いて ① 脇の段(脇のすき間の、角のまわり 45px が「へこみの無い形」から外れる px。6px まで。直す前 5〜10)② 袖の上の縁の波(なめらかな線からのずれ。1.2px まで)③ 切れ込み(目安)④ 上腕側の袖の網の裏返りの数(60 まで)、前腕の縁取りの絵の外の縁の階段の割合(0.4 まで。直す前 0.80)、手の仕草(目をこする・あくび)を 1/30 秒きざみで流した時の袖の網の裏返りの数(230 まで = 今より悪くなったら外れ。肘の内側の折れ重なりはまだ直していない)。外れ = 終了コード 1。`--debug` = 測った所の絵
- `AI_RIG_MODEL=ai6 … python tools/kf_elbowlook.py [--only shadow,soft,crease]`(`--with pillow --with numpy --with scipy --with opencv-python-headless`。試作。じゅん「腕の切れ目はもっといい感じにできないの?」2026-11-27): 肘で前腕が上腕に重なる所の見せ方 3 案の絵を作る。`rig.json` の `armFx.elbowLook`(名前の並び。無ければ前の絵のまま)で切り替える: `["shadow"]` = 案 1 前腕の袖の影を上腕と胴にだけ落とす(ステンシル。`arm.onto`)/ `["soft"]` = 案 2 肘を横切る縁取りの線を消し、当て布を布の陰影を残した絵と弧の端に / `["soft", "crease"]` = 案 3 肘の内側から出るしわの線。足せる(3 つ全部も可)。足したレイヤーは並びの最後に置き、描く場所は `arm.before` / `arm.after` で決める(並びの途中に入れると golden の「何番目のレイヤー」がずれる)。まだ じゅん の選びは出ていない
- `kf_arms.py shapefine`(F39): 肩の下敷きの角(円と袖の内側の縁の間)を埋め、下ろした袖の縁を 4px おきに測って `arms.<側>.shape.rest.fine` に書く(脇の下の段の直し。`shape` の後は自動で流れる。`cut` を流し直したら、これと `rim` も流す)。`kf_arms.py rim` = 前腕の縁取りの絵だけを作り直す(縁が階段にならない作り)。肩の回し方の設定は `arms.<側>.blend.fan`(説明は `rig.json` の `_armsDoc`)
- `kf_arms.py hand --name <名> --art <絵> --side r|l --after <レイヤー> --height <px> [--cell x0 y0 x1 y1]`(F66): 手の絵を 1 枚だけレイヤーに足す(`cut` を流し直さない。顔の前で使う手 = 口を隠す手・人差し指・握った手)。新しいレイヤーは並びの最後に足す(途中に入れると golden の番号がずれる)
- `node tools/kf_armpose.mjs <キャラ> <r|l> <手首 x> <手首 y> [肘 x 肘 y] [--out]`(F66): 手首の行き先から、腕の姿(肩・肘・lift・shortEnd)を総当たりで出す。顔の前へ手を持っていく仕草(`rig.json` の `armFx.poses`)の角度はこれで決める。設定の説明は `rig.json` の `armFx._doc`
- 3D の手(F39。じゅん「3D の手で作る」2026-11-27。`rig.json` の `hand3d`・`runtime/hand3d.js`・`source/hands3d/`): 今までの手は「決まった向きの 2D の絵」で、手のひらの向きを変えられなかった(拍手・ほっぺに手が作れない)。Blender で作った 3D の手(`build_hand.py`。3D 生成 AI は使わない)を、**ブラウザでは動かさず**、前もって「向き × 指の形」の絵の束(アトラス)に描いておき、実行時は今の向きに近い 1 枚を選んで、手の絵と同じ場所に描く。
  - 作る: `blender -b --factory-startup --python source/hands3d/render_atlas.py`(形と向きの一覧は `source/hands3d/atlas_shapes.json`。指の形 4 つ × 向き 60 枚 = 240 枚・70 秒。塗りは A = くっきり 2 段)→ `uv run -q --with pillow --with numpy python source/hands3d/pack_atlas.py --model ai6 --check`(半分に縮めて形ごとに 1 枚へ詰める → `models/ai6/hand3d/<形>.png` と `hand3d.json`。`--check` = 今の開いた手の絵と、大きさ・線の太さ・色・重なりを比べる → `docs/qa/hand3d/atlas_measure.json`・`atlas_compare.png`)
  - 動かす値: `armR_h3d` / `armL_h3d` = 0 今までの 2D の手・n = `hand3d.shapes` の n 番目の指の形(open 開いた手・flat 指をそろえた手・relax 力を抜いた手・fist 握った手)。`armR_palm` / `armL_palm` = 手のひらの向き(0 = 手のひら正面・±0.5 = 真横・±1 = 手の甲。+ = 親指の側がこちらへ来る回り方・− = 小指の側がこちらへ来る回り方 = 指先を上にして手のひらを向かい合わせる向き。±2 まで入る = 手の甲の側を通って回せる)。左手は右手の絵の裏返し(同じ値で左右対称)。画面の中の回転(手首の曲げ)は今までどおり `armR_wrist`
  - 描く順番・袖口への入りは、手の絵と同じ(レイヤー `hand3d-r` / `hand3d-l` を実行時に並びの最後へ足す。`arm { seg: 'hand' }` = 袖より先に描く・`armR_front` で手前へ)。`hand3d` が無いキャラ(ai4・ai4t・ai5)は今のまま
  - 向きの絵は 7.5 度おき(真横の前後 ±22 度は 3.75 度おき)。となりの絵を重ねて混ぜる(`hand3d.blend`)と、速く回す時に指が二重に見えたので、ai6 は混ぜない(近い 1 枚)
  - 拍手: `python3 source/hands3d/make_clap.py --model ai6` が `gestures.clap` を書く(画面の R キー・`puppet.gesture('clap')`)。前腕を「Λ」に胸の前へ(袖は交差させない)・上げ下げの途中は握った手・胸の前で指をそろえた手を向かい合わせて打つ。合わせる向きは真横(−0.5)ではなく、手のひらが少し見える斜め(−0.35)。真横で合わせると手が細い棒に見えた(じゅん「なんでこんな細くなるの?」)
  - 手の厚み: 真横で手のひらが 35〜38px(手のひらの幅 122px の 29〜31%。`build_hand.py` の `THICK`。前は 20px = 16%)。指は細いまま
  - 拍手は見本に数字で寄せてある(じゅん「見本はあるの?」→ 選び「案1+案2 で拍手」。見本 = `source/arm_sheet/clap1/codex_img_1.png` 開いた所・`codex_img_0.png` 合わせた所、読んだ点 = `points.json`)。`source/hands3d/clap_measure.py [--rev 版:見出し …] --out 表.md --sheet 絵.png` = 顔の幅を物差しに、手の大きさ・位置・両手のすき間・袖口・前腕の長さと向き・肘を、見本とあいで同じ式で測って並べる(絵 = 顔の大きさをそろえた 見本 / 前 / 後)。見本は、前腕がこちら向きに倒れてほぼ真横(真上から 63〜71 度)・手は袖口のすぐ上でほぼ真上 = 手首 61 度
  - 手首の袖口 `hand_wristcuff-r` / `-l`(`source/hands3d/make_wristcuff.py`): 前腕の袖の袖口(リブ)を切り出した帯を、手と一緒に手首で回す。3D の手で手首を曲げている間だけ出る(`arm.wristFade`)= 手が袖口の横から出て見えない。手首 0 の姿では前腕の袖とぴったり重なる
  - `armR_hsize` / `armL_hsize` = 3D の手の大きさに足す割合(拍手は 0.1 = 見本の手の高さに合わせた)。型の `vowel` + `mouthOpen` のキーで口を開ける(拍手 = 口を開けた笑顔)。`armR_wrist` の下限は −90
  - 拍手の袖(じゅんの選び「手前へ伸びる袖の絵に差し替え」。正面の袖を横に倒すと板に見えた): `source/hands3d/make_clapsleeve.py` が、見本の案 1 の前腕の袖(リブの袖口込み)を切り出してレイヤー `sleeve_clapback-*`(袖口の奥。手より先に描く)と `sleeve_clap-*`(袖口の手前の縁。手の後に描く)にする。切る形・縁の線は `source/arm_sheet/clap1/points.json` の `sleeve`。seg `'patch'`(`runtime/arms.js`)= 肘と手首の 2 点に付いて行き、前腕の見えている長さに合わせて伸び縮みする。`armR_sleeve` / `armL_sleeve`(0〜1)で今の前腕の袖と入れ替わる(0 → 0.5 で重ねて出し、0.5 → 1 で今の袖を消す)。`make_clap.py` の SHUT(合わせた所)を変えたら `make_clapsleeve.py` を流し直す
  - 拍手の打ち方は小さく(じゅん「毎回左右にそんな離れさせないでいいよ こじんまりした拍手みたいな感じで」): 合わせた所 = 案 1。開く時は両手のすき間が顔の幅の 0.11 ほど(手首を傾ける + 前腕を 6% 縮める)。案 2 の大きな開きは使っていない
  - ほっぺに手 3 つ(じゅんの選び: 見本 3 案とも。`source/arm_sheet/cheek1/`): `python3 source/hands3d/make_cheek.py --model ai6` が `gestures.cheekPalm`(手のひらをほっぺに・首を手の方へ)・`cheekFinger`(曲げた人差し指をほっぺに)・`cheekBoth`(両手で包む・表情 doki = 目を開けて頬を赤く)を書く。**当てた姿は見本から分けた腕の絵**(手 + 素肌の前腕 + ずり下がった袖の 1 枚。`source/arm_sheet/cheek1/arm_<身振り>.png` = Codex 無料の分解生成・頼んだ文 `arm_prompt_<身振り>.txt`)を `uv run -q --with pillow --with numpy --with scipy python source/hands3d/make_cheeksleeve.py --model ai6` がレイヤー `sleeve_<身振り>-r/-l`(seg patch・swapId・hideUpper)にする。上げ下げの途中は 3D の手(上げ始めの 1 コマで 2D → 3D、腕がほぼ着いた所で腕の絵に 1 コマで差し替え。その間は `armR_h3d 0`・`armR_cover 9`)。型の `noSpring` = 腕のばねをかけない(ばねの遅れで差し替えた絵が回って両手が X に重なった)。角度は `source/hands3d/arm_solve.mjs`、上げ下げの通り道の数字(手首が体の真ん中を越えないか・前腕の長さ)は `node source/hands3d/cheek_path.mjs`。make_cheek.py の POSE / SHIFT を変えたら make_cheeksleeve.py も流し直す。数字の比べ = `source/hands3d/cheek_measure.py`(→ `docs/qa/hand3d/cheek_table.md`。重なり px = 手が顔の肌に重なる画素)
  - 出し方: `puppet.playAct('cheekPalm')`(身振りの型にしか無い名前は、`playAct` が身振りとして出す。拍手 `clap` も同じ)。4 つ目に `{ hold: true }` = `releaseAct()` まで手を当てたまま(`holdAct(名前)` でも同じ)。型の `expr` = その間の表情・`loop` = 当てたままの区間
  - 道具(`kf_cdp.py` の画面に出さないパペット)も 3D の手を読む(`loadHand3d`)。テスト `tests/hand3d.test.mjs`
- `kf_tool.py tree`(F29): デフォーマの親子の点検。頭について行く部品(rig.json の役の head が 0 でない部品)のデフォーマが、顔と同じ根(頭の回転 headRoll → 頭の曲面 head)の下にあるかを表で出す(外れ = 終了コード 1。わざと外す物は `keyforms.src.json` の `treeAllow` に理由)。後ろ髪は head の子で、止める点の `field: "wrap"` = 外の輪郭は見本どおり・中へ入るほど頭と一緒に回り込む(`follow.wrap`)。`grid` / `rim` = 止める点を格子と輪郭の上に自動で置く
- `kf_wear_extend.py`(F35): 服の絵を下へ延ばす(`extend [--to <y>]` / `check`)。下の端の行を、模様の線・布の縁の傾きを列ごとに測って、その傾きのまま延ばす(生成 AI は使わない)。元の絵は `topwear.orig.png`。姿ごとの点検は `kf_qa.py hem`
- `kf_lockflow.py`(F30): 横の房(もみあげ)の「見えている動き」を、目印数点でなく房の絵の画素全体で測る(`R` は上の呼び方)。`check [--before <版>] [--all]` = 止めた形: 房の画素(3px おき)をパペットの式で写し、高さ(目・耳・あご・毛先 5 段)× 部分(外の縁・中の筋・内の縁)ごとに、横に振った時の動き(同じ縦の向きの「横 0」から。頭と同じ向き +)のいちばん逆の画素と真ん中の画素。0 → 0.5・0.5 → 1 の刻みも。`sway [--before <版>] [--spring '<json>']` = 動かしている間(揺れもの・かしげ込み): マウス追従で 正面 → 右・左 → 右・上 → 右上・下 → 右下(と左)へ振った 3 秒の、前髪のメッシュの頂点の動きから、逆の最大 px・振れ幅・止まった所・遅れ・止まるまで(`--spring` = 揺れものの設定を実行時にだけ変えて比べる)。どちらも、向いている側の房(耳の高さ 〜 毛先)に頭と逆の所があれば終了コード 1(止めた形 −0.5px・動かしている間 −1px まで)。`spill` = 房が後ろ髪・顔・体の絵の外へはみ出す画素。`refs` = 見本(正面 → 右・右上・右下)とあいの絵を同じ物差し(23px の窓の照合)で読む。`sheet --before <版> --out 絵.png [--video 動画.mp4]` = 向いている側の房のアップ(止めた形 + 振り始めて 0.13 秒後。水色の線 = 振り始める前の毛先)と、マウス追従で左右に振る動画(左 = 前・右 = 後)。`kf_lab` の点検 `lockflow`・`locksway` として `kf_golden.py`・`kf_report.py --only` からも流れる。**止めた形だけ測っても、動かした時の「逆」は拾えない**(F30: 止めた形は全部 + なのに、揺れものの入力に頭の動きを混ぜていたので、振り始めに毛先が頭と逆へ 8〜10px 蹴られていた)
- `kf_tipfade.py`(F36): 頭のてっぺんの髪(前髪の下に隠れる前提の絵)の下の端を、切りっぱなしでなく、なだらかに消す(`fade [--fade 26]` / `check`)。元の絵は `hair_top.orig.png`
- `kf_color.py`(F37): 色の調整(`rig.json` の `color.<組>`。絵は書き換えず、その組のレイヤーを描く時にだけシェーダーでかける。`puppet.setColor(組, 段の名前 / 値 / null)`。`use` が null なら元の絵のまま)を測る・並べる。`table` = 今 / 各段 の、その組の見えている画素の明るさ・彩度・色相・影(10%)と明るい所(90%)の差・線の濃さ・照り・白飛び / `sheet --out 絵.png [--face]` = 横に並べた 1 枚 / `video --out 動画.mp4` = 左右に振る / `same --before <版>` = 調整なしの絵が前の版と画素で同じか(違い = 終了コード 1)。段の値: `lighten` = `to` の色(既定 白)へ寄せる割合・`sat` = 彩度の倍率・`shadowLift` = 明るさ `pivot` より暗い所を `pivot` へ寄せる割合(色の比は保つ)・`line` = 線(明るさ `lineAt[0]` より暗い画素)にかける割合
- `kf_backhair_swap.py`(F29): 後ろ髪の絵を、単体で描いた絵(`source/backhair_jun/back_hair_jun.png` = じゅんがくれた絵)に差し替える。`fit` = 前の後ろ髪の絵の頭の所(頭のてっぺん 〜 首の高さ)の輪郭との重なりがいちばん大きい倍率と位置に置き(左右の真ん中は頭の真ん中)、切り抜きの残りを捨てて `layers/back_hair.png` と `model.json` を書く。差し替え前は `back_hair.before_swap.png`
- `kf_midhair.py`(F22): **不採用(2026-11-21。じゅん「中間全然あかんなw」「動かした時が変」「ほぼ全く一緒の後ろ髪やんけw」「いらんな」。道具と source/midhair は残すが使っていない)**。中身: もみあげ(横の房)と後ろ髪の中間を、髪の毛(筋)で埋める(`prep <フォルダ>` = 描いてもらう元の絵とプロンプト / `apply` / `check`)。見える所のマスク(25 向き)で範囲を測り、後ろ髪の絵をまるごと「内側も筋のある髪」に描き直してもらった絵(`source/midhair/back_hair_strands.png`。Codex の image_gen = スキル codex-image)から範囲の中だけ合成する。色は隣の明るい髪からスポイト。`check` = 筋の量(明るさの細かい変化・線の割合・のっぺりの升)・境目の差と色の差・線のつながり・正面で見えている画素の変化。設定は `keyforms.src.json` の `midHair`(`shadow` あり = 案 B: 首の横の正面で見えている影ごと / 無し = 案 A: 正面の差 0)。じゅんが案 B を選んだので、後ろ髪の絵にかけてある(2026-11-21。正面は首の横の影だけ変わる = 選んだ時だけの例外。合格の言葉はまだ)。`--opt` で設定を上書きして試す・`apply --out` で別の場所へ書く
- `kf_backhair_art.py`(F22): **不採用(2026-11-21。道具は残すが、後ろ髪の絵にはかけていない = layers/back_hair.png は元の絵 back_hair.orig.png と同じ。じゅん「だから一旦かげを修正した所は元に戻してもいいかも　おかしいし」。影を色で塗るやり方は、筋の無いもやに見える)**。中身: 首を振ると見えてくる、隠れていた後ろ髪の影を塗り直す(`measure` / `apply` / `check`)。塗るのは顔の横の帯だけ・色は隣の見えている髪からスポイト・筋の濃淡は残して底上げ・範囲は前の層の輪郭で切らない。`check` が塗りの上手さ(境目の差・段差・筋の残り・色の差・線の続き・正面の見た目の差)を数字で出す。設定は `keyforms.src.json` の `backHairArt`、元の絵は `layers/back_hair.orig.png`。首の絵は同じ考え方で `kf_neck_art.py`
- `kf_neck_jaw.py`(F07): 斜め上(右上・左上)の、あごの下と首のつなぎ目を、見本とあいで同じ物差しで測る(あごの線に沿って: つなぎ目の幅・あごの先から首の前の縁までのすき間・首の後ろの縁の上がり・耳たぶまでの距離・首の縁の見える長さ・あごの先 → 襟・影の三角、行ごとの縁の輪郭 = 後ろの縁と前の縁の位置・幅・上の端が何 px 外へ開くか)。`--before <版> [--rev <版>] --out 絵.png` = 測った所を描いた 見本 / 前 / 後、`--sheet 絵.png` = 右上・左上・上・右・追従の角の 3 段、`--graph 絵.png` = 縁の輪郭のグラフ(高さ × 位置。見本・前・後を重ねる)、`check` = 見本から許す幅の中か(外れ = 終了コード 1)。`--poses side` = 横向き(右・左)で同じ事(既定は斜め上)。あごの先の真下の行で測る `kf_neck_compare.py` の首の幅は、あごの先が首の外に出る斜めでは、つなぎ目を測れない
- `kf_motion.py`: 四角(0 コマ目の座標)ごとに点を追い、頭に対する 比・遅れ(秒)・行き過ぎ・止まった後の揺れ残り(秒)・かしげ(度)を出す。あいのパペットにも同じ振り方(頭の振れ ÷ 目と目の間 をそろえた往復 → 止める)をさせて同じ数字を出し、`pairs` の組で並べる。他の人のモデルの動画は数字だけ(コマの絵は保存しない)。四角の例: `docs/qa/motion/x_pink_twintail_regions.json`
- `kf_refmotion.py track|blob|auto|selftest`: 動きの参考動画(じゅんが「この動きがいい」と送ってくれた、他人のモデルの目のアップなど)を測る。落ち着いた姿(既定 = 最後のコマ)を基準に、名前ごとの 量(倍率か px。`--scale` であいの px)・元へ戻るまでの秒(ずれが頂点の 10% 以下)・跳ね返りの有無 → ばねの目安(なし = zeta 1・hz ≒ 0.75 ÷ 秒。目安)を `report.md` に出す。`track --box 名前=x0,y0,x1,y1` = 箱の中身を型に位置を追う / `blob --hsv 名前=h0,h1,s0,v0[,s1,v1] [--within 子=親[:上]] [--near …] [--norm 子]` = 色で拾った塊の幅・高さ・中心・広さ / `auto` = 目のアップとして虹彩・瞳孔・上の光・上まつげを自動で拾う(拾えない物は「拾えない」と書く。まつげの端が髪につながる絵は `track` に箱を渡す) / `selftest` = 合成の動画で、入れた値と 15% 以内か。`--from 秒` = 目が開いた後から見る(auto は自動)。他の人の動画は数字だけ(確認用の絵は一時フォルダ。`--out` がリポジトリの中でも絵は書かない)。`uv run -q --with opencv-python-headless --with numpy --with pillow python tools/kf_refmotion.py auto <動画>`

### キャラを選ぶ(道具をほかのキャラで使う)

道具は既定で あい(`models/ai4`)を見る。ほかのキャラは、コマンドの前に `AI_RIG_MODEL=<models の下の名前>` を付ける(`tools/kf_model.py`)。`--model` の引数がある道具は、それでもよい。

```
AI_RIG_MODEL=<キャラ> uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py build
```

- 見本から目印を拾う色分け(髪・瞳・肌など)と位置は、`models/<キャラ>/keyforms.src.json` の `detect` の欄に書く(書き方と既定値は `tools/kf_detect.py` の先頭。欄が無ければ、あいの値)
- 斜めの見本(`refs.diag`)があれば、動画の解析(`goal_keys.json`)が無くても斜めのキーを解く
- 顔の真ん中・首の支点・絵の大きさは `rig.json`(`head.center`・`head.pivot`)と `model.json`(`canvas`)から読む
- まだ、あいの数字のまま残っている所: 測る道具の位置の数字(`docs/handover/2026-11-21_qa-coordinates.md`)

### じゅんが見る画面を更新する

```
uv run -q --with websockets python tools/view.py <版>     # 見る専用の作業ツリー(8793)をその版に合わせて、開いているタブを更新する(新しいタブは増やさない)
uv run -q --with websockets python tools/view.py --tabs   # 開いているタブの一覧
```

### デフォーマの親子の木(頭まわり + 体まわりで 1 本)
- 計算は `runtime/deformers.js`(依存なし。`tests/deformers.test.mjs`)。決まりは公式マニュアル「親子関係の仕組み」「親子関係の組み合わせ」どおり:
  ワープ + ワープ / アートメッシュ = 子は親の形に合わせて変形する・回転 + ワープ = 回りながら形も変わる・回転 + 回転 = 関節がつながる・**ワープ + 回転 = 子は変形されず、移動と回転だけ**
- デフォーマごとに、キーを決めるパラメータを持つ(`params: [横, 縦]`。省くと首の向き `angleX`・`angleY`)。`linear: true` = 値に比例して動く(呼吸・体の傾き)
- 頭まわりの木 = `cubism.json` の `deformers`(道具 `kf_tool.py build`)。体まわりの木 = `rig.json` の `deformers`:
  `bodySway`(体の傾き bodyZ)→ { `breathHead`(呼吸での頭の上下。F68)→ `headTilt`・`neckTilt` → 頭・首 / `breath`(呼吸 = 胸のふくらみ)→ 体 }。前の形(F68 より前。腕の無い古いキャラ)は `bodySway` → `breath`(呼吸)→ { `bodyFollow`(首振りにつられる分 angleX)→ `body`(体の左右 bodyX・前後 bodyY = `body.json`)→ 服・紐 / `headTilt`(かしげ angleZ。回転)→ 頭まわりの木 / `neckTilt`(首のかしげ。半分)→ 首 }
- 頭まわりの木の根は `deformers._parents` { 子: 親 } でつなぐ。体の傾き・呼吸の下の頭は、公式どおり「移動と回転だけ」(顔は変形しない)。垂れた髪(`hangY` より下)は、かしげで回さない(`hang`)
- 足すキー(`deformers._plus` { デフォーマ: ワープ }): 1 つのデフォーマに、別のパラメータのキーを足す(同じ点で読んで足す。順にかける親子ではない)。首 `neck` = 首振りのキー + 体の左右・前後のキー `neckLean`(付け根の高さより下は体の格子と同じだけ・あごの下より上は動かない・その間はまっすぐ配る。`range` = [あごの下, 付け根])
- 揺れもの(髪・紐)を振る入力は、木とは別の決まり(物理演算)。紐は、頭の動き(`drive`)と体の動き(`bodyDrive` = 倍率)を混ぜる
- グルー: 頭について行く割合(`roles.<役>.head`)が坂の部品(首・後ろ髪)は、頭の側の鎖と、体の側の親(`roles.<役>.glue`)からの鎖の間を、その割合でつなぐ
- 体の左右・前後 `body` は「首の軸のまわりに体の表面が回る」形(首のまわりで奥行きが急に変わる)なので、頭はその子にしない
- アートメッシュの親は、頭まわり = `cubism.json` の `parts.<層>.deformer`、体まわり = `roles` / `layers` の `deformer`
- 木と、親の箱からのはみ出し、**まだ木に入っていない物(実行時に混ぜている物)**の一覧は `tools/kf_tool.py tree`。今、木の外は腕と手だけ(身振りは断念済み F39 = じゅんに言われるまで手を入れない)
- 親の箱からはみ出した点は「いちばん近い箱の端と同じだけ動く」(公式は範囲を広げて計算する = 違う)。はみ出さないように箱を取る

### 体のデフォーマ(体の向き bodyX を動かすと、服・紐・肩が体ごと回って見える)

`rig.json` の `"bodyWarp": "body.json"` が入口(この行を消すと、体は回らなくなる)。

- 仕組み(`runtime/puppet.js` の `_buildBody` / `_bodyShift`): 頭のデフォーマと同じ格子とキー(`forms["1,0"]` = 体が右を向いた時の、格子の点のずれ)。箱の外の点は、いちばん近い端と同じだけ動く
- 体の向きは、首の向きとは別のパラメータ `bodyX`(−1〜+1。スライダー「体 左右」・`puppet.set('bodyX', v)`)。首を振っただけでは体は回らない(じゅん「常に体も動かすのはちがう / 分けたい」)。首を振った時の「体も少しだけ」は今までどおり `body.angleX`(bodyX が 0 なら、体のデフォーマを入れる前と 1 画素も変わらない)
- 体を自分で動かす決まりは `rig.json` の `auto.body`(無ければ、スライダーか `set` だけ): `follow` { `from`, `gain` } = 首を `from` より大きく振り向いた時だけ体もついて来る / `sway`・`swaySpeed` = ふだんの揺れに体の向きを少し混ぜる
- 体は `bodyX` の値へ、ばねで少し遅れて動く(`lag` の `hz`・`zeta`)。止めた姿(値を入れて描く時)は値そのまま
- この形で動くのは、`roles` で `bodyWarp: true` の役(体・紐・首)だけ。髪は今までどおり `body.angleX`
- 紐などの揺れもの: `springs.<名前>.bodyDrive`(倍率)を書くと、体の向きで根元が動いた分も揺らす入力になる(体を動かすと、紐が遅れて揺れる)。点検は `tools/kf_body.py sway`
- 腕の遠近: `body.armTurn` { `pivotIn`, `near` { `scale`, `dx`, `dy` }, `far` { … } }。体を回して手前に来た腕(near)を、肩の内側を支点に大きく・下げる。奥の腕(far)は今は変えない(絵の無い所が見えるため)
- 首: 体だけ回した時、付け根の動きをあごの下から付け根へまっすぐ配って、首全体で傾ける(根元で折れて見えるのを防ぐ)。設定は `deformers.neckLean.range`(上の「足すキー」)
- 体の前後: パラメータ `bodyY`(スライダー「体 前後」。+ = 反る = 上を向く時の体・− = かがむ)。体の格子の縦のキー `"0,±1"`(`body.src.json` に `pitchDeg` がある時だけ `kf_body.py build` が作る。`pitchY` = 倒す軸の高さ = 首の付け根・`pitchDepth` = 軸の奥行き(省くと `axisDepth`)・`pitchBack` = 軸より後ろの動きの倍率・`pitchRef` = 反った見本と目印)。手前の襟・胸・鎖骨は反ると上へ、フードの後ろ側は下へ動く。自分で動かす決まりは `auto.body.followY` { `from`, `gain` }(首を `from` より大きく上下に向けた時だけ)・`swayY`(ふだんの揺れに混ぜる。今は使っていない)
- 体の傾き: パラメータ `bodyZ`(スライダー「体 傾き」)。`body.sway` { `px`, `headY`, `bottomY` } = 絵の下の端を止めたまま、体ごと左右に傾ける(±1 で、頭の高さで px だけ横へ)。ふだんの揺れは `auto.sway.bodyZ`(振れ幅)・`bodySpeed`(波の速さ)。頭の位置が動く
- 調整のスライダー: パネルの「調整」(`index.html` の `TUNE`)。まだ決まっていない値(腕の遠近・体を回す量・ふだんの体の揺れ)を、じゅんが画面で動かして決める。動かした値は保存されない(決まった数字を `rig.json` / `body.src.json` に書く)
- 衣装の切り替え: パネルの「衣装: パーカー / T シャツ」(`index.html` の `COSTUMES`。`?model=` を替えて開き直す)
- 下ろした腕は体と同じ格子で動く。上げると(肩 + 肘が 25 度で)肩の点に固いまま乗る動きに切り替わる
- 形は、体を「奥行きのある立体」として首の軸のまわりに回して作る(`tools/kf_body.py build`): 横の動き = (x − 真ん中)·(cosθ − 1) + 奥行き·sinθ。手前の物(襟の先・紐)は向く方へ、軸より後ろの物(フードの後ろ側)は逆へ動き、輪郭はほとんど動かない
  - 奥行きは見本から測る: `models/<キャラ>/body.src.json` の `ref`(体が正面の絵と、頭は同じまま体だけ大きく回した絵)と `landmarks`(同じ物の、回す前 a → 回した後 b)。`refAngle` = 見本の体の角度、`turnDeg` = 首を振り切った時に体を回す角度
  - `axisDepth` = 回す軸の奥行き(首の真ん中)。軸の上の首は動かず、襟と胸は向く方へ、フードの後ろ側は逆へ動く(首のまわりで輪が回る)。`arm` { `radius`, `depth`, `fadeTop` } = 腕の丸み(肩 → 肘 → 手首の線を軸にした筒。袖の模様が筒の上を滑る)
  - 見本の動きを何割かに縮めてそのまま使わない(体の両側が一緒に内へ寄るだけの、紙のような動きになる。F40)
  - 縦には動かさない(`vertical` 0)。見本の縦の動き(奥のフードが沈む)を入れると、フードが縦につぶれて見える。`backScale`(0.5)= 軸より後ろ(フード)の奥行きに掛ける倍率(逆向きの動きを控えめに)
  - `still` = 縦に動かさない点(首の横の襟)。`dataBottom` = 見本の絵の下の端(それより下は同じ奥行き)。`bottomFade` = 縦の動きを絵の下の端で 0 に
  - `camera` { `dist`, `y` }(省くと無し): 遠近。手前に来た側を大きく・下げ、奥の側を小さく・上げる。あいは使っていない(じゅんは「大きく回す」を選んだ。見本の絵にも遠近は無い)
  - 体は服に依らないので、同じ体なら服を替えても同じ元を使う(ai4t は ai4 と同じ)
- `gain`(`body.json`。1 = そのまま): 画面で試す時の倍率。量を決め直す時は `body.src.json` の `turnDeg` を変えて `build`

```
$R tools/kf_body.py build [--model ai4]              # body.json を書く(見本から測った奥行きの表も出す)
$R tools/kf_body.py check [--model ai4]              # 見本との差・格子の誤差・正面で動かない・逆向きの動きがある・網の折り返し・体の層の細いひび(外れ = 終了コード 1)
$R tools/kf_body.py sheet --out 絵 [--before <版>]    # 見本 2 枚と、前 / 後 の 左・正面・右
```

### 口パク(声からあいうえお)

`runtime/lipsync.js` が、声の波形から母音(a i u e o)・開き(0〜1)・無音を出す(ブラウザの中だけ。LPC で声道の山 F1・F2 を出して 5 つの母音の置き場所と比べる。声の主の違いは倍率 1 つで自動で合わせる)。出すのは母音の名前と開きだけで、キャラには依らない(どの絵にするかは rig.json の `visemes`)。

- `index.html` の「マイクで口パク」= 実時間(`LipSync.process`)。「音声ファイルで口パク」= ファイルを選ぶと先に全部解析して(`analyzeTrack`)、再生しながら口パク
- `tools/kf_lipsync.py`(物差しは lipsync.js そのもの。node で同じファイルを動かす)

```
$R tools/kf_lipsync.py analyze --audio <wav/mp3> [--mode track|live] [--fps 30] [--out 表.csv]   # コマごとの母音・開き・無音の表
$R tools/kf_lipsync.py score --cases docs/qa/lipsync/cases_ai.json --out docs/qa/lipsync/score.md  # 正解のある音声(say の声 + 読みがなつきの音声)での当たり率
$R tools/kf_lipsync.py render --audio <wav/mp3> --text '<読みがな>' --out <mp4> [--fps 30] [--bg '#00b140'] [--size 720] [--rev HEAD] [--compare [<版>]]
   # 音声 → 口パクした動画(音声つき・まばたきと揺れは自動のまま)。--compare = 前の作りと左右に並べる(値なし = 大きさだけ / <版> = その版の lipsync.js)
$R tools/kf_lipsync.py graph --audio <wav/mp3> --text '<読みがな>' [--before <版>] --out <png>   # 音の山・口の開き・拍の区切りを 1 枚に
```

- **読みがながあるなら必ず渡す**(`--text`。ひらがな・カタカナ、長音は ー、息つぎは 、。 ファイルのパスでもよい。`--cases` の表から引くこともできる): 強制アラインメントで拍(モーラ)ごとに時刻を割り当て、拍ごとに口を開け閉めする(ま・ば・ぱ行と っ は閉じる)。解説動画は台本の読みがあるのでこちら。読みが無い時は声だけで母音を決め、声の大きさの谷ですぼめる(当たりは落ちる)

- 口の動きのやわらかさは 3 段(`--opt '{"soft":1}'`。0 = 今まで / 1 = やわらか / 2 = もっとやわらか。読みがなで割り当てた時だけ効く。時刻は変わらず、閉じる所はどの段でも閉じる)。並べて比べる: `render --softs 0,1,2`・`graph --softs 0,1,2`(既定は 0。じゅんが選ぶまで変えない)
- 「プロの型」の段(`--opt '{"style":"pro"}'`。`runtime/lipsync.js` の `PRO`。読みがなで割り当てた時だけ効く・既定ではない): 日本のリミテッドアニメの口パクの型。口の絵を 4 段(とじ・中あき = い え・あき = あ・まる = う お)に寄せ、1 枚を最短 0.1 秒保って入れ替える。子音ごとのすぼめはしない・文の終わりは声より 0.1 秒遅れて閉じる・ま ば ぱ行の閉じは必ず残す。並べて比べる: `render --softs 0,1,pro`・`graph --softs 0,1,pro`・数字は `style-score`(`docs/qa/lipsync/score.md` の「プロの型」)
- `render` は、画面に出さないパペットを「口の値を入れて時間を進める → 描く」のコマ送りで撮る(口のなめらかな切り替えが入る)。終わりに、口の絵が 1 コマで動いた量・絵と声のずれ(コマ)を出す。他の作業で作業ツリーが作りかけの時は `--rev HEAD`(コミット済みの版で撮る)
- 声が高くて短い音声(あいの TTS の 1 行だけ など)は、倍率を決めて渡すと当たりが上がる: `--opt '{"scale":1.25}'`(あいの TTS = 1.25。`analyze` の表の `scale` で、長い音声から自動で出た値を読める)
- 当たり率の今の数字と読み方は `docs/qa/lipsync/score.md`
- 既製品 wLipSync(uLipSync のブラウザ WASM 版・MIT・1.3.1。`runtime/vendor/wlipsync` にそのまま同梱、版は VERSION.md)を「別の解析器」として選べる。**既定は自作のまま**。窓口は `runtime/lipsync_wlip.js`(製品の wasm を製品と同じ手順で動かし、音素の重みと大きさをあいの口 = 母音 1 つ + 開き に写す。lipsync.js の `analyzeTrack` と同じ形の表を返す)
  - 切り替え: `index.html?lipsync=wlipsync`(音声ファイル = 先に全部解析 / マイク = 製品の AudioWorklet の節)。道具は `analyze --engine wlip`・`render --softs 0,1 --wlip`・`graph --softs 0,1 --wlip`・`wlip-score`(自作 / SOFT 1 / wLipSync の数字の表)
  - 声ごとのプロファイル(MFCC の見本)が要る: `tools/kf_lipsync.py wlip-calib [--cases <読みがなつきの音声の表>] [--out models/ai4/wlipsync_profile.json]`(自作の強制アラインメントの区間から切り出す。音素は 12 個にそろえる = 1.3.1 は音素の数ぶんしか MFCC を比べないため)
  - 読みがなは使えない・ま ば ぱ行で閉じない・母音の絵の入れ替えが自作の 2 倍(比べた数字は `docs/qa/lipsync/score.md` の終わり)

新しいキャラで最初に流す順番:

1. `kf_detectsheet.py --model <キャラ>` → 見本 9 枚で目印が正しく拾えているかを目で見る(赤字が出たら、`kf_detect.py` を直すか `refs.manual` に手で読んだ値を書く。ここが間違っていると、後の形は全部間違う)
2. `kf_tool.py build`(形を解く)→ `kf_report.py --before <解く前の版> --after work` で全体を見る(絵の差・数字の表・動いた所)
3. じゅんに見せて OK をもらった所を `kf_golden.py add --from <版> …`(か、最初は `record --from <版>` で既定の項目)で記録する
4. 以後、直すたびに `kf_golden.py check --rev work`(崩れが無いか)と `kf_report.py --before HEAD --after work`(何が動いたか)を流してから commit する
5. 髪の動きの参考動画があれば `kf_motion.py` で参考とあいを並べ、比・遅れ・揺れ残りの差を見て揺れものの設定を決める

部品の絵を作り直す時(形を守らせたい生成。F63): `tools/kf_partgen.py`。ほしい形をキャラの座標で作って白い型にし、キャラの絵と一緒に生成(Codex の無料の image_gen)に渡して、型を作った時と同じ写しで置く。指定は `source/part_gen/<名前>/spec.json`(書き方は道具の先頭。例 = `tips2a_frontL`・`tips2a_frontR`)。順番は `shape`(型と、キャラに重ねた確認の絵。ここで人が見る)→ `gen` → `check`(型の中 95% 以上・型から 8px より外 2% 以下)→ `put --dry`(差し替えずに 前 / 今 を 6 姿で並べた絵)→ じゅんの OK → `put`(層の絵と model.json を差し替え。前の絵は `<層の絵>.prev.png`)。`uv run` には `--with scikit-image` も付ける。

### 仕草をデータで作る(`tools/kf_act.py`)
人間らしい通常モード(`runtime/human.js`)の仕草(あくび・考える顔など)を、コードを書き換えずに作る・直す道具。AI が使う(人が触る画面は無い)。
- **データの形**: `rig.json` の `auto.human.acts.custom.<名前>` = `{ label, dur 秒, weight 出やすさ, tracks: { headY: [[秒, 値], …], … }, vowel 口の形, exprs: [[始め, 終わり, 表情]], blinks: [秒] }`。行 = `headX` 首 左右 / `headY` 首 上下(上が +)/ `headZ` かしげ / `bodyX` 体の向き / `bodyY` 反る + かがむ − / `bodyZ` 体の傾き / `breath` 胸 / `mouth` 口 / `lid` まぶた(1 = 開く)/ `gazeX`・`gazeY` 目線 / `zoom` 画面に寄る(0〜1。体ごと前に出て顔が大きくなる = 映す範囲を、支点を動かさずに縮める。`auto.human.zoom` = `{ gain 倍率 − 1(既定 0.45), pivot [x, y](既定 = 顔の真ん中 head.center) }`)。値はキーの間をなめらかにつなぎ(行き過ぎない 3 次の線。`trackAt`)、**線のとおりに出す**(ばねで追わない)。行に無い項目は動かさない。終わる(`dur`)と、ばねで元へ戻る
- `play(名前)`(`puppet.playAct`)と、ふだんのくじ引き(`weight`。書かなければ 1)の両方で出る。**コードの仕草と同じ名前(`yawn` など)で入れると、データの方が勝つ**。custom が無ければ、今までと 1 コマも変わらない
- `puppet.holdAct('think')` / `puppet.releaseAct()`: 考える顔を、`releaseAct` が来るまで続ける(入る → 保つ[視線はゆっくり流れ続ける・同じ名前で呼び直しても何もしない・別の名前なら今のを終えてから始める]→ 出る[今の姿勢から正面へ戻り、小さくうなずく。入る途中でも跳ばない])。保っている間にしゃべる(`mouthOpen` を外から入れる)と、口パクが小さい「う」の口に勝つ。`playAct('think')` は今までどおり 1 回だけ
- コマンド(`export`・`edit`・`list`・`save` は `python3 tools/kf_act.py …` でよい。`plot`・`preview` は `uv run -q --with websockets --with pillow --with numpy python tools/kf_act.py …`。中で node が `runtime/human.js` を読む):
  - `export <仕草> [--out json] [--model ai6]`: コードの仕草(tilt・nod・think・sigh・yawn・smile・tiltSmile)を、同じ動きになるデータに書き出す(`human.js` の `actToTracks`。口・首・体が 0.05 以内で合う = テスト)
  - `edit <json> [--out json] --set headY@2.0=0.9 --del headY@2.0 --drop headZ --scale headY=1.3 --shift 0.5 --stretch 1.2 --antic headY=0.25 --expr 1.0-2.5=smile --blink 0.3 --name/--label/--weight/--dur/--vowel`: キーを直す。ため(`--antic`)= 最初の動きの前に、逆向きへ最初の山の何割かの小さなキーを入れる(全体は `--antic-sec` 0.3 秒だけ後ろへ)
  - `plot <json> [--before json] [--out 絵.png]`: 行ごとの線の絵(キーに点。前は灰色)
  - `preview <json> --model ai6 [--before json] [--out 動画.mp4] [--frames 絵.png]`: その仕草だけを出して撮る(画面に出さないパペット。Chrome 9477 と 8791 が要る)。`--frames` = 0.25 秒おきのコマ。`--before` = 前と今を並べる
  - `save <json> --model <キャラ… | all> [--name 名前]`・`save --model … --remove <名前>`: `rig.json` の `auto.human.acts.custom` だけを書き換える(ほかの項目・並び・字はそのまま。書く前に「外が変わっていない」を確かめる)
  - `list [--model ai6]`: 今ある仕草(コード + データ)と、出やすさ・長さ

## スタジオ(AI が操作して、じゅんが見る画面)

`python3 tools/serve.py 8791` で立ち上げて http://127.0.0.1:8791/studio.html?model=ai4 を開く。人は見るだけで、操作は AI が `tools/rig.py` から送る(画面のボタン・デフォーマの木を押しても同じ操作が送られる)。

- 真ん中にモデル、横に今のキーに合う見本(`source/angle_refs`。正面は `ai_bust_favorite.png`。`keyforms.src.json` の `refs.map` でモデルの座標へ写す)
- 重ねる物: `grid` デフォーマの格子(色はデフォーマごと、親ほど太く濃い)・`pivot` 回転の支点・`chain` 振り子の根元(四角)と節(丸)・`landmarks` 目印(青 = 今、緑の輪 = 見本での目標、赤い矢印 = ずれ。目標は `keyforms.targets.json`、キーにぴったりの時だけ)・`ref` 見本を横に・`refOverlay` 見本を半透明で重ねる
- 格子の点は、パペットが絵を描くのと同じ計算(`_deformPoint`)で置くので、首振り・かしげ・垂れと一緒に動く
- 横のパネル: 今のキー・パラメータ・デフォーマの木(選ぶと光る)・点検の数字(`kf_tool.py check` の目印のずれと裏返り)。下の欄: AI の一言と操作の履歴
- 状態はサーバーのメモリ(`GET /api/studio/state`、`POST /api/studio/op` に `{"op": ...}` か その配列)。画面は 0.12 秒ごとに読む

```
python3 tools/rig.py state                 # 画面の状態(JSON)
python3 tools/rig.py set angleX 1          # パラメータ(none で既定に戻す)
python3 tools/rig.py key 1 0               # キー ax ay
python3 tools/rig.py reset                 # パラメータを全部 0 に
python3 tools/rig.py select face           # デフォーマを光らせる(none でやめる)
python3 tools/rig.py overlay grid on       # grid pivot chain landmarks ref refOverlay
python3 tools/rig.py say "あごの線を直す"     # AI の一言
python3 tools/rig.py reload                # モデルを読み直す
python3 tools/rig.py solve                 # kf_tool.py build → reload → 要約を say・点検の欄へ
python3 tools/rig.py check                 # kf_tool.py check → 点検の欄へ
python3 tools/rig.py shot out.png          # 画面のモデルの所を撮る(CDP 9477 の Chrome の studio のタブ)
```

別のポートは `--port 8792`(か `RIG_PORT`)。`solve` `check` `shot` は uv を使う。`solve` / `check` の形の計算は前と同じく Chrome(9477)の index.html のタブの中の、画面に出さないパペットでする。確認の絵 `docs/qa/studio/studio_sheet.png`。

## 素材の書き出し

```
uv run --with psd-tools --with pillow python tools/export_psd.py
```

PSD(既定は comment_controller の `speaking-expression-hair-ready-v1.psd`、読むだけ)から `models/ai/layers/*.png` と `model.json` を作る。

## 確認の絵

- `docs/qa/extremes.png` / `extremes_magenta.png`: 極端な値の一覧(マゼンタは透けの確認用)
- `docs/qa/closed_compare.png`: 目閉じ+口閉じ(左 = closed-expression-preview.png、中 = このリグ、右 = 差)
- `docs/qa/idle_10s.mp4`: 自動モード 10 秒(seed 7、1080x1080、30fps)
