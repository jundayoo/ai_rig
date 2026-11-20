# 表情をパーツの変形で作る(F25 の作り直し)

じゅん「表情の滑らかさって俺が言ってるのは、切り替えがない感じのことだよ … パーツを動かしてそのまま表情が切り替わるのよ　スプライトじゃないのよ」。
今: 表情 = 描いた目・口の絵を透明度で入れ替える(途中で二重に透ける)。これを、素の部品を変形させるパラメータの組に直す。

## 素の部品(ai4。どれも別レイヤーで分かれている)

| 部品 | レイヤー | 今ある動き |
|---|---|---|
| 眉 | eyebrow(左右 1 枚。brows.splitX で左右に分ける) | 上下 browY・傾き browTilt(表情の brow) |
| 目 | eyelash・eyewhite・irides(+ 閉じ目 eye_close-l/r) | 開き eyeOpen(lineY へ縦に縮める)・目線・黒目の変形 |
| 口 | mouth_close(閉じ口の線)+ 口パクの絵 | 開き mouthOpen・母音 |
| ほっぺ | blush | 表情で出す / 消す |

## パラメータ(全部 puppet.set で入れられる値。表情 = この値の組)

| 名前 | 範囲 | 動く部品と変形 | どの絵から量を測るか |
|---|---|---|---|
| browY | −1〜+1 | 眉を上下(+ = 上)。今の brow.y を px の表から値に | eyes_surprised(上)・eyes_sad / m_brow_angry(下) |
| browTilt | −1〜+1 | 眉を左右それぞれの中心まわりに回す(+ = 眉頭が下がる = 怒り、− = 困り) | m_brow_angry(+)・eyes_sad(−) |
| browArch | −1〜+1 | 眉の山を上げる(+ = ハの字に丸く)/ 平らにする(−) | eyes_surprised(+)・eyes_half(−) |
| eyeOpenL / R | 0〜1.25 | 今のまま(上まぶたが下りる) | eyes_half の開き ÷ 素の開き |
| eyeSmileL / R | 0〜1 | 下まぶたを上げる(目の下半分を上へ縮め、下の線を弓なりに) | eye_smile・eyes_shy の下まぶた |
| eyeTiltL / R | −1〜+1 | 目尻を上下(目の箱を横の位置で縦にずらす。+ = つり目、− = たれ目) | m_eyes_angry(+)・eyes_sad / m_eyes_sad(−) |
| mouthForm | −1〜+1 | 閉じ口の線の両端を上下(+ = 笑い、− = への字) | mouth_close(+ 側の元)・mouth_frown / m_mouth_angry(−) |
| mouthOpen | 0〜1 | 今のまま | — |
| cheek | 0〜1 | blush の濃さ | 表情の show に blush がある物 = 1 |
| irisSize・pupilSize ほか | 今のまま | 黒目の変形(kira・gaan・guru・doki) | — |

## 量の決め方(キャラに依らない。手で形をいじらない)

道具 `tools/kf_expr.py`:
1. 表情の絵(eyes_* ・m_eyes_* ・mouth_* ・m_brow_* )と素の部品から、同じ決まりで目印を拾う: 眉 = 左右それぞれの内の端・山・外の端 / 目 = 上まぶたの線・下まぶたの線・目頭・目尻(片目 8 点)/ 口 = 両端と真ん中。色と不透明な所の輪郭で拾う(kf_detect と同じ考え方)
2. 目印の差から、その表情の各パラメータの値を解く(眉の高さ px・角度 度・山の高さ px、目の開き比・目尻の縦のずれ px・下まぶたの上がり px、口の両端の縦のずれ px)
3. パラメータ ±1 の変形量 = 絵の中でいちばん大きい値(rig.json の `exprParams` に px・度で書く)。表情ごとの値 = その比(`expressions.<名前>.params`)
4. 変形した素の部品が、絵の目印にどれだけ近いかを表にする(ずれ px)

## 変形の入れ方(puppet.js)

首振りのキーフォーム(cubism.json の格子)の前に、部品の元の座標でかける(今の眉・まばたき・口パクと同じ段)。なので首振りと重ねがけできる。
- 眉: 今の browY / browTilt に browArch(中心からの横の離れの 2 乗で山を上げ下げ)を足す
- 目(eyelash・eyewhite・irides・閉じ目): eyeSmile = 目の線 lineY より上の、下まぶたの高さから下を上へ寄せる + 弓なり / eyeTilt = 目の中心からの横の離れ × 傾き で縦にずらす
- 口(mouth_close): mouthForm = 口の真ん中からの横の離れの 2 乗 × 量 で両端を上下
- ほっぺ: blush の濃さ = cheek

## 表情の切り替え

- 表情 = `params` の値の組。切り替え = 値が exprCurve(2 段の指数 + 部品ごとの遅れ)でなめらかに動くだけ。絵は入れ替えない → 二重に透けない
- 変形で出せない物だけ絵を使う: 目を閉じた笑顔 ^^(eye_smile)・びっくりの丸い口(mouth_round)・おこのほっぺ(m_blush_angry)・口パク。入れ替えは「目がいちばん細い瞬間(eyeOpen が exprBlink.at より下)」に 1 回だけ、重ねずに
- rig.json の `exprDeform.on` で切る(false = 今までの絵の入れ替え)。古い表情の定義(show / hide)は残す

## 13 個の表情の直し方(見込み。値は道具で測る)

| 表情 | 今 | 変形でのパラメータ |
|---|---|---|
| smile ほほえみ | eye_smile の絵 | まばたきで目を閉じ、いちばん細い所で ^^ の絵に入れ替え(変形だけでは出せない) |
| surprised・surprise2 びっくり | 目と口の絵 | browY +・browArch +・eyeOpen 1.2・口は丸い口の絵(口だけ入れ替え) |
| sad・sad2 しょんぼり | 目と口の絵 | browTilt −・browY −・eyeTilt −・eyeOpen 0.8・mouthForm − |
| half ジト目 | 目の絵 | eyeOpen 0.5・browArch −・browY − |
| shy てれ | 目の絵 + blush | eyeSmile +・eyeOpen 0.8・cheek 1 |
| oh おっ | 丸い口 | 口だけ入れ替え |
| angry おこ | 目・眉・口・ほっぺの絵 | browTilt +・browY −・eyeTilt +・eyeOpen 0.8・mouthForm −・cheek 1(ふくらみは今の puff) |
| kira・gaan・guru・doki | 黒目の変形(今も変形) | 今のまま(+ cheek・brow) |

## 段取り

1. この設計(このファイル)
2. `tools/kf_expr.py measure`: 絵から目印とパラメータの値を測る(表を出す)
3. puppet.js: パラメータと変形・`exprDeform`
4. 表情の `params` を rig.json に入れ、前(絵の入れ替え)/ 後(変形)の動画と、二重に透けるコマの数
5. 目標の動画の 24 秒(困り顔 → むっとした顔)の数字と並べる
6. 台帳 F25・rigging_rules.md・OK の守り

無理が出そうな所: 目の絵(eyes_sad など)は眉ごと 1 枚に描いてあり、まつ毛の線の形(太さ・はね)も素の目と違う。変形で寄せられるのは位置と傾きまでで、線の描き味は素の目のままになる(= 絵の表情とは見た目が少し変わる)。
