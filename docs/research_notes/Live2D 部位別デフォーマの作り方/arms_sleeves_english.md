# 腕と袖(英語圏の Live2D / VTuber リガーの作り方)

> 調査日 2026-11-25。対象は英語で読める公開資料(2021 年以降を優先)。モデルファイル・PSD・サンプルデータは開いていない。画像は見ていない(文字だけ)。
>
> 出典の種類の札(各行の頭に付ける):
> - **[公式]** Live2D 公式マニュアル・チュートリアルの英語版
> - **[EN動画]** 英語の YouTube チュートリアル。自動字幕の文字起こしを読んだ(聞き取り誤りがありうる。時刻は字幕の目安)
> - **[EN掲示板]** Reddit r/Live2D。**スレッド本体は取得できず、検索エンジンが返した抜粋だけを読んだ**(コメントが途中で切れている物は「抜粋」と書く)
> - **[EN文書]** 英語で書かれたブログ・ガイド・受注ページ
> - **[JP訳]** 日本語が原文の記事を英訳(note の自動翻訳など)で読んだ物。英語圏の情報ではないが検索で上位に出るので、英語話者も参照している
> - **[非Live2D]** Live2D 以外の 2D リグの事例
>
> 見つからなかった物: Kira Omori・Brian Tsui・Mare の「腕と袖」を文章で説明した資料(動画はあるが、腕の回は BGM だけの作業配信か、道具の一般説明だった)。r/vtubertech の該当スレッド。「N 度を超えたら描き直せ」と度数を明言した英語の Live2D 資料。

## 1. 絵の切り分け(肩・上腕・前腕・手・袖・カフス、関節の重なり、長い袖・だぼだぼの袖)

### Takeaway
英語圏の定番は「上腕・前腕・手の 3 分割+関節は重ねて丸く描く+隠れる所は陰影まで描く」で、重なりの量を px や % で示した資料は 1 つも無かった(「丸く」「胴は肩に重なる高さまで」など形で指示する)。袖は腕と別レイヤーにし、カフスや袖口は独立させる例が多いが、透ける袖・ふくらんだ袖は「肘で切らず 1 枚のまま」を勧める声が強い。

### Cited Findings
- [公式] 腕は「上腕・前腕・手」に分ける。体は首・胴・腕・脚に分かれていれば十分、という最小構成。 — [Live2D Editor Tutorial 1. Illustration Processing](https://docs.live2d.com/en/cubism-editor-tutorials/psd/)
- [公式] 分けるほど品質は上がる。大きく動くパーツと、他が動いた時に見えるパーツを先に描き足す。描き足しは元レイヤーに直接せず新規レイヤーで行う。 — [About Material Separation](https://docs.live2d.com/en/cubism-editor-manual/divide-the-material/)
- [公式] 描き足しが無いと動いた時に切れて見える。何度も直すのが面倒なら最初から大きめに描き足す。 — [Illustration Processing](https://docs.live2d.com/en/cubism-editor-tutorials/psd/)
- [EN動画] Cutie Dragon(2021): 腕は lower arm と upper arm に分け、肘で**わざと重ねる**。回した時に切れ目が出ず肘に見えるため。袖の下側(bottom sleeves)は独立パーツ。腕を上げると袖がずり上がる動きを付けるので、**袖に隠れている指も描いておく**。手は中立の形のほかに、振る用の開いた手を別に用意する。 — [Live2D Tutorial - Model Cutting Example(11:07〜12:44)](https://www.youtube.com/watch?v=Cwr95PeUgUQ)
- [EN動画] Jueri Haan(2024): 上腕・前腕・手を「関節の位置で」分ける。肘は上下が継ぎ目なくなじむよう注意。**袖は腕と別に描き、袖の飾りも別**。**カフスは袖から分けた**(任意。理由は「袖は動かすがカフスは動かしたくない」)。肩のふくらみ(jacket puff)は奥行きの差で前左・前右・後左・後右の 4 つに分けた。 — [Beginner's Guide to Separating VTuber Models for Live2D(9:58〜10:31)](https://www.youtube.com/watch?v=rhDTAiIcyxU)
- [EN動画] chupuko(2024): 自分のモデルは腕の上・腕の下・指を分けた。手は普段は前腕から分けるが今回は付けたまま(腕を下ろした状態の手の切り替えを作らないので可)。**上腕と前腕は分けない場合もある**が、腕のトグルを作る予定なので分けた。脇(pits)は独立レイヤー。内側の袖は 1 枚だけ。重なり部分は 1 色のベタ塗りで済ませず、陰影まで「1 枚の絵として」描く。 — [vtuber model separation guide(3:18〜5:29、24:31〜28:23)](https://www.youtube.com/watch?v=WGpvSTThQUU)
- [EN掲示板] craftykaname(経験者): 透ける袖は 1 枚のまま残す(抜粋。続きに上下の部分は分ける旨あり)。PineappleSmoothieUwU: 透ける袖は切らない。切ると重なった所が出る。SaiyukoShini: ふくらんだ部分は曲げず前腕側に寄せてつぶし、まっすぐな部分を伸ばして肘に回す。 — [How to cut?(2023)](https://www.reddit.com/r/Live2D/comments/142rcir/how_to_cut/)、[transparent clothing, specifically sleeves(2023)](https://www.reddit.com/r/Live2D/comments/1688gta/is_there_a_way_to_rig_transparent_clothing/)
- [EN掲示板] SoxtheGob(2026): オフショルダーのシャツは「胴」と「左右の袖」に分け、各パーツをさらに「暗い下地(線になる)・ベース色・ベースより外まではみ出した陰影レイヤー(クリップして動かし奥行きを出す)」に分ける。最低 12 パーツ。NTolegna: 各腕・胴・各袖・シャツの胴を別々に。 — [Cutting a shirt for a better rigging(抜粋)](https://www.reddit.com/r/Live2D/comments/1v0yauq/cutting_a_shirt_for_a_better_rigging/)
- [EN掲示板] unsidhe(2023): 腕や脚を部位ごとに分けるのは任意。ワープデフォーマと一時変形(パス)で十分きれいに動く(本人はグルーが嫌い)。 — [Feedback requested on these WIP part separation guides(抜粋)](https://www.reddit.com/r/Live2D/comments/1140xr5/feedback_requested_on_these_wip_part_separation/)
- [EN文書] Lyss(リガー、2026): キャラは高さ 4000〜6000px 程度で描く人が多い。体は首・胴・上腕・前腕・手。服は独立して動く物を全部分ける(袖を例示)。隠れる所として「腕や髪の下の体」「**袖の内側**」を描く。 — [How to Prepare a PSD for Live2D Rigging](https://lyssstudio.ru/en/guides/how-to-prepare-psd-for-live2d-rigging)
- [EN文書] Segly(切り分けツールの案内): 上半身標準は 26 パーツ(左右の upper_arm / forearm / hand を含む)。リグ前に描く所は「上腕が肩と接する所」「前腕の、袖が重なる所」。 — [Live2D and Spine Parts Lists](https://segly.io/guides/parts-lists)
- [JP訳] ささめた(モデラー、2026): 腕は上腕・前腕・手。**上腕と前腕の関節側の端は丸く描く**(肘として使う)。胴は肩パーツに重なる高さまで描く(低いと横を向いた時に破綻する、よくある失敗)。キャンバスは幅 4000〜6000px・高さ 6000〜8000px が目安。 — [Sasame-style Live2D Part Separation Guide](https://note.com/sasametaru/n/n990a34a92d02?hl=en)
- [JP訳] Chill井(2026): 肩との関節は円形にする。円の中心で回すだけで腕が滑らかに動く。手は袖に隠れる部分も描く。 — [Live2D Tutorial 1: Preparing the PSD](https://note.com/404chill1/n/n3a29c9fbafda?hl=en)
- [JP訳] marunaru(2021): 大きく動かす腕には**円形の肘パーツ**を別に用意する(球体関節人形の発想。肩・手首にも)。原画の段階で中心点付きの正円ガイドを別レイヤーに作る(回転デフォーマの中心と軌跡が先に分かる)。イラストレーターには「回転ガイドの近くに濃い服の影を置かないで」と頼む。 — [Let's create arms that move dynamically](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)
- [JP訳] 夏水かなた(2023): 襟・袖・上着の内側など裏側のパーツは、他に隠れる所まで塗りと線の両方を描く(動かした時にすき間を出さないため)。 — [Supplementary Guide for Live2D Part Separation](https://note.com/kanata_natsumi/n/n7f96b96b6e26?hl=en)
- [JP訳] CLIP STUDIO 公式 TIPS(2020): 上腕(肩〜肘)と前腕(肘〜手首)に分け、それぞれ回転デフォーマで動かす前提にする。関節に網タイツや市松などの柄があると動かしにくいので、関節は無地で単純にする。 — [Dividing character parts in CLIP STUDIO PAINT](https://tips.clip-studio.com/en-us/articles/2684)

### Inferences
- 重なりの量を数字で言う資料が無いのは、必要な量が「その関節を何度回すか」で決まるから(回すほど隠れていた面が出る)。数字が欲しいなら、端を関節中心の円にする(半径=その位置の腕の太さの半分以上)という形の決まりに置き換えるのが、資料の言い方に最も近い。
- 「袖を肘で切るか」は素材で分かれる。不透明で無地に近い袖は上下に切って重ねる(または円で継ぐ)、半透明・ふくらみ・ひだが多い袖は 1 枚のまま、という使い分けが複数の発言から読める。半透明を切ると重なりが二重に濃く出るのが理由。
- カフス・袖口を独立させる理由は 2 つ出ている: (a) 袖だけ揺らしてカフスは止める、(b) 袖口がずり上がる動きを付けるために下の手・指を見せる。

### Gaps
- 長い袖・だぼだぼのパーカーの袖に絞って切り方を説明した英語の資料は見つからなかった(検索語「oversized hoodie sleeve」で YouTube は 0 件。パーカーの回は作業配信で、袖の説明は無かった)。
- 「袖を上腕側と前腕側の 2 枚にする」か「1 枚にする」かを比較した資料は無い。上の掲示板の発言は透ける袖に限った話。
- 関節の先に何 px・何 % 描き足すかの数字は、英語・翻訳のどの資料にも無かった。
- 役に立たなかった物: vtubergame.com の「How to Draw & Cut Models for Live2D Rigging」は中身が Toon Boom Harmony の一般論で、Live2D の話ではなかった(不採用)。

## 2. リグの構造(肩・肘・手首の回転デフォーマ、形直しのワープ、グルーか重ねか、スキニング)

### Takeaway
骨組みは「肩→肘→手首の回転デフォーマを親子にする」で公式も個人も一致し、形の直しはその下のワープデフォーマかメッシュのキーで行う。グルーは肘と肩の継ぎ目に使うが「継ぎ目全部を結ぶと内側が壊れる」「可動域を狭める」という注意が付き、スキニングを腕に使うことには賛否がある(公式の説明は髪やひも向け)。

### Cited Findings
- [公式] 回転デフォーマ(親)+回転デフォーマ(子)は腕・脚の関節表現に使う。回転(親)+ワープ(子)は回しながら形を変えられる。ワープ(親)+回転(子)は親を動かすと子が変形せず移動・回転する(呼吸や肩すくめ向き)。 — [Combination of Parent-Child Hierarchy](https://docs.live2d.com/en/cubism-editor-manual/combintion-of-parent-child-relation/)
- [公式] 腕は回転デフォーマに入れ、腕の向きに合わせて基準角度を設定する。上げると細く見えたので、**アートメッシュに太さを直すキーを足した**。 — [4. Adding Body Movement](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- [公式] グルーは 2 つのアートメッシュの重なった頂点を結ぶ。重み(ウェイト)は頂点ごとに 0〜100% で塗れるがキーフォームごとには変えられない。互換性(効きの強さ)は頂点ごとには変えられないがパラメータでキーを打てて、ブレンドシェイプにも使える。1 つのアートメッシュに複数のグルーを付けられる(胴に「首・右肩・左肩」の 3 か所、が例)。メッシュを直す時は先にバインドを外す。重みのブラシは弱く・小さくから始める。 — [Glue](https://docs.live2d.com/en/cubism-editor-manual/glue/)
- [公式] スキニングは 1 枚のアートメッシュに複数の回転デフォーマを付け、デフォーマの中間で自動分割してグルーで結ぶ簡易機能。用途の例は長い髪・揺れるひもなど細長い物。適用前に親子関係を作っておく。目安の釣り合いは「自動メッシュの点間隔 100 で変形パス 3 点」または「間隔 50 で 4 点」。 — [Skinning](https://docs.live2d.com/en/cubism-editor-manual/skinning/)
- [EN動画] Opal Altalune(2022、ハンドトラッキング用の腕): 前腕にワープ(手の位置に合わせてつぶす)と回転(位置)を 1 つずつ、上腕にも同じ組を作る。手の位置 Y を下げた時は前腕のワープを縦につぶして「こちらに向かって来る」ように見せる。X と Y を連結すると手が前腕から外れるので、角のキーに形をコピー&ペーストして直す。 — [Live 2D Hand Rigging Tutorial Part 4 - Rigging The Arms(1:41〜11:40)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN動画] Yua Luna(2025): 追加の腕の動きは全部回転デフォーマ。腕全体(肩の付け根に中心)、前腕、手首、指。腕が 1 枚しか無い時は前腕の曲げをワープ上の一時変形(パス)で作れるが、分けた方が表情が出る。 — [More Arm Movement & Physics(2:43〜6:40)](https://www.youtube.com/watch?v=yEtj3TCtd-8)
- [EN動画] viiccciishowcase(2023): 腕が 1 レイヤーしか無い時のやり方。回転デフォーマを 2 つ(肩・肘)置く→腕を複製して不透明度 0 の「hide」を作る→元と複製をグルーで結ぶ→複製は 2 つ目の回転デフォーマに**入れない**(入れると失敗した)→グルーの重みを塗って継ぎ目を整える→輪郭の崩れは一時変形で直す。「1 枚でも作れるがずっと難しい」。 — [LIVE2D arm tutorial](https://www.youtube.com/watch?v=UusoqHY9RkM)
- [EN動画] AriaRinChan(2022): グルーの「コピー方式」。メッシュを複製して不透明度 0 にし、元と結ぶ。複製だけを腕の回転デフォーマに入れて回すと、元(オフショルダーのセーターなど)が腕に引かれて付いて来る。手で変形しなくてよい、当たり判定のような使い方。 — [How to use glue: 2 methods(2:32〜8:08)](https://www.youtube.com/watch?v=qlPMEU4udO8)
- [EN掲示板] Reuental_(2025): 腕にスキニングの自動生成は勧めない。手で動かす。グルーは**肩だけ**にするか、回転デフォーマの下のワープでメッシュを変形する。理由は、腕はモデルごとに動き・範囲・トグルが違い、どこかに結ぶと可動域が狭まり後で問題が増えるから。 — [Help with arm rotation deformer error?](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/)
- [EN掲示板] 同スレッドの質問者: 肩・肘・手首に回転デフォーマ 3 つを付けてスキニングのパラメータ自動生成をしたら、腕の肌が重なり大きな穴が開いた。回答は「グルーを使え」。 — [同上](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/)
- [EN掲示板] quillovesdbz(2026): スキニングを勧める。回転は 3 つ。肩(腕全体を上げる所)→その子を肘→さらにその子を…(抜粋はここで切れる)。 — [Arm toggle questions](https://www.reddit.com/r/Live2D/comments/1u1gjlx/arm_toggle_questions/)
- [EN掲示板] 手袋が手と前腕にまたがる例。JonnyMortem: 手と前腕の両方にグルーで付け、真ん中で曲げさせる。Reuental_: 手首をひねる奥行きの動きが無いならスキニングでよい。もっと自由にしたいなら絵の段階で手袋を腕・手・指に分ける。Protomancer: 腕輪の下に継ぎ目を隠せる。 — [Would skinning be the best solution for this?(2025)](https://www.reddit.com/r/Live2D/comments/1oxuia0/would_skinning_be_the_best_solution_for_this_the/)
- [EN掲示板] 初心者への回答(2025): 腕には回転デフォーマが 2 つ要る(肩と肘)。パラメータを 2 つ作る(抜粋)。 — [I am a complete noob…](https://www.reddit.com/r/Live2D/comments/1i0fsn2/i_am_a_complete_noob_and_i_am_looking_for_some/)
- [EN掲示板] 回転デフォーマは太い側が支点。Ctrl を押しながら中心点を動かすとアートメッシュを動かさずにデフォーマだけ動く。支点を肘・肩に合わせる(手首側に置く初心者の誤りへの指摘)。 — [Help with Rotation Deformer?(2025)](https://www.reddit.com/r/Live2D/comments/1lt4ucx/help_with_rotation_deformer/)
- [EN文書] Live2dTree: 腕の関節ごとに回転デフォーマ 3 つ(脇・前腕の付け根・手の付け根)。さらに脇に「角度用」の回転デフォーマを置き、揺れ用の 3 つを全部その中に入れる。角度用には Angle X と Angle Y に各 3 キー、体の向きと同じ方向へ回す。 — [Live2D Tutorial - Live2dTree](https://live2dtree.com/tutorial)
- [EN動画] Kuroama(リガー): 胴の階層と同じ並びで、体 XY の遠近用ワープ→体 Z→「腕を上げる」ワープ→細部用の体 XY ワープ、と重ねる。袖と腕はそれぞれ XY 用のワープを持つ。 — [Live2d Vtuber Arm Breakdown](https://www.youtube.com/watch?v=L0i7ESG9q8w)
- [JP訳] saraemi(2022): 上腕と前腕の継ぎ目**全部**をバインドすると、曲げた内側の線がつぶれる。肘に見える部分だけを結ぶ。重みを塗って肘の輪郭を整える。メッシュは「標準」プリセット、きれいな三角形を目指す。グルーは初心者は省いてよく、慣れた人の品質上げ用。 — [Live2D「グルー」の使い方(日本語)](https://saraemi.com/vtuber/2022/02/02/live2d_glue/)
- [JP訳] marunaru(2021): 円形の肘パーツのグルーは両端とも上腕に付ける。上腕と前腕は「つなぐ」だけ、肘の形は円パーツが受け持つ、と役割を分けると造形が単純になる。 — [Let's create arms that move dynamically](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)

### Inferences
- 英語圏の実務は 3 層に整理できる: (1) 回転デフォーマの親子で剛体として回す、(2) 継ぎ目はグルーか重ね描きで隠す、(3) 太さ・遠近・輪郭の崩れはワープかメッシュのキーで直す。公式チュートリアルの「上げると細く見えたのでメッシュで太さを直した」は (3) の最小例。
- 「不透明度 0 の複製を作ってグルーで結ぶ」やり方が、viiccii(肘)・AriaRinChan(セーターの肩)・Reddit(肩)の 3 か所で独立に出てくる。1 枚の絵に 2 つの親を持たせるための定番の抜け道と見てよい。
- スキニングの賛否は対象の違いで説明できる。細長くて輪郭が単純な物(ひも・しっぽ・手袋の筒)には可、太さがあって関節の内外で形が変わる裸の腕には不向き、という線引きが発言から読める。Cutie Dragon もしっぽにはスキニングを使うので 1 枚のままにしている。

### Gaps
- 関節付近のメッシュ密度を数字で示した腕向けの資料は無い。あるのは公式のスキニングの目安(点間隔 100 で 3 点 / 50 で 4 点)と、Opal の「自動メッシュ heavy+分割を増やす」だけ。
- quillovesdbz のスキニングの手順は抜粋が途中で切れており、3 つ目の回転の置き場所と後処理は未確認。
- Brian Tsui の回転デフォーマ回(Ep.08)は角度の数値指定と基準角度の取り直しの説明で、腕の組み方には触れていなかった。 — [Rotation Deformer I](https://www.youtube.com/watch?v=Ye3i4MyavYE)

## 3. 肘(深い曲げ、角度ごとの補正キー、2 次元パラメータ、曲げた腕への差し替え、ひだで隠す)

### Takeaway
小さな曲げはグルーか重ねで足り、深い曲げは「円の肘パーツ」「角度ごとの補正キー」「描き直した腕への差し替え」のどれかになる、というのが資料の一致点。ただし「何度で 1 枚絵が破綻するか」を度数で言った英語の Live2D 資料は見つからず、数字があるのは Live2D 以外の自作リグ(画面上 100 度以上は必ず板に見える)だけだった。

### Cited Findings
- [EN動画] Kuroama: 手首と肘に遠近(フォアショートニング)を付けすぎない。付けすぎるとそこのリグが難しくなる。 — [Tablet Breakdown](https://www.youtube.com/watch?v=vWFv218cYk4)
- [EN動画] Opal Altalune: 手の位置 X の 3 キー(−10 / 0 / +10)だけだと中間で手の動きが汚いので、前腕の回転デフォーマに **−5 と +5 のキーを追加**して向きを直した(角度ごとの補正キーの実例)。 — [Hand Rigging Part 4(10:22〜11:40)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN動画] Opal Altalune: X と Y の 2 パラメータを連結(2 次元)にし、四隅は形のコピー&ペーストで埋める。Y 側は動かさないデフォーマにも 3 キーを打っておく(連結に必要)。 — [同上(8:34〜9:50、25:34〜26:07)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN動画] Cutie Dragon: 振る動きは「腕を回す」方法と「上げた上腕を別に描いて出す」方法の 2 通りがある。自分のモデルは回す方。 — [Model Cutting Example(11:40〜12:12)](https://www.youtube.com/watch?v=Cwr95PeUgUQ)
- [EN掲示板] 透けるふくらみ袖の肘: ひだの多い太い部分は曲げず、まっすぐな部分を伸ばして肘に回す(曲がる所を単純な布に寄せる)。 — [How to cut?](https://www.reddit.com/r/Live2D/comments/142rcir/how_to_cut/)
- [JP訳] marunaru: 上腕と前腕の 2 パーツだけだと「つなぐ」と「肘の形を作る」が同じ場所に集中して造形が複雑になる(あまり動かさないモデルならこの構成で十分)。円形の肘パーツに肘の形を任せると、**腕はほぼ 360 度回せる**。静止では伸ばし切った状態は使わないが、予備動作と反動のために広い可動域を用意する。 — [Let's create arms that move dynamically](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)
- [JP訳] marunaru: 肘丈の袖(袖が肘にかかる服)は技術的に高コストの衣装。連続した柄(チェック・花柄)は崩れやすい。 — [同上](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)
- [JP訳] saraemi: グルーで肘は滑らかに曲がるが、腕を上げ切るのは難しい。大きな動きにはパーツの切り替えが要りそう、という結論。 — [Live2D「グルー」の使い方(日本語)](https://saraemi.com/vtuber/2022/02/02/live2d_glue/)
- [JP訳] sonar(2021、初心者の反省記): 関節をある程度単純に動かすなら、原画の切り分けは球体関節式がほぼ最適。線画に不透明度の低い鉛筆風ペンを使ったら、動かした時にパーツの重なりが透けて見えた。大きく変形する所の線は色も質感も均一にする。 — [はじめてのLive2D後記 原画制作上の反省点(日本語)](https://note.com/sonar_pic/n/n4056a2a30363)
- [非Live2D] JonesHong(2026、自作の 2D パペット): 垂らした腕は肩・肘・手首の 3 本の骨で「数十度以内」だけ曲げ、関節の近くはメッシュを密にする。手を上げる・顔を覆う・腰に手、などの大きな動きはポーズごとに別の絵を作って差し替える(6 組)。**正面から描いた腕を画面上で 100 度以上回すと必ず板(cardboard)に見える**、が理由。手を上げた時は上腕を 0.55 倍に縮め、肘の支点も一緒に上へ動かす。 — [AI Can't Rig Live2D, Yet the Result Came Out Surprisingly Well(Step 5)](https://blog.joneshong.com/en/blog/axolotl-2d-playground/)
- [JP訳・出所に注意] 干物ひもの(Kanbutsu Himono、ハンドトラッキング用モデルの解説): 肘は蝶番で 1 方向に約 150 度しか動かないが、上腕が 360 度動くので Live2D 上では前腕も全方向に動かす必要があり、**肘 X・肘 Y の 2 パラメータ**が要る。肘の形は姿勢ごとに少しずつ違い、肘まわりのデフォーマとメッシュの多くは 4 パラメータに結び付く。角度が 0 度→360 度に飛ぶ所は 0.1 刻みのキーで裏回りを防ぐ。肘の内側の影は複製して前腕用と上腕用にクリップし、キーを打たないことで一瞬で消す。本人も「力技で効率は悪い」と書いている。 — 原文は作者の Patreon 記事([post 77940348](https://www.patreon.com/posts/77940348))。**今回は検索結果に出た第三者の保存サイト(pawchive.pw)の抜粋で読んだ。原記事が無料公開かどうかは未確認**なので、採用する時は作者の公開動画(ひものちゃんねる)で裏を取ること。

### Inferences
- 「肘の角度 × 何か」の 2 次元パラメータを英語の一般向けチュートリアルが扱うのは、ハンドトラッキング用の腕(Opal、干物ひもの)に限られる。普通の VTuber モデルでは肘は 1 パラメータ(または物理の出力)で、深い曲げは最初からトグルの別絵に逃がす、という分業になっている。
- 度数の目安をあえて拾うなら 3 点: 公式チュートリアルの腕は ±30 度、スキニングの既定は ±30 度(パス由来は ±45 度)、JonesHong は「数十度まで曲げ・100 度以上は差し替え」。どれも「1 枚の腕を安全に回せるのは数十度」という同じ範囲を指す。marunaru の 360 度は円の関節パーツを足した場合の話で、条件が違う。
- 「ひだで肘を隠す」を技として説明した資料は無いが、逆向きの助言(ひだの多い部分は曲げない・関節の近くに濃い影や柄を置かない)は複数ある。曲がる場所の絵を単純にする、が共通の考え方。

### Gaps
- 「N 度を超えたら 1 枚絵は破綻する」と度数で言う英語の Live2D 資料は見つからなかった。
- 肘の曲げで袖のしわ・たるみをどうキーに打つか(しわの線を別レイヤーにする、角度で不透明度を変える等)を説明した資料は英語では見つからなかった。
- 曲げた腕の絵に「途中で」差し替える(肘角度の途中で不透明度を切り替える)作例の手順は、ハンドトラッキングの「手が見つかった/見つからない」の切り替え(次々節)以外に見当たらない。

## 4. 肩と脇(腕を上げた時に袖を胴に付けたままにする、肩パーツ、胴メッシュ、クリッピング)

### Takeaway
肩の継ぎ目は「腕(または袖)を胴にグルーで結び、重みをなだらかに塗る」が最も多く、複製を不透明度 0 にして胴側のデフォーマに置く変形版も定番。加えて、体の向き・上下に合わせて肩そのものを上げ下げするキーと、襟などの下に隠すクリッピングや描画順が併用される。

### Cited Findings
- [EN動画] Opal Altalune: 肩のグルーの手順。胴に自動メッシュ(heavy)を作り分割を増やす→脇になる所で腕と胴の頂点が大きく重ならないよう少し動かす→腕の頂点を胴にコピーして結び直す→両方選んで Bind→重みの色が急に変わらないよう**なだらかに塗る**(肩がめり込むのを抑える)。服で隠れるなら細かく追い込まなくてよい。 — [Hand Rigging Part 4(15:02〜24:25)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN動画] Opal Altalune: **袖(T シャツの袖)も同じ方法でシャツの胴にグルーで結ぶ**。袖は別パーツのまま動きを見せつつ、胴の布には影響させない。袖の描画順は上腕より +1。袖にはワープを 1 つ付け、X に 3 キー(回さず外へ少し動かす)、Y に 3 キー(下げる時は少し下げ、上げる時は少しつぶす)。回転デフォーマでも作れるが、ワープの方が思い通りにできる。 — [同上(28:05〜35:21)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN動画] Opal Altalune: 肩の回転デフォーマは X に 3 キーで少しだけ動かす。上腕のワープは下端を持ち上げてつぶし、最後に下側の列を引いて前腕に届かせる。 — [同上(24:58〜28:05)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN掲示板] Altruistic_Parsnip11(2025): 腕レイヤーを複製し、自分自身とグルーで結ぶ。重みは全体を緑、肩だけ赤に塗る。赤い点のある側を胸のデフォーマに入れ、全キーで不透明度 0 にする。腕が胴から離れず、胴から伸びるようになる。 — [Help with arm rotation deformer error?](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/)
- [EN動画] AriaRinChan: オフショルダーのセーターは、腕と一緒に動かしたい部分だけを選んで複製(不透明度 0)と結び、複製を腕の回転デフォーマに入れる。反対側は複製をもう 1 枚作って同じことをする。 — [How to use glue: 2 methods(5:56〜8:08)](https://www.youtube.com/watch?v=qlPMEU4udO8)
- [EN動画] Vyris2D(2025): 肩は胴にグルーで留めてある。体を横に向ける時は、片方の腕を上へ動かし、反対向きでは少し内へ回して下げる。体の Y は、見上げる時に肩を下げて胸を上げ、見下ろす時に肩を上げて胸を下げる(実際の体の動きの誇張)。前のめりでは遠近で幅を広げ、のけぞる時は肩を少し小さくする。グルーが強すぎる所・1 か所だけ結んでいる所は後で直す、と本人が言っている。 — [Advanced Body Angles(4:09〜7:04、24:21〜24:53)](https://www.youtube.com/watch?v=I-GTExhIRjQ)
- [EN掲示板] 肩や上腕を襟などの手前パーツの下に隠したい時はクリッピングマスクを使う(質問者は円で継いだ腕と袖をグルーで結び、広い可動域のハンドトラッキングを作っている)。 — [what's the best way to hide this shoulder/arm in certain positions(2024、抜粋)](https://www.reddit.com/r/Live2D/comments/1gcrrfb/whats_the_best_way_to_hide_this_shoulderarm_in/)
- [EN掲示板] 大きな袖で体を横に向けると見苦しい、への回答。SoxtheGob: 回る間、腕は体の後ろか前に置いたままにする。Reuental_: 腕ごとに別の物理を付け、X に動くたび肘と肩から少し外へ流す(左右を鏡写しの同じ物理にすると羽ばたきに見える)。 — [Smooth sleeve ruffle x angle?(2025)](https://www.reddit.com/r/Live2D/comments/1p9o5d0/smooth_sleeve_ruffle_x_angle/)
- [公式] 胴 1 枚に首・右肩・左肩の 3 つのグルーを付けられる。 — [Glue](https://docs.live2d.com/en/cubism-editor-manual/glue/)
- [公式] ワープ(親)+回転(子)は肩すくめに向く。 — [Combination of Parent-Child Hierarchy](https://docs.live2d.com/en/cubism-editor-manual/combintion-of-parent-child-relation/)
- [JP訳] ささめた: 胴は肩パーツに重なる高さまで描く。 — [Sasame-style Live2D Part Separation Guide](https://note.com/sasametaru/n/n990a34a92d02?hl=en)
- [JP訳・出所に注意] 干物ひもの: 肩パーツを複製して腕側と胴側に分け、肩を囲む所だけ残して削り、2 枚をグルーで結ぶ。脇は普段隠れていて腕を上げると見える独立パーツ。肩の上下パラメータを腕の動きと物理で連動させる。体の揺れに合わせる「揺れ専用の肩パラメータ」は別にする(1 つにまとめると腕を下げた時に肩も下がり、物理で打ち消す手間が増える)。上腕を内へ動かす時は胸を内へ絞る動きを入れ、腕を手前に出す描画順の切り替えの違和感を減らす。 — 原文は作者の Patreon 記事([post 74648249](https://www.patreon.com/posts/74648249)、Pixiv Fanbox 記事の本人訳と明記)。**第三者の保存サイトの抜粋で読んだ。公開範囲は未確認。**

### Inferences
- 「袖を胴に付けたままにする」方法は 3 種類に分けられる: (a) 袖と胴の布をグルーで直接結ぶ(Opal)、(b) 不透明度 0 の複製を介して結ぶ(AriaRinChan、Reddit)、(c) 結ばずに重ねと描画順・クリッピングで隠す(Reddit)。(a)(b) は腕を大きく上げるほど布が引き伸ばされるので、重みをなだらかにするか、Reuental_ の言うように可動域の小さいモデルに限るのが安全。
- 胴のメッシュ側の準備(脇の位置に頂点を寄せる、分割を増やす)に触れているのは Opal だけ。他は腕側の操作だけで済ませている。
- 肩は「腕の回転の付け根」ではなく、体の向き・上下・傾きに応じて自分でも上下する部位として扱われている(Vyris2D、干物ひもの)。腕を上げる動きに肩の持ち上げを足すと、継ぎ目の伸びを減らせる、という設計。

### Gaps
- 「肩キャップ(shoulder cap)」を独立パーツにして継ぎ目を覆う、という英語の説明は見つからなかった(日本語由来の「円の関節」「肩パーツの複製」はある)。
- 腕を 90 度以上上げた時の脇の見せ方(脇パーツの形、いつ出すか)を英語で説明した資料は無い。chupuko は脇を独立レイヤーにしているが、リグの説明はまだ出していない。
- 胴のメッシュを腕の動きに合わせてどう変形するか(胸の横・肩の盛り上がり)の数値や手順は英語では見つからない。

## 5. 布としての袖(垂れる部分の物理、筒に見せない工夫、しわ、カフスと手の関係、手を袖に入れた差分)

### Takeaway
袖の「布らしさ」は、腕と同じ大きなデフォーマに入れた上で袖だけに小さなデフォーマと物理を足す、という二段構えで出すのが英語圏の説明の中心。カフスと手の関係は「前腕を手より手前に描画して手首の線を隠す」「袖の下の指まで描く」「継ぎ目は腕輪などで隠す」が出ているが、手を袖に入れた差分(萌え袖)の作り方を説明した資料は見つからなかった。

### Cited Findings
- [EN動画] Kuroama: 腕と袖は XY の動き用の大きなデフォーマ 1 つに一緒に入れ、それぞれに体 XY や物理用の小さなデフォーマを持たせる。腕のトグルを作る時は、将来の衣装を考えて互換性のある組み方にする。 — [Tablet Breakdown](https://www.youtube.com/watch?v=vWFv218cYk4)
- [EN動画] Kuroama: 腕が上か下かで物理が少し変わるので、ブレンドシェイプの重みで腕の物理を入れ替える。袖と腕はそれぞれ XY 用のワープを持つ。 — [Live2d Vtuber Arm Breakdown](https://www.youtube.com/watch?v=L0i7ESG9q8w)
- [EN動画] Yua Luna: 腕の物理。入力は体の Z を角度で 60、位置 X を 20、もう 1 つの位置を 80(同じ種類の入力は合計 100 にする)。振り子を 3 つ足し、出力に腕 Y1・Y2・Y3(腕全体・前腕・手首)を割り当てる。出力のスケールは控えめにして、上腕側だけ大きく動かした。指用は腕の設定を複製して出力だけ差し替える。振り子の数値は自動字幕が崩れていて読み取れない(0.8 前後に聞こえる)。 — [More Arm Movement & Physics(8:53〜12:13)](https://www.youtube.com/watch?v=yEtj3TCtd-8)
- [EN文書] Live2dTree: 腕の揺れは、脇・前腕の付け根・手の付け根の回転デフォーマにそれぞれ「腕の物理」「前腕の物理」「手の物理」の 3 キーを打ち、物理で動かす。 — [Live2D Tutorial - Live2dTree](https://live2dtree.com/tutorial)
- [EN掲示板] 服と素体は同じワープデフォーマに入れる(例: 胴とシャツ)。同じ動きをさせたまま、フリルやレースには追加のデフォーマを足す。 — [How to rig outfit on nude base?(2024)](https://www.reddit.com/r/Live2D/comments/1ecf3f4/how_to_rig_outfit_on_nude_base/)
- [EN掲示板] 大きな袖には腕ごとに別の物理を付け、外へ流れる動きで腕を腹から離す。 — [Smooth sleeve ruffle x angle?](https://www.reddit.com/r/Live2D/comments/1p9o5d0/smooth_sleeve_ruffle_x_angle/)
- [EN動画] Opal Altalune: 手首と手が接する所に黒い線が見える時は、前腕の全パーツの描画順を上げる(500 から 100 ずつ 2 回上げて消えた)。 — [Hand Rigging Part 4(0:54〜1:34)](https://www.youtube.com/watch?v=xsP0UGrX85I)
- [EN動画] Cutie Dragon: 袖の下側は独立パーツ。腕を上げた時に袖がずり上がるので、その下の指を描いておく。 — [Model Cutting Example(11:07)](https://www.youtube.com/watch?v=Cwr95PeUgUQ)
- [EN動画] Cutie Dragon: 長い袖の「描く腕」の差分は、追加の袖と手だけで作る(腕のほとんどが袖に隠れるので)。袖のワープの下に回転デフォーマを 1 つ入れ、**手がワープで伸び縮みしないよう守る**。素の腕なら前腕全体を回転デフォーマ 1 つで動かせる。袖はワープで変に歪むので丁寧に直す。 — [Cursor Tracked Drawing Arm(0:32〜5:35)](https://www.youtube.com/watch?v=7NyXRIaSLZs)
- [EN動画] Jueri Haan: カフスを袖から分けたのは、袖は動かしてカフスは動かさないため。 — [Beginner's Guide to Separating(9:58)](https://www.youtube.com/watch?v=rhDTAiIcyxU)
- [EN掲示板] 手袋の継ぎ目は腕輪の下に隠せる。手袋は手と前腕の両方にグルーで付けて真ん中で曲げる。 — [Would skinning be the best solution for this?](https://www.reddit.com/r/Live2D/comments/1oxuia0/would_skinning_be_the_best_solution_for_this_the/)
- [JP訳] めてねぇ(2021): 「手首を隠すパーツ」があると便利(手を返す時に陰影やグルーの継ぎ目を気にせず作れる)。陰影としわは減らす(いろいろな角度の変形がしやすい)。工数が増える物の 1 番目は「袖のある上着の衣装替え」。 — [Live2D Hand Tracking(#Live2DAdCal2021)](https://note.com/metenee_28/n/ncd00689b814d?hl=en)
- [JP訳] marunaru: 振袖・浴衣の袖、房飾りの付いた腕輪、ロリータ服の大きく開いた袖は、重力の表現が難しく高コスト。作るなら工数を多めに取るか、原画を複数用意して腕を切り替える。本人は浴衣・着物の時だけフェード切り替えにする併用をしている。体を覆うケープやストールは腕を上げないよう動きを制限して実現する。 — [Let's create arms that move dynamically](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)
- [公式] 互換性(グルーの効き)はパラメータでキーを打てる。 — [Glue](https://docs.live2d.com/en/cubism-editor-manual/glue/)

### Inferences
- 「筒に見せない」ための英語圏の手は、説明されている範囲では 4 つ: (a) 袖だけ別の物理で腕より遅らせる、(b) カフスを分けて袖だけ動かす、(c) 袖口をずり上げて下の手を見せる、(d) 体の向きで袖のワープを変える。垂れた袖の「下側だけ」を振り子で揺らす(上の縁は腕に固定)という分け方は、資料には明示されていないが (a) と AriaRinChan の「片側を固定して真ん中だけ動かす」グルーのコピー方式を組み合わせれば作れる。
- 手と袖の境目は、どの資料も「絵で隠す」に寄っている(描画順・腕輪・手首隠しパーツ)。変形で正確につなぐより安い、という判断。
- 干物ひもの系の精密な腕でも、袖付きの衣装替えは別枠の高コスト扱い。袖は腕の変形をそのまま受け継げない(布は腕と違う形に変わる)ことの裏返し。

### Gaps
- 萌え袖・手を袖に入れた差分(sweater paws / hand in sleeve)を別絵として用意する、という説明は英語では見つからなかった。近いのは Cutie Dragon の「長袖では袖と手だけの差分で腕を作る」と、Reddit の手のパック(セーター袖の長さを変えられると告知。作り方の説明は無し)。 — [Ultimate customisable hand pack!](https://www.reddit.com/r/Live2D/comments/1ndhaqd/ultimate_customisable_hand_pack/)
- 袖の物理の数値(振り子の長さ・揺れやすさ・反応速度など)を袖に絞って示した資料は無い。izelestia の「Sleeve Physics」回は字幕が取得できなかった(取得制限)。 — [Live2D Cubism Real Time #8 Sleeve Physics](https://www.youtube.com/watch?v=vYbVHGAANkk)
- animarts.studio の物理の数値表(Length 5〜40 など)は、項目名が Cubism の物理設定と一致せず、出どころも示されていないので不採用。 — [Understanding Live2D Physics](https://animarts.studio/blog/live2d-physics-hair-clothes-guide)
- 曲げた時の袖のしわを、線の出し入れや不透明度のキーで扱う手順は見つからなかった。
- カフスに手首をクリップする(手が袖からはみ出さないようマスクする)手順を英語で説明した資料は見つからなかった。

## 6. 腕ポーズの切り替え(数、切り替えの隠し方、「回すより描き直せ」)

### Takeaway
腕の差分は 2 つの主ポーズ+その使い回し、から多くて 6〜8 組まで。切り替えは不透明度のフェードが公式の標準だが重なりが透けるのが欠点で、実務では「両方の腕を同じ中間姿勢まで動かし、0.49 / 0.51 のキーで一瞬で入れ替える」「1 コマで入れ替える」など、動きの中に隠す方法が使われている。

### Cited Findings
- [公式] 腕が複数ある時は、切り替える腕ごとにパーツを分ける。モーションではパーツの表示を 100(出す)と 0(隠す)でキーを打つ。 — [Create Motion with Pose Switching](https://docs.live2d.com/en/cubism-editor-manual/change-pose/)
- [公式] クロスフェードで切り替えると、**肘の付け根と肩でテクスチャの重なりが目立つ**。対策は、重なる範囲をできるだけ減らす・重なるテクスチャの縁をぼかす(原画側)、重なりが減るよう変形する(モデリング側)。確認は、対象を不透明度 50% にして背景色を変える。 — [同上](https://docs.live2d.com/en/cubism-editor-manual/change-pose/)
- [EN動画] Opal Altalune(手が見つかった/見つからない、の切り替え): 上げた腕の組と下ろした腕の組(前腕と手)に、肘の位置で回転デフォーマを 1 つずつ付け、パラメータ 0・0.5・1 の 3 キーで**両方を同じ中間の姿勢まで回す**。不透明度は、上げた腕を 0 と 0.49 で 0、下ろした腕を 0.51 と 1 で 0 にする。0.49〜0.51 の間で入れ替わるので、動きの途中で一瞬だけ切り替わる。上腕と袖も各状態の組に同じ不透明度キーを打つ。手前に出す側は描画順を +100。 — [Hand Rigging Part 5 - Toggle And Flip(1:06〜12:23)](https://www.youtube.com/watch?v=IWSwFfBgzNM)
- [EN動画] Cutie Dragon: 描く腕のトグル。前腕を消すトグル(不透明度 0)と、描く腕を出すトグルを分ける(腕の道具が複数あるため)。上腕は共通で使い、描く腕用のワープを足す。そのワープは**先にトグルに 2 キーを打ち、トグルが 1 の時だけ**カーソル追従の形を作る(そうしないとトグルが切れている時も腕が動いて外れる)。 — [Cursor Tracked Drawing Arm(1:06〜7:45)](https://www.youtube.com/watch?v=7NyXRIaSLZs)
- [EN動画] Kuroama: 主な腕の差分は 2 つ(腕組み、右腕上げ)。そこからロリポップ・ハート・腕組みの衣装違いを作る。腕組みは腕上げのリグを使い回し、「アームロック」と組み合わせて XY の角度違いに対応する。 — [Live2d Vtuber Arm Breakdown](https://www.youtube.com/watch?v=L0i7ESG9q8w)
- [EN文書] Soulty(モデラー、2025 の投稿): 腕のトグルを増やすと腕パーツが増えて重くなるので、腕を使い回せるように分ける。トグル用に描くのは手だけで済む。グルーはトグルで切れる。前腕のフォルダは描画順グループにして、トグルの時に体の手前へ出すキーを打つ。 — [投稿の転載ページ(24vids)](https://www.24vids.com/video/multiple-arm-toggles-can-also-become-heavy-because-of-different-arm-parts-so-i-p-tw-1899398561097277927)(元は X の投稿。転載ページで本文と返信だけ確認)
- [EN掲示板] 2 キーのパラメータを作り、出す物は不透明度 100、出さない物は 0 にする(腕・服・小物をまとめたポーズ切り替え)。 — [Rigging Multiple Layers and Poses(2025)](https://www.reddit.com/r/Live2D/comments/1l17ak7/rigging_multiple_layers_and_poses/)
- [EN動画] Vyris2D: トグル用パラメータは最小 0・既定 0・最大 1。 — [How to Make Toggles in Live2D](https://www.youtube.com/watch?v=W60q-uqit6k)
- [EN動画] chupuko: 上腕と前腕を分けるのは腕のトグルを作る予定があるから。 — [vtuber model separation guide(25:06)](https://www.youtube.com/watch?v=WGpvSTThQUU)
- [EN文書] Hanacue(自作 VTuber の制作記の文字起こし): 腕と手の差分を 8 組描くのに 4 時間かかり、モデル全体の線画と同じ時間だった。初心者は差分ポーズを省くか後回しにするよう勧めている。 — [VTuber Model Drawing Process — Transcript(tubesum、第三者の文字起こし)](https://tubesum.app/v/how-i-made-myself-a-vtuber-part-1-drawing-the-model)
- [EN文書] 受注ページの値付け。Fish: 腕ポーズの追加は +50 ドルから。袖が複数ある腕ポーズは袖ごとに追加料金。shayaz: 腕/手の追加は 1 組 +20 ドルから。 — [VGen: Fish](https://vgen.co/Fish/service/vtuber-live2d-model-art-ready-to-rig/1cdb30ba-36a8-4ce2-af41-e9ff3e0f8862)、[VGen: shayaz](https://vgen.co/shayaz/service/-50-off-live2d-model-layer-separation/d7bf4e23-3888-4ece-8ac7-a8bb9453be0c)
- [JP訳] marunaru: 腕の表現は「フェードで切り替え」と「造形で動かす」の 2 つ。フェードは造形コストが低く複雑な袖にも対応できるが、腕が消えるのが見えて没入が切れやすく、差分の数だけイラストレーターの負担とパーツ・パラメータが増える(衣装替えのたびに全部要る)。造形は滑らかだがコストが高い。 — [Let's create arms that move dynamically](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)
- [JP訳] marunaru: 平面上で腕が体の前を回る動き(本人は「回転腕」、俗に「ワイパー」)は平たさが目立つ。手を体の反対側へ動かす(腕組み)時は違和感が少なく、同じ側で動かす(手を上げる)時に立体感が要る。対策は、前腕をできるだけ縮める伸縮パラメータを用意して回転の軌跡を小さくすること。 — [同上](https://note.com/marunaru82/n/n03aea05f41d0?hl=en)
- [非Live2D] JonesHong: 差し替えはクロスフェードにしない。手をポーズの方へ振り、振りの途中の 1 コマで入れ替え、新しい手が弾んで収まる。30fps でコマ送りし、入れ替えの前後に半透明の手が 1 コマも無いことを合格条件にした。フェードは 0.03 秒でもほぼ必ず半透明のコマが写る、が理由。ポーズは 6 組。カメラ追従では、小さな腕の動きはそのまま追い、上げた手はしきい値を超えて止まってから差し替える。 — [AI Can't Rig Live2D…(Step 5・Step 8)](https://blog.joneshong.com/en/blog/axolotl-2d-playground/)
- [EN掲示板] 腕の前腕と手だけを動かすポーズなら、モデルを切り抜いて見せる配信では、VTube Studio 側で付けた物でも腕があるように見せられる(抜粋)。 — [Arm help(2025)](https://www.reddit.com/r/Live2D/comments/1hwv5v9/arm_help/)

### Inferences
- 切り替えの隠し方は 3 通りに整理できる: (1) 不透明度のクロスフェード(公式。重なりが透ける)、(2) 両方の腕を共通の中間姿勢へ動かしてから狭い区間(0.49〜0.51)で入れ替える(Opal)、(3) 素早い動きの途中の 1 コマで入れ替える(JonesHong)。(2) と (3) は「同じ場所に同じ形が来た瞬間に替える」という同じ考え方で、フェードの弱点(2 本の腕が重なって見える)を避けている。
- 差分を増やすコストは絵の側(1 組 20〜50 ドル、8 組で 4 時間)に強く出る。だから上腕・袖を共通にして前腕と手だけ差し替える設計(Cutie Dragon、Soulty、Opal)が広く使われる。
- 「回すより新しい腕を描け」は、度数つきの格言としては英語の Live2D 資料に出て来ないが、同じ判断は Cutie Dragon(上げた上腕を別に描く方法)、saraemi(上げ切るには切り替え)、marunaru(難しい袖は切り替え)、JonesHong(100 度以上は差し替え)に共通している。

### Gaps
- 「典型的な腕トグルの数」を調べた統計や、リガーの料金表での標準数は見つからなかった。上の数字は個別の事例。
- まばたきに合わせて切り替えを隠す方法は、腕については見つからなかった(JonesHong は目の差し替えをまばたきで隠しているが、腕は「振り」で隠す)。
- pose3.json のフェード時間の既定値など、公式の切り替え時間の数字は今回確認できなかった(該当ページの取得に失敗)。
- Soulty の投稿は動画が本体で、分け方の具体(どこで切るか)は文字からは分からない。

## 7. 数字のまとめ(パラメータの範囲、キーの数、メッシュ密度)

### Takeaway
資料に出てくる数字は「腕の回転は ±30 度・3 キー」「物理用の出力は −1〜1・3 キー」「トグルは 0〜1・2 キー(一瞬で替えるなら 0.49 / 0.51)」にほぼ集まる。メッシュ密度の数字はスキニングの公式目安しか無く、関節は「密に」「きれいな三角形で」と言葉で済まされている。

### Cited Findings
- [公式] 腕用のパラメータ例は名前「Arm」、ID「ParamArm」、上げるだけなら 0〜30、下げる動きも入れるなら最小 −30・標準 0・最大 30。回転デフォーマにキーを打ち、30 で腕が上がるようにする。顔の傾きの例は片側 10 度。 — [4. Adding Body Movement](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- [公式] スキニングで回転デフォーマから自動生成されるパラメータは既定で −30〜30。変形パスから作った場合は既定で −45〜45。回転デフォーマ 1 つにつきパラメータ 1 つ。 — [Skinning](https://docs.live2d.com/en/cubism-editor-manual/skinning/)
- [公式] スキニングの釣り合いの目安: 自動メッシュの点間隔 100 で変形パス 3 点(等間隔)、または間隔 50 で 4 点。 — [Skinning](https://docs.live2d.com/en/cubism-editor-manual/skinning/)
- [公式] グルーの重みは 0〜100%。50% ずつなら結んだ頂点は両者の中間に来る。 — [Glue](https://docs.live2d.com/en/cubism-editor-manual/glue/)
- [公式] 重なりの確認は不透明度 50%。 — [Create Motion with Pose Switching](https://docs.live2d.com/en/cubism-editor-manual/change-pose/)
- [EN動画] Yua Luna: 物理で動かす追加の腕パラメータは −1〜1。腕用は 2〜3 個(Y1 腕全体・Y2 前腕・Y3 手首)、指用は 2〜4 個。各デフォーマに 3 キー(−1 で内へ/下へ、+1 で外へ/上へ)。物理は振り子 3 つ、入力は体 Z を角度 60・位置 20 と 80。無料版は回転デフォーマやパラメータの数に制限があるので、この追加は最後に回す。 — [More Arm Movement & Physics](https://www.youtube.com/watch?v=yEtj3TCtd-8)
- [EN動画] Opal Altalune: 手の位置 X・Y は −10〜10、各デフォーマに 3 キー。前腕の回転には X の ±5 に追加キー(計 5 キー)。描画順は既定 500、前腕は +200、袖は上腕より +1、トグルで手前に出す組は +100。トグルの不透明度キーは 0.49 と 0.51。メッシュは自動生成の heavy を使い、脇の所だけ分割を増やす。 — [Part 4](https://www.youtube.com/watch?v=xsP0UGrX85I)、[Part 5](https://www.youtube.com/watch?v=IWSwFfBgzNM)
- [EN文書] Live2dTree: 腕の角度用デフォーマは Angle X・Angle Y に各 3 キー。腕・前腕・手の物理用パラメータに各 3 キー。キャンバスは幅 3000px・高さ 5000px・300dpi 程度。 — [Live2D Tutorial - Live2dTree](https://live2dtree.com/tutorial)
- [EN動画] Vyris2D: トグルは最小 0・既定 0・最大 1。 — [How to Make Toggles in Live2D](https://www.youtube.com/watch?v=W60q-uqit6k)
- [EN文書] Lyss: キャラの高さ 4000〜6000px。 — [How to Prepare a PSD for Live2D Rigging](https://lyssstudio.ru/en/guides/how-to-prepare-psd-for-live2d-rigging)
- [JP訳] ささめた: キャンバス幅 4000〜6000px・高さ 6000〜8000px。 — [Sasame-style Live2D Part Separation Guide](https://note.com/sasametaru/n/n990a34a92d02?hl=en)
- [JP訳] めてねぇ(VTube Studio のハンドトラッキングの入力): 手の角度 X は −180〜0〜180(手のひらが正面で 0、内へ回して甲が見えると 180)。表と裏だけ使うなら ±150 で切り替えるのがちょうどよい。手の角度 Z(手首の傾き)も −180〜180。 — [Live2D Hand Tracking(#Live2DAdCal2021)](https://note.com/metenee_28/n/ncd00689b814d?hl=en)
- [非Live2D] JonesHong: 腕は 3 本の骨・関節付近を密に。上げた時の上腕の縮みは 0.55 倍。100 度以上の回転は差し替え。体の横曲げは ±5 度、ひねりは ±12 度で頭打ち。腕の前後の奥行きの追従は半分だけ使う。差し替えの検査は 30fps のコマ送り。 — [AI Can't Rig Live2D…](https://blog.joneshong.com/en/blog/axolotl-2d-playground/)
- [JP訳・出所に注意] 干物ひもの: 上腕の角度デフォーマは上腕 X・Y に各 2 キー(3 キーではない)で、対角は 180 度回した形。上腕の奥行きデフォーマは中央(腕を前に伸ばした状態)でほぼ円につぶし、周囲 8 点は 1 つ作って形をコピーする。回転は Shift で 45 度刻み。肘の可動は約 150 度。裏回りを避けるキーは 0.1 刻み。 — 原文は作者の Patreon 記事([post 116367145](https://www.patreon.com/posts/116367145)、[post 77940348](https://www.patreon.com/posts/77940348))。**第三者の保存サイトの抜粋で読んだ。公開範囲は未確認。**

### Inferences
- 腕 1 本の最小構成を資料の数字で組むと、回転デフォーマ 3 つ(肩・肘・手首)、それぞれ 3 キー、角度は ±30 度以内、継ぎ目はグルー 2 か所(肩・肘)、物理は振り子 3 つを 3 つの出力に配る、になる。トラッキング用の高可動の腕はここから X×Y の 2 次元(9 点)と補正キー(中間の ±5、0.1 刻み)へ増える。
- 描画順の差は小さくてよい(+1)場合と大きく取る(+100、+200)場合があり、資料では「隠したい相手との間に他のパーツが挟まるか」で使い分けている。腕を体の手前に出す切り替えは +100 単位。

### Gaps
- 標準パラメータ一覧の腕(ParamArmLA など)の公式の範囲は、今回ページを取得できず未確認。
- 腕・袖の自動メッシュのプリセット値(点間隔など)や、肘まわりの頂点数の目安を示した資料は無い。
- Yua Luna の振り子の数値は自動字幕が崩れていて確定できない。
- 英語の資料は総じて「見て直す」説明で、角度・キー数以外の数字(重なりの幅、袖の揺れ幅、物理の係数)はほとんど出てこない。数値の根拠が要る項目は、公式サンプルの実測か日本語側の資料に頼る必要がある。
