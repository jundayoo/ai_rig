# 腕以外の部位の Live2D 慣習(Part A)と、他ツール・文献の関節曲げの解き方(Part B)

調査日 2026-11-25。文章だけを読んだ(モデル・プロジェクトファイル・サンプルデータは落としていない、画像は写していない)。
各項目は「出典が言っていること(Cited Findings)」と「こちらの推測(Inferences)」を分けてある。
Part A = Live2D の話、Part B = 他ツールと文献の話。各見出しの頭に [Part A] / [Part B] を付けた。
質問の並びは依頼どおり(1〜3 が Part B、4 が Part A、5 が両方)。

---

## 1. [Part B] 1 枚絵(または重なる 2 枚)の手足を 0〜150° 曲げる時、Spine / Unity / Moho / Harmony の公式は関節まわりの頂点の並びとウェイトの落とし方をどう勧めているか

### Takeaway
公式が数字で言っているのは少ない。Spine は「曲がらない区間は片方の骨に 100%、関節の頂点だけ混ぜる・頂点は最少から・等間隔・左右対称・まっすぐな絵から始める」、Harmony は「関節ごとに半径(円)を持たせ、その円で関節に含める絵の範囲を決める」、Moho は「2 本の骨の間に円形の曲げ域を作る Smooth Joint」。どれも線形ブレンド(LBS)なので、大きく曲げると関節がつぶれる点は「頂点の置き方だけでは限界」と Spine 側が認めている。

### Cited Findings

**Spine(Esoteric Software)**
- Spine のウェイトは線形ブレンドスキニング(LBS)そのもの。公式は「skinning」の語を避けて「weights」と呼ぶ — [Spine User Guide: Weights](https://esotericsoftware.com/spine-weights)
- 腕の例: 上腕の形を保つには少なくとも 4 頂点を選んで全部上腕の骨に、前腕も同じ。そのあと肘(曲がる所)の頂点を決める。筒状なら頂点 2 個ずつの組で選べる — [Spine blog: Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)
- 手順は「動きの両端の頂点を 100% にしてから、間の頂点の配分を決める」。柔らかく曲げる最短手順は「半分を骨 A に 100%、半分を骨 B に 100% → 真ん中を箱選択 → Smooth を満足するまで押す」 — [Spine blog: Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)
- Smooth は選んだ頂点のウェイトを「辺でつながった隣」と平均する。押すほど広がる。広がった小さいウェイトは Prune で消す(頂点あたりの最大骨数と、しきい値の 2 つのスライダー) — [Spine User Guide: Weights](https://esotericsoftware.com/spine-weights)
- 確かめ方: 必要な角度より少し先まで曲げて(「脚なら少し折れるくらい」)直す所を目立たせる。片方の端で直したら反対の端も見て、戻って崩れていないか見る。両端が良ければ途中もたいてい良い — [Spine blog: Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)
- 骨を最大可動域まで動かす確認用アニメを流しながらウェイトを直すのを勧める — [Spine User Guide: Weights](https://esotericsoftware.com/spine-weights)
- 頂点は最少から始め、ウェイトを決めてから足す(足した頂点のウェイトは周りから自動で出る)。柔らかい曲げは「片側 4 頂点」でも作れる。等間隔(または比例間隔)のほうがよく変形する。地球の緯線・経線のような左右対称の並びが、両方向に同じように曲がる — [Spine blog: Mesh creation tips: vertex placement](https://esotericsoftware.com/blog/Mesh-creation-tips-vertex-placement)
- まっすぐな絵のほうが、すでに曲がった絵よりよく曲がる。絵は「曲げ範囲の真ん中」の形から始める(長い尻尾は細長い長方形で描く) — [Spine blog: vertex placement](https://esotericsoftware.com/blog/Mesh-creation-tips-vertex-placement) / [Spine User Guide: Weights](https://esotericsoftware.com/spine-weights)
- 頂点ごとに、効く骨 1 本につき頂点変換が 1 回増える(100 頂点 × 2 骨 = 200 回)。頂点は最少に、不要なウェイトは Prune — [Spine User Guide: Mesh attachments](https://esotericsoftware.com/spine-meshes)
- メッシュが自分に重なる時、どの三角形が上に描かれるかは「ウェイト一覧の骨の順番」で決まる(三角形ごとに一番ウェイトの大きい骨を見る)。これはアニメでキーできない — [Spine User Guide: Weights](https://esotericsoftware.com/spine-weights) / [Spine blog: Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)
- フォーラムの質問: 手首(45° くらいまで)は困らないが、肘・膝(ほぼ 180°)は曲げの外側が平らに伸びてしまう。回答(投稿者名は取れていない。「we」と書いているので Esoteric 側と見られるが未確認): LBS なので頂点の置き方でできることには限りがあり、十分曲げれば関節でつぶれる。対策は「関節に骨を 1 本足し、つぶれる頂点をその骨にウェイト付けして、その骨の拡大縮小で膨らませる。関節角度から自動で拡大縮小するコードも書ける」 — [Spine forum: Best practices for rigging mesh joints?](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)
- 同スレの利用者 Abelius の並べ方: 線画の太さを保つための「平行な 2 本の頂点列」+「2 本の骨の先端と根元が重なる関節の中心に 1 頂点」。太もも側・すね側それぞれに同じ並びを作る。すね(下側の手足)の絵は関節全体を覆うように描いてもらい、曲げた時に丸く見せる。曲げると内側の頂点は重なるので、先にウェイトを詰め、そのあとキーで頂点を動かす(本人は経験 5 か月と断っている。元は Take10 のチュートリアル) — [Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)
- 「重なる必要がある時は 2 枚に分けるのが一番」(スタッフ Erikari)。分けた上で、上腕の下に線だけの当て布(lines patch)を敷いて、回した時に線画が欠けないようにする — [Spine forum: Bending Limb While Keeping Outline](https://en.esotericsoftware.com/forum/d/14186-bending-limb-while-keeping-outline-skin-compatible)
- IK は 1 本か 2 本の骨まで(3 本以上は非対応)。曲がる向きの指定、伸び(Stretch)、縮み(Compress)、伸びきる直前の急な動きを抑える Softness、FK との Mix がある — [Spine User Guide: IK constraints](https://esotericsoftware.com/spine-ik-constraints)

**Toon Boom Harmony**
- Bone デフォーマは「1 枚の絵の腕を、上腕と前腕を別レイヤーに描かずに関節で曲げる」ためのもの。骨の点は最初と最後を除いて全部「半径(円)」を持ち、その円で「絵のどこまでを関節に含めるか」を決める。円が関節をちょうど覆うように半径を合わせる — [Harmony 22: How to Use Deformers](https://docs.toonboom.com/help/harmony-22/premium/getting-started/deformation.html)
- Bone ノードの設定値: Radius(関節の大きさ)、Bias(関節の丸さ・なめらかさ)、Length。影響域は楕円で、横(Transversal)半径の既定 2、縦(Longitudinal)半径の既定 0.25、境界の外側にフェード幅 — [Harmony 22: Bone Nodes](https://docs.toonboom.com/help/harmony-22/premium/reference/node/deformation/bone-node.html)
- Game Bone(ゲームエンジン向け)には Bias と影響域がなく(影響は無限固定)、関節の折れ目は少し丸くなる — [Harmony 22: How to Use Deformers](https://docs.toonboom.com/help/harmony-22/premium/getting-started/deformation.html) / [Harmony 20: About Regions of Influence](https://docs.toonboom.com/help/harmony-20/premium/deformation/about-region-influence.html)
- 柔らかい部位(髪・胴・ゴムホース風の手足)は Curve、マント・肩・あごなど流れる形は Envelope を使い分ける — [Harmony 22: How to Use Deformers](https://docs.toonboom.com/help/harmony-22/premium/getting-started/deformation.html)

**Moho**
- 「Create Smooth Joint For Bone Pair」は 2 本の骨の間に円形の域を作り、その中で絵を最小のゆがみで曲げる。塗りの絵(ビットマップ)でよく効くが制約が多い(骨 2 本の組だけ) — [Moho forum t=36269](https://lostmarble.net/forum/viewtopic.php?t=36269) / [Moho forum t=30323](https://lostmarble.net/forum/viewtopic.php?t=30323)
- 既定の Flexi-binding は全部の骨が全体に効き、効きは骨の強さ(bone strength)と距離で決まる。画像レイヤーには向く(効きが局所的すぎて破れて見えるのを防ぐ)が、制御しにくいので、選んだ骨だけに限る・関節の所だけ Point binding で固定する、と組み合わせる利用者が多い。Point binding は 1 点が 1 本の骨にしか付かず、効きの量は決められない — [Moho forum t=36269](https://lostmarble.net/forum/viewtopic.php?t=36269) / [Moho forum t=30323](https://lostmarble.net/forum/viewtopic.php?t=30323)

**Unity 2D Animation**
- Skinning Editor の道具は、自動ジオメトリ(輪郭の細かさ・アルファしきい値・分割の 3 スライダー)、自動ウェイト、ウェイトのスライダーとブラシ、Smooth、Normalize、スプライトごとの「効く骨の一覧」。骨の Depth 値で、その骨が効く頂点の描画順(手前・奥)が決まる — [Unity 2D Animation 10.1: Editor tools and shortcuts](https://docs.unity3d.com/Packages/com.unity.2d.animation@10.1/manual/SkinEdToolsShortcuts.html) / [Actor skinning and weighting workflow](https://docs.unity3d.com/Packages/com.unity.2d.animation@10.1/manual/CharacterRig.html)

**文献(ウェイトの条件)**
- LBS の式は v' = Σ w_ij T_j v。ウェイトは 0 以上・合計 1 が普通の条件。ハードの都合で 1 頂点あたり 0 でないウェイトは 4 本までとすることが多い(ツールの要約機能で抜いた内容。原文未照合) — [SIGGRAPH 2014 Course "Skinning" Part I: Direct methods](https://skinning.org/direct-methods.pdf)
- Bounded Biharmonic Weights が満たすべきとした性質: なめらかさ、非負、形に沿うこと(shape-aware)、合計 1、局所性と疎さ、余計な極大がないこと。負のウェイトや余計な極大は直感に反する動きになる。ハンドルで C1、ほかは C∞。点・骨・ケージを混ぜて使え、2D の画像領域(Ω⊂R²)にもそのまま使える。計算はバインド時に 1 回 — [Jacobson et al. 2011, Bounded Biharmonic Weights](https://igl.ethz.ch/projects/bbw/bounded-biharmonic-weights-siggraph-2011-jacobson-et-al.pdf)

### Inferences
- (計算)LBS で 2 本の骨に 50:50 の頂点は、関節からの距離が cos(θ/2) 倍に縮む。90° で 0.71、120° で 0.50、150° で 0.26。つまり 150° まで曲げるなら、混ぜる頂点は「関節の軸の上(距離ほぼ 0)」に置くか、混ぜる幅を狭くするか、補正を足すかの 3 択になる。Abelius の「関節の中心に 1 頂点」「平行な 2 列」はこの理屈に合う。
- 「何周の辺ループか」「混ぜる幅は手足の幅の何倍か」を数字で書いた公式文書は、今回読んだ範囲には無い。読み取れる目安は (a) 曲がらない区間は 100%(Spine)、(b) 関節を覆う円の半径 ≒ 手足の幅の半分〜関節の見た目の大きさ(Harmony の半径、Moho の円形域)、(c) 頂点は片側 4 個程度から(Spine)。
- 軸(ピボット)の位置を「外側の縁か中心か」で明言した公式は無い。カットアウトの円関節(質問 2)は円の中心 = 手足の中心線上。Spine の例も骨の先端・根元(中心線上)に頂点を置いている。外側の縁に置く案は出典で確認できなかった。
- 内側の重なりは「消す」のではなく「描画順で隠す」のが各ツールの共通解(Spine = 骨の順、Unity = 骨の Depth、2 枚に分ける = レイヤー順)。自作ランタイムでも、1 枚メッシュなら三角形の並べ替えの決まりが要る。
- Harmony の Bias(関節の丸さ)は、ウェイトの落ち方の鋭さを 1 つの数字で持つ設計と読める。自作でも「半径」と「丸さ」の 2 つを関節ごとに持てば、頂点ごとのウェイト塗りを省ける。

### Gaps
- Unity の公式マニュアルに、肘・膝の頂点の置き方やウェイトの幅の数字は見つからなかった(道具の説明だけ)。Unity のブログ・サンプルの解説は未取得。
- Moho の公式マニュアル本文(Smooth Joint の設定手順・骨の強さの値)は取れなかった(フォーラムの発言だけ)。発言者名は未確認。
- DragonBones の公式ドキュメントは接続できず未確認。
- Spine の tips ページ(#4 shoulder など)は画像と GIF が中心で、文章として読めなかった。
- 「0〜150°」という角度を名指しした推奨は、どの出典にも無い。

---

## 2. [Part B] カットアウトアニメの関節の決まり(軸で丸く重ねる)の正確な作り方は。内側の重なり・折れ、外側のふくらみを各ツールはどう避けているか

### Takeaway
基本形は「2 つの部品の端を同じ円にして重ね、回転の軸を円の中心に置く」。こうすると何度回しても隙間が開かない。欠点は関節が丸く見えること。丸くしたくない時は、部分だけ円にする・角で合わせる形があるが、可動域が狭くなり角度ごとの差し替え絵が要る。1 枚メッシュの場合は、内側は描画順で隠し、外側のつぶれは追加の骨か補正で戻す。

### Cited Findings
- デジタルカットアウトの関節は 3 種。(1) 重なる 2 つの円の関節: 回転軸が円の中心なので関節が決して割れない。後処理が要らず一番広く使われる。欠点は関節の丸みがはっきり見えること。(2) 円が手足の面の一部だけを占め、残りは非対称にする変形: より自然に見えるが、可動域がずっと狭く、角度ごとに部品の状態を複数持つことが多い。(3) 円を使わない角の関節: 部品が 1 点で会うだけ。部品の状態を複数持つ必要があり、曲げると手足が短く見えるので長さの補正も要ることがある — [Adobe Community: Types of joints used in digital cutout animation](https://community.adobe.com/questions-540/types-of-joints-used-in-digital-cutout-animation-106544)
- Toon Boom 公式の動画「The Circular Joint」の章立ては「関節用の円を描く → その円を前腕にコピー → 円で切り抜く → 軸(ピボット)を決める」(検索結果の章見出しだけ確認。動画本体は未視聴) — [Toon Boom Tip Of The Week - The Circular Joint (Part 1)](https://www.youtube.com/watch?v=elAA79pZRMs)
- 関節に重なるリボンなどの部品があると、関節のぎこちなさが目立たない。網タイツや市松模様など、関節に模様がかかる絵は動かしにくく、無地で単純な関節が動かしやすい — [CLIP STUDIO TIPS: Dividing character parts in Live2D](https://tips.clip-studio.com/en-us/articles/2684?org=1)
- Spine で 2 枚に分ける場合、下側の手足の絵を関節全体を覆うように描くと、曲げた時に丸く見える — [Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)
- Spine で線画つきの腕を分ける場合、上腕を上下で挟む: 上に「つながった時・重なった時に見えるべき線つきの腕」、下に「線だけの当て布」。回して線の無い所が見える時だけ当て布が見える — [Spine forum 14186](https://en.esotericsoftware.com/forum/d/14186-bending-limb-while-keeping-outline-skin-compatible)
- Harmony の Bone デフォーマは関節ごとに円(半径)を持つ。円が関節を覆うように合わせる。Game Bone は折れ目が少し丸くなる — [Harmony 22: How to Use Deformers](https://docs.toonboom.com/help/harmony-22/premium/getting-started/deformation.html)
- Moho の Smooth Joint も「2 本の骨の間の円形の域」で曲げる — [Moho forum t=36269](https://lostmarble.net/forum/viewtopic.php?t=36269)
- 1 枚メッシュで外側が平らに伸びる(肘が出ない)問題への Spine 側の答えは「関節に骨を足して拡大縮小で膨らませる」 — [Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)
- 自己重なりの描画順は Spine = ウェイト一覧の骨の順、Unity = 骨の Depth — [Spine User Guide: Weights](https://esotericsoftware.com/spine-weights) / [Unity 2D Animation: Editor tools](https://docs.unity3d.com/Packages/com.unity.2d.animation@10.1/manual/SkinEdToolsShortcuts.html)
- 文献側: LBS は曲げで関節の断面が減る(elbow collapse)。デュアルクォータニオン(DQS)はそれを消すが、関節近くの頂点が全部「関節 1 点」を中心に回るので外にふくらみ(joint bulging)、曲げの内側に折り目を作れない。LBS は膝を折り込みすぎる — [Le & Hodgins 2016, Optimized Centers of Rotation](https://studios.disneyresearch.com/wp-content/uploads/2020/04/Real-time-Skeletal-Skinning-with-Optimized-Centers-of-Rotation.pdf)

### Inferences
- 円関節の作図(出典の記述を幾何に直したもの): 手足の幅を W とすると、軸 P を中心線上に置き、上の部品の下端と下の部品の上端を、どちらも P を中心とした半径 W/2 の半円で閉じる。2 つの半円は同じ円なので、下の部品を P まわりに何度回しても輪郭は同じ円の上を滑り、隙間は出ない。塗りが同じ色なら継ぎ目も見えない。線画がある場合は、どちらかの線を関節の内側で消すか、当て布(Spine の lines patch)が要る。
- 0〜150° で円関節が破綻しない条件は「上の部品が、円の外で下の部品の回転範囲に入る所に出っ張りを持たないこと」。出っ張り(袖口・肘当てなど)があると (2) の部分円型になり、角度ごとの差し替えか補正が要る。
- 外側のふくらみは 2 枚重ねの円関節では出ない(円のまま)。出るのは 1 枚メッシュを回転の混ぜ方(DQS 風)で曲げた時。逆に LBS 風だとつぶれる。2D で「円関節 + 関節の近くだけ少し混ぜる」構成は、両方の欠点を小さくできる。
- 内側の折れは、2 枚重ねなら描画順で隠れて見えない。1 枚メッシュなら、内側の頂点を関節の軸に寄せて(固定して)面積をゼロに近づけるか、三角形の描画順を骨で決める必要がある。

### Gaps
- カットアウトの教科書(紙の本)の定義は確認していない。円関節の出典は Adobe コミュニティの投稿 1 件と、Toon Boom の動画の章見出しだけ。
- 「重なりを円の半径の何 % 塗り足すか」という数字は出典に無い。
- After Effects(Duik・パペットツール・RubberHose)の関節の扱いは未取得(Duik のガイドは本文が取れず、Adobe のヘルプも取れなかった)。

---

## 3. [Part B] 補正の仕組み(角度ごとの補正キー、Smart Bones、pose-space deformation)には何があり、1 関節あたりの補正キーは何個が普通か

### Takeaway
補正は 3 系統: (a) 角度に連動して形を上書きする(Moho Smart Bones、Spine の deform キー、Live2D のキーフォーム、3D の corrective shape / PSD)、(b) 補助の骨を足して角度で動かす(helper / corrective joint)、(c) 混ぜ方そのものを変える(DQS、回転中心の最適化)。「1 関節あたり何個」を決めた出典は無く、言い方は「必要なだけ」「1〜2 個」「数を少なく」。

### Cited Findings
- Pose Space Deformation(Lewis ら 2000): SSD(=LBS)は変形が決まった部分空間に限られ、肩や肘では望む形がその空間に無いので「ウェイトをいくら直しても良くならない」。特徴的な欠陥が collapsing joint。前腕のひねりは 180° で完全につぶれる。PSD は、ポーズを作る → その形を彫り直す → 元との差(デルタ)を局所座標で保存 → ポーズ空間で散布データ補間(ガウスの放射基底、落ち方 σ を作り手が決める)する。肘は「骨の枠は 2 つだが関節角は 1 つ」= 1 次元のポーズ空間。足りなければポーズを追加で彫る。既存のソフトの上にかぶせて使える — [Lewis, Cordner, Fong 2000, Pose Space Deformation](https://www.cs.toronto.edu/~jacobson/seminar/lewis-et-al-2000.pdf)
- corrective shape は、極端なポーズでの変形を直すブレンドシェイプで、関節の回転に合わせて自動で効く。肩・股・肘・膝など効く所に絞り、数は少なく保つ(1 個ごとにコストがある)。安いキャラは代わりに補助の関節を使う — [nhance: Corrective Shapes(用語集)](https://nhance-school.com/tools/glossary/corrective-shapes)
- 補助関節の実例: 補助関節を主の曲げ関節(肘・手首・膝)で駆動する。肘・膝の内側の折れ目には関節を 3 個置いて押し出す。ブレンドシェイプのほうが結果は良いが、手間と人手が要る。ゲームでは 1 頂点あたりの骨は 4 本が普通(動画の例は 8 本) — [3dFiggins: Corrective Joint Rigging Setups](https://www.3dfiggins.com/writeups/corrective/)
- 補助の骨は、大きなひねり・曲げを複数の骨に分けて体積の減りを抑える。上腕と前腕に計 4 本足せば普通は足りる(ひねりの話) — [Le & Hodgins 2016](https://studios.disneyresearch.com/wp-content/uploads/2020/04/Real-time-Skeletal-Skinning-with-Optimized-Centers-of-Rotation.pdf)
- 混ぜ方の比較: LBS = 曲げでつぶれ(ほぼ 180° で顕著)、ひねりでキャンディ包み。DQS = その 2 つは消えるがふくらむ。回転中心を頂点ごとに前計算する方法は両方を抑え、実行時は「回転中心に LBS 1 回 + クォータニオンの混合 1 回」。関節のつぶれはキャンディ包みほど目につかない。布のような平らな物は LBS のほうが伸びが少なく自然 — [Le & Hodgins 2016](https://studios.disneyresearch.com/wp-content/uploads/2020/04/Real-time-Skeletal-Skinning-with-Optimized-Centers-of-Rotation.pdf)
- Moho Smart Bones: 骨を選び、その骨用のアクションを作り、中で絵を好きに動かしておくと、その骨を動かすたびに同じ動きが再生される。売り文句は「関節がゆがまずに曲がる」 — [Moho: Features](https://moho.lostmarble.com/pages/features)
- Moho の利用者は Smart Bones と補間ターンを多用するなら Point / Region binding を選ぶ、と言う — [Moho forum t=30323](https://lostmarble.net/forum/viewtopic.php?t=30323)
- Spine: 変形はほぼ全部ウェイトでやり、deform キーは「まれに、控えめに」。ウェイトで足りない特定のポーズにだけ「1〜2 個」使うのは理にかなう。理由: deform キーはメッシュ全頂点をまとめてキーする、キー 1 個が「頂点 × 効く骨の数」の位置を持つ(40 キー × 100 頂点 × 4 骨 = 16,000 個)、補間は必ず直線 — [Spine blog: Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows) / [Spine User Guide: Mesh attachments](https://esotericsoftware.com/spine-meshes)
- Spine の骨による補正: 関節に骨を足して拡大縮小、角度からコードで自動化 — [Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)
- Live2D の同種の仕組み: キーフォーム間は線形補間なので、ワープやアートメッシュを大きく回すと途中が縮む。形を変えずに回すなら回転デフォーマ。拡張補間(Cubism 4.0〜)はキーの間を円・曲線の軌道にし、軌道上にキーを自動で足して実行時は線形で再現する。点数が多いほどなめらかだが、2 パラメータを掛けると点数が掛け算になる — [Live2D: デフォーマについて](https://docs.live2d.com/cubism-editor-manual/deformer/) / [Live2D: 拡張補間](https://docs.live2d.com/cubism-editor-manual/extended-interpolation/)
- カットアウトでは、円でない関節は「角度ごとに部品の状態を複数」持つ — [Adobe Community: Types of joints](https://community.adobe.com/questions-540/types-of-joints-used-in-digital-cutout-animation-106544)
- ARAP(五十嵐ら 2005): 骨も FFD も作らず、三角形メッシュの数頂点をハンドルとして動かし、残りは「各三角形のゆがみを最小」にして解く。回転を決める段と大きさを直す段の 2 段の閉形式で、2 次の誤差なので連立一次方程式になり、実時間で動く — [As-Rigid-As-Possible Shape Manipulation](https://www-ui.is.s.u-tokyo.ac.jp/~takeo/research/rigid/index.html)

### Inferences
- 肘・膝は関節角 1 個の 1 次元なので、補正キーは「0°(補正なし)・途中 1 個・最大 1 個」の 2〜3 個で足りる場面が多いはず(PSD の「必要なら足す」、Spine の「1〜2 個」、Live2D のキー 3 点という言い方からの推測。数を決めた出典は無い)。
- 0〜150° のように広い場合、線形補間のままだと途中が縮むので、補正キーの間は「骨の回転で運んだ上にデルタを足す」形(PSD と同じ: デルタは骨の局所座標で持つ)にするのが筋。Live2D の拡張補間が「軌道上にキーを焼く」のは同じ問題の別解。
- 自作ランタイム向けの安い順: (1) 2 枚重ね + 円関節(補正なし)、(2) 関節に補助骨 1 本 + 角度連動の拡大縮小、(3) 角度連動のデルタ(補正キー 2〜3 個)、(4) 混ぜ方を回転ベースに変える。ARAP は補正ではなく「ウェイト無しで曲げる」別ルートで、関節の位置を決め打ちできない(折れ目の場所がハンドル任せ)ので手足の肘には向きにくい。

### Gaps
- Moho Smart Bones で肘・膝に何フレーム・何度ごとにキーを置くかの公式の数字は取れなかった(動画チュートリアルが中心で本文なし)。
- 「1 関節あたりの補正キーの標準個数」を明記した出典は見つからなかった。
- skinning.org の講義ノートは要約ツール経由で読んだので、細部(節番号など)は原文未照合。

---

## 4. [Part A] Live2D の腕以外の部位(首・胴・呼吸・肩・胴の服・髪・脚)の、部位ごとのデフォーマ種別・階層・分割数・パラメータ範囲・キー数・失敗と直し方

### Takeaway
公式が数字で決めているのは「変換の分割数は通常 5×5、ベジェは 2×2〜3×3」「体の回転 X/Y/Z は −10〜10、呼吸は 0〜1、髪揺れは −1〜1、肩すくめは −10〜10」「親子の 4 つの組み合わせの向き不向き」まで。体を回転とワープのどちらで作るか・何段にするかは公式に決まりが無く、作り手で割れている。脚は標準パラメータ自体が無い。

### Cited Findings

**全部位に共通の公式ルール**
- 変換の分割数(横×縦)は多いほどデフォーマの形に沿うが重くなる。通常は 5×5。ベジェの分割数(動かせるコントロールポイントの区切り)は通常 2×2〜3×3 — [Live2D: ワープデフォーマ](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 編集レベルは 3 段。1 = 分割点だけ(細かい調整)、2 = 標準、3 = 1×1 の外枠(大まかな編集) — [Live2D: ワープデフォーマ](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- Cubism 5.3 でベジェ変形が改善。変換の分割数 ÷ ベジェ分割数が 2 以上の整数なら、リセット後に手で戻してもほぼ元の形に戻る(それ以外は少し崩れることがある)。3.3 以降は台形に倒した時の直線のひずみが直っている — [Live2D: ワープデフォーマ](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 親子の 4 組: ワープ親+ワープ子 = よく使う(眉・目)。回転親+ワープ子 = 回しながら形を変えられる、首などに役立つ。回転親+回転子 = 足や腕の関節のつながり。ワープ親+回転子 = 子の回転デフォーマとその中身は「変形されず、移動と回転だけ」される、呼吸や肩すくめに便利 — [Live2D: 親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)
- 親がワープの時は、子がはみ出さないようにするのを勧める(親が回転ならはみ出して構わない)。計算量の目安: 範囲内 1 点 = 1、範囲外 n 点 = 4 + 2n。40 点中 1 点はみ出しで 45(13% 増)、10 点はみ出しで 54(35% 増)。「はみ出た子を基準にワープデフォーマを広げる」で自動拡張でき、その時は外側に変換の分割数が増える(既存の動きは保たれる) — [Live2D: 親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)
- 大きく回す物をワープやアートメッシュの線形補間で作ると途中が縮む。形を保って回すなら回転デフォーマ — [Live2D: デフォーマについて](https://docs.live2d.com/cubism-editor-manual/deformer/)
- 1 つのデフォーマに割り当てるパラメータは基本 2 つまで(どうしても必要なら 3 つ)、4 つ以上は負荷がかかるので非推奨、と公式が言っている(と記事が紹介。公式ページは未照合) — [白い鴉: 体の回転 X・Y・Z の手順(2026 年版)](https://shiroikarasu.net/live2d-body-angle-x-y-z-movement-guide-2026/)
- 作り手の目安: ベジェ分割は縦長の物 2×3、横長 3×2、縦横同じくらい 2×2 か 3×3。変換の分割数は既定の 5×5 で足りる — [進藤まゆり: Live2D モデルを作ろう④](https://mayurishindoh.com/9026-2/)
- 使い分けの一般則: ワープ = 顔の輪郭・髪の毛先・体の厚み。回転 = 首・腕・脚など支点がある関節。基本形は回転を親、ワープを子(回転で大きく動かしたあと、子のワープで付け根の伸びなどを直せる)。細かく動く所(顔・髪の毛先)だけ分割数を多めにし、全部を最大にはしない — [白い鴉: デフォーマの使い方](https://shiroikarasu.net/live2d-deformer-guide/)
- 崩れた時に疑う順: (1) デフォーマの外へのはみ出し(髪の毛先・フリルなど細長い部品で多い。デフォーマは余裕を持って大きめに)、(2) 親子関係、(3) 順番、(4) 分割数の不足(カクつく) — [白い鴉: デフォーマの使い方](https://shiroikarasu.net/live2d-deformer-guide/)
- 素材分け: 大きく動く部分・他の部品が動くと見えてくる部分は、あらかじめ多めに描き足す。細かく分けるほど質は上がる — [Live2D: 素材分けについて](https://docs.live2d.com/cubism-editor-manual/divide-the-material/)

**標準パラメータ(公式の表)** — [Live2D: 標準パラメータリスト](https://docs.live2d.com/cubism-editor-manual/standard-parametor-list/)

| 名前 | ID | 最小 / 既定 / 最大 | 備考(公式) |
|---|---|---|---|
| 角度 X・Y・Z | ParamAngleX/Y/Z | −30 / 0 / 30 | もっと振り向かせるなら −45〜45 など |
| 体の回転 X・Y・Z | ParamBodyAngleX/Y/Z | −10 / 0 / 10 | X = +で画面の右を向く、Y = +で上に動く、Z = +で右に傾く |
| 呼吸 | ParamBreath | 0 / 0 / 1 | +で息を吸う |
| 髪揺れ 前・横・後 | ParamHairFront/Side/Back | −1 / 0 / 1 | 通常は物理演算で動かす |
| 髪揺れ ふわ(任意) | ParamHairFluffy | −1 / 0 / 1 | +で外に広がる |
| 肩すくめる(任意) | ParamShoulderY | −10 / 0 / 10 | +ですくめる |
| 胸揺れ(任意) | ParamBustX / ParamBustY | −1 / 0 / 1 | |
| 全体の左右・上下(任意) | ParamBaseX / ParamBaseY | −10 / 0 / 10 | |

- 同じ表に脚のパラメータは無い。グループ ID として ParamGroupLegs / LegL / LegR、揺れ ParamGroupSway、髪 ParamGroupHair があるだけ — [Live2D: 標準パラメータリスト](https://docs.live2d.com/cubism-editor-manual/standard-parametor-list/)

**部位別の表(出典がある所だけ)**

| 部位 | デフォーマと階層 | 分割数 | パラメータ・キー | 出典 |
|---|---|---|---|---|
| 頭の傾き(角度 Z) | 頭の部品をまとめて回転デフォーマ。位置はあご | — | キー 3 点。公式の例は片側 10° | [Live2D チュートリアル 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/) |
| 同上(作り手) | 回転デフォーマの中心は鼻と口の間 / あごの中央 | — | ±30 で ±20〜30°(付けすぎると怖い) | [伊糖だねこ](https://note.com/itodaneko/n/ne0c746dac25a) / [さらえみ](https://saraemi.com/vtuber/2021/10/07/live2d_face_z/) |
| 首 | 回転(親)+ワープ(子)が向く | — | — | [Live2D: 親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/) |
| 首(作り手) | 回転デフォーマ 2 個(胴側に 1、顔と首の付け根に 1) / 「首の曲面」ワープを足す | — | — | [ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544) / [伊糖だねこ](https://note.com/itodaneko/n/ne0c746dac25a) |
| 首と胴のつなぎ | グルーで頂点を吸着。胴に対して首・右肩・左肩の 3 か所に設定できる。重みは 0〜100%(A 100% なら B が伸びる、50% なら中間) | — | — | [Live2D: グルー](https://docs.live2d.com/cubism-editor-manual/glue/) |
| 胴(体の回転 Y・Z、公式) | 全身を入れたワープ 2 段。小さい方に上下(Y)、大きい方に傾き(Z)。頭や髪が先にデフォーマに入っているので、空のデフォーマを作ってから中に入れる | — | 各キー 3 点。傾きは横滑りでなく弧にする | [Live2D チュートリアル 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/) |
| 胴(体の回転 X/Y/Z、作り手 A) | 胴・右腕・左腕・服(部品ごと)・足それぞれに「曲面」ワープ → 全部を体の回転 X に結ぶ。Y 用ワープの中に全部、Y を Z 用ワープの中に入れる | Y・Z とも ベジェ 2×3 / 変換 5×5 | −10 / 0 / 10 の 3 点。X は胴を基準に湾曲させ他を沿わせる | [進藤まゆり④](https://mayurishindoh.com/9026-2/) |
| 胴(作り手 B) | Z = 全部品を含むワープ。先に顔と髪を回転デフォーマに入れる(入れないと Z でつぶれる)。X/Y = 上半身全部のワープ。腕は先に回転デフォーマへ(入れないと変形してずれる) | — | X・Y を作ったら四隅を自動生成 | [CGBox: 体の回転 XYZ](https://cgbox.jp/2020/05/12/live2d-body-xyz/) |
| 胴(作り手 C) | 腰から順に入れ子。上半身の回転デフォーマをへそ(腰)に置き、腕・首も中に入れる。その下に上半身・首・スカートの「曲面」ワープ | — | — | [ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544) / [伊糖だねこ](https://note.com/itodaneko/n/ne0c746dac25a) |
| 呼吸 | 下半身以外を全部入れたワープ 1 個 | ベジェ 2×3 / 変換 5×5 | キー 2 点(0 と 1)。1.0 で胸を中心に上半身を外へふくらませる | [進藤まゆり④](https://mayurishindoh.com/9026-2/) |
| 呼吸・肩すくめ(公式の向き) | ワープ(親)+回転(子): 中の回転デフォーマは変形されず移動・回転だけ | — | 呼吸 0〜1、肩 −10〜10 | [Live2D: 親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/) |
| 肩(体の回転に連れる) | 体の回転 Y で下に動く時は肩を少し外へ拡大、上の時は少し縮小。前後に倒す時は肩を前に倒す意識 | — | — | [CGBox: 体の回転 XYZ](https://cgbox.jp/2020/05/12/live2d-body-xyz/) |
| 胴の服・胸・ネクタイ・スカート | 部品ごとにワープで囲む(服は部品が分かれていればそれぞれ) | — | 体の回転に結ぶ | [進藤まゆり④](https://mayurishindoh.com/9026-2/) / [ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544) |
| 紐・長い髪(細長い物) | スキニング: 1 枚のアートメッシュに回転デフォーマを複数。自動で分割されグルーでつながる。変形パスは根元から先へ打つ | — | 回転デフォーマ 1 個につきパラメータ 1 個、既定の角度範囲 30(−30〜30) | [Live2D: Skinning](https://docs.live2d.com/en/cubism-editor-manual/skinning/) |
| 髪(公式) | 前髪のアートメッシュをワープに。横・後ろも同じ | ベジェ 2×2 / 変換 5×5 | 「髪揺れ 前」にキー 3 点。デフォーマの下辺を動かすだけで揺れになる | [Live2D チュートリアル 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/) |
| 髪(作り手) | 横髪: 回転(角度 X の横移動)> 回転(角度 Z)> 揺れ用ワープ(物理)。前髪: ワープで囲み、房ごとに回転 | — | — | [ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544) |
| 後ろ髪(作り手) | 回転デフォーマ → 物理用デフォーマ 1 → 物理用デフォーマ 2。回転で大まかに置いてからアートメッシュを直接直す | — | — | [乾物ひもの③](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa) |
| 脚 | 回転(親)+回転(子)で関節のつながり | — | 標準パラメータ無し | [Live2D: 親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/) |
| 脚(作り手) | 足首とふくらはぎをそれぞれワープ → 2 つをまとめて「膝から下」のワープ → その上に回転デフォーマ。回転で大まかに曲げ、ワープで自然に直す。太ももはワープで芯を山なりに | — | 膝に「曲げる」「上げる」の 2 つ。曲げ幅は小さくとどめる | [恒石涼平: 足の動き](https://note.com/ryodist/n/nec849ba4ccfe) |

**胴・呼吸・肩の補足**
- 体の回転を回転デフォーマで作るかワープで作るか、デフォーマを何個どの階層に作るか、何度傾けるかを決めた公式の文章は見つからない、と明記。記事の例は回転デフォーマで 5° ほど。X と Y を結合すると 3 点 × 3 点 = 9 通りで、四隅は自動生成。反対側は「動きの反転」で作れる(形を焼き込む機能なので、直したらやり直す) — [白い鴉: 体の回転 X・Y・Z の手順](https://shiroikarasu.net/live2d-body-angle-x-y-z-movement-guide-2026/)
- 体の回転 X: 顔の回転と同じ考え方で、向く側にある部品を少し縮小、反対側を少し拡大。体の中心を意識して回す。上半身 1 個のワープだけだと部品が多いほど平面的になるので、その時は部品ごとに体の回転 X 用のデフォーマを足す。体の動きは少なめに — [CGBox: 体の回転 XYZ](https://cgbox.jp/2020/05/12/live2d-body-xyz/)
- 前後に倒す動き(任意): 顔と髪に拡大縮小用の回転デフォーマを作り、前に倒す時は拡大、後ろは縮小 — [CGBox: 体の回転 XYZ](https://cgbox.jp/2020/05/12/live2d-body-xyz/)
- 頭身の高いモデルで全身を同じ向きに傾けると倒れそうに見える。肩と骨盤を互い違いに傾けると安定する(腕の位置も合わせる)。傾いた側の腰が上がり脚が伸び、反対の膝が少し内に入る — [進藤まゆり④](https://mayurishindoh.com/9026-2/) / [伊糖だねこ](https://note.com/itodaneko/n/ne0c746dac25a)
- 頭の回転デフォーマの親を「体の回転 Z」の上半身回転にすると、体 Z に頭の位置が付いてくる(別々だと体を反転した時に頭と大きくずれた) — [伊糖だねこ](https://note.com/itodaneko/n/ne0c746dac25a)
- 呼吸を物理演算の入力にして別のパラメータ(翼など)を出力にすると、呼吸に直接キーを打つより柔らかい待機の動きになる。設定例は入力 = 呼吸・角度・100、角度 −20〜20(FaceRig 向けの値) — [CGBox: 呼吸に物理演算で連動](https://cgbox.jp/2020/12/18/live2d-breath-react/)

**髪・揺れ物の補足**
- 揺れの作り方は 3 通り(ワープ、回転デフォーマ = スキニング、アートメッシュ直接)。筆者はワープに落ち着いた。可動域の広いモデルをスキニングで作ると設定が大変すぎるので勧めない — [乾物ひもの③](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)
- 前髪は房ごとに数部品あっても、大きなデフォーマ 1 個でまとめて動かすと破綻しにくい。平面的になる時だけ房ごとのデフォーマかアートメッシュ直接で足す。変形は物理演算の毛先側から順に設定するとはみ出しを防げる。はみ出さないよう作ると親はどんどん大きくなる — [乾物ひもの③](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)
- 揺れ用デフォーマ(親)は、角度 Z の子がはみ出さない大きさまで広げる。「デフォーマの検証」で確認。キーは前・横・後それぞれ 3 点。服・キーホルダー・尻尾も同じ作り — [さらえみ: ワープデフォーマを使った髪揺れ](https://saraemi.com/vtuber/2021/10/19/live2d_yure_deformer/)
- 横髪は長いほど難しい(物理用デフォーマが増え、XY 用のデフォーマが大きくなる)。リボン状の横髪は横を向く時に幅を縮めれば済む。筒状は部品を複製して輪郭を 2 枚で挟む(描画順を切り替えるとちらつくため)。上を向く時は幅を縮めて全体を上へ、下を向く時は上部だけ変形して下部はそのまま垂らす — [乾物ひもの③](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)
- 後ろ髪は側面の部品が無い・幅が狭いと、横を向いた時に隙間ができて影が見える。側面部品を足す。後頭部(丸い所)は別に分ける。側面の髪は横向きの状態で描いて後から縮める — [乾物ひもの③](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)
- 素材分け: 前髪・横髪は束ごと(揺れにばらつきが出て塊に見えない)。後頭部は下を向くとつむじが見えるのでしっかり塗り足す。首は落ち影を分けると立体感が出る。胴は重なる所を塗り足して分ける。足は膝上・膝下・靴・揺れ物で分ける — [ナナメ: パーツ分けのススメ](https://note.com/7name/n/nbdd9d5a33287)
- 揺れの自動生成(公式機能)は「髪揺れ」と「角度 Z による垂れ下がり」の 2 種だけ。ワープデフォーマにだけ適用され、回転デフォーマの揺れは対象外。支点は上・下・右・左から選ぶ。キーが 3 点でなければ 3 点に作り直される — [Live2D: 揺れの動きの自動生成](https://docs.live2d.com/cubism-editor-manual/auto-generation-of-sway-motion/)
- 物理演算: 入力プリセットは角度 X・角度 Z・体の回転 X・体の回転 Z。入力に体の回転 Y を足すとジャンプで髪がふわっと浮く。多段の振り子のプリセットは「髪 2 段」「髪 3 段」「10 段」「20 段」で、揺れのパラメータ数で選ぶ。スキニングを 10 段くらいにした時は倍率 20 前後がちょうど良い。倍率は「出力の最大(%)」が 100% になるよう自動調整できる。収束の速さは 1 が基準 — [Live2D: How to Set Up Physics](https://docs.live2d.com/en/cubism-editor-manual/physical-operation-setting/)
- 一枚絵で曲がって描かれた鎖や紐は、まっすぐに直すのがとても難しい。まっすぐな状態で描いてから動かすほうがきれい — [CLIP STUDIO TIPS](https://tips.clip-studio.com/en-us/articles/2684?org=1)

**出典同士の食い違い**
- 体の回転 Z: ワープ(公式チュートリアル・CGBox・進藤)対 腰の回転デフォーマ(ツナ瓶・伊糖)。白い鴉は「公式に決まり無し」。
- 髪揺れ: ワープ(公式チュートリアル・乾物・さらえみ)対 房ごとの回転(ツナ瓶)対 スキニング(公式機能、乾物は高可動域では非推奨)。
- はみ出し: 公式は「はみ出さないのを勧める(負荷)」。乾物は「ゲーム業界では厳禁だが、VTuber 向けのトラッキングソフトでは問題なく動く。必死にならなくてよいが、はみ出さず作れる技術は持つべき」 — [乾物ひもの③](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)
- 角度 Z の量: 公式チュートリアルは片側 10°、伊糖は ±20〜30°。
- 「ベジェの分割数は作った後で変えられない」と白い鴉は書く — [白い鴉: デフォーマの使い方](https://shiroikarasu.net/live2d-deformer-guide/)。公式マニュアルは変換の分割数を後から変えた時の形の改善(5.3)に触れているが、ベジェ分割を後から変えられるかどうかは今回読んだページでは確認できなかった(未照合)。

### Inferences
- 「回転かワープか」の実質の分かれ目は公式の 2 文に尽きる: 大きく回す物は回転(線形補間だと縮む)、回転デフォーマの中身をつぶしたくない時はワープの子に回転を置く(子は移動と回転だけ)。胴は 10 段階のうち数度しか回らないので縮みが目立たず、ワープで済ませる人が多い、と読める。
- 胴の服(パーカー・フード・襟)は、読んだ範囲では「服の部品ごとに曲面ワープを作り体の回転に結ぶ」以上の決まりは無い。紐はスキニング(回転の鎖)+多段振り子が公式の想定。
- 肩が体に付いてくる動きは、専用のデフォーマではなく「胴のワープの中で肩を拡大縮小する」「胴のワープの子に腕の回転デフォーマを置く(腕は変形せず付いてくる)」の 2 つの組み合わせで実現されている。
- ai_rig に直す時の初期値の候補: ワープ相当の格子は 5×5(制御点 2×2〜3×3、縦長は 2×3)、胴 ±10 でキー 3 点、呼吸 0/1 でキー 2 点、髪 ±1 でキー 3 点、紐の節は 1 節 ±30°。

### Gaps
- 首専用の分割数・キー数・角度を数字で書いた出典は見つからなかった。
- 肩すくめ(ParamShoulderY)の作り方を手順で書いた記事は未取得(Live2D JUKU「体の角度 XYZ と肩」は動画で本文なし)。
- パーカー・フード・襟・紐を名指しした文章の出典は無い(Live2D JUKU「フードの作り方」は動画で未視聴)。
- 部位ごとのメッシュ密度の数字(頂点間隔など)は、公式の自動生成マニュアルにも作り手の記事にも見当たらなかった。
- 塗り足しの量を数字(px・%)で書いた出典は無い(「多めに」まで)。
- 脚は記事 1 本だけ。英語圏の文章の出典は公式マニュアル以外ほぼ動画で、今回は読めていない。

---

## 5. [Part A / Part B] 関節まわりの布(ゆるい袖・ズボンの裾)を、各ツール・作り手はどう扱うか(別レイヤー+別ウェイトか物理か、二次の動き、限界)

### Takeaway
読めた範囲では「布は体と別の部品にして、別のデフォーマ(またはウェイト)で動かし、揺れは物理に任せる」が共通。布を体と同じ混ぜ方で曲げるだけでは、袖が手首から引ける・脚に合わせてスカートが動く、といった動きは出ないので、キーか物理で足す。関節の布を名指しした公式の数字は無い。

### Cited Findings

**Part A(Live2D)**
- 服は部品ごとにワープデフォーマを作り、体の回転に結ぶ(胴・右腕・左腕・服・足をそれぞれ) — [進藤まゆり④](https://mayurishindoh.com/9026-2/)
- 脚を上げる動きでは「膝・足首・太もも・スカート」を同時に動かす。太ももの付け根から先に作り、最後にスカートをそれに合わせて動かす。スカートの裾やスカーフは別に揺れの動きを付けて物理演算で揺らす — [恒石涼平: 足の動き](https://note.com/ryodist/n/nec849ba4ccfe)
- 揺れ用のワープは髪だけでなく服・キーホルダー・尻尾にも同じ作りで使える — [さらえみ: 髪揺れ](https://saraemi.com/vtuber/2021/10/19/live2d_yure_deformer/)
- 揺れる紐・長い物はスキニング(回転の鎖)+物理。10 段くらいなら倍率 20 前後 — [Live2D: Skinning](https://docs.live2d.com/en/cubism-editor-manual/skinning/) / [Live2D: How to Set Up Physics](https://docs.live2d.com/en/cubism-editor-manual/physical-operation-setting/)
- 物理の入力は角度 X/Z と体の回転 X/Z が既定。影響度の配分で揺れ方が変わる(動きの小さい入力に寄せるとほとんど揺れない) — [Live2D: How to Set Up Physics](https://docs.live2d.com/en/cubism-editor-manual/physical-operation-setting/)
- 関節に模様や透ける素材が重なる絵は動かすのが難しい。関節にリボンなどが重なっていると、関節のぎこちなさが目立たない — [CLIP STUDIO TIPS](https://tips.clip-studio.com/en-us/articles/2684?org=1)

**Part B(他ツール・文献)**
- 頂点ウェイトだけでは、肘を曲げた時に袖が手首から引けるような現実的な布の動きは出せない(検索結果の抜粋だけ確認) — [A Version of Reality: Project Maiko, outfit weights](http://www.aversionofreality.com/blog/2014/2/21/project-maiko-adding-and-adjusting-outfit-weights)
- 平らな布のモデルは LBS のほうが自然(直線で混ぜるので伸びが最小)。回転で混ぜる方法(DQS など)は布のテクスチャが伸びる — [Le & Hodgins 2016](https://studios.disneyresearch.com/wp-content/uploads/2020/04/Real-time-Skeletal-Skinning-with-Optimized-Centers-of-Rotation.pdf)
- 股・腰は、だぶだぶの服でも肌に沿う服でもウェイト付けが難しい(体積の減り・ずれか、大きなめり込みのどちらか)。肌に沿わないリグには「股の関節」を 1 本足し、脚の間で駆動して拡大縮小も使う — [3dFiggins: Corrective Joint Rigging Setups](https://www.3dfiggins.com/writeups/corrective/)
- Moho: マント・髪全体・胸のような大きく柔らかい塊は既定の「ウェイトで結ぶ」を使い、角度の制限をきつくして変形しすぎを防ぐ。鎧の板のような硬い部品はレイヤーごと 1 本の骨に結ぶ。首が服の襟に流れ込む絵では、頭と首は柔らかい結び、襟に付く点だけ上半身の骨に点で固定した — [Moho forum t=30323](https://lostmarble.net/forum/viewtopic.php?t=30323)
- Harmony: マント・肩など流れる形は Envelope、髪・胴・ゴムホース風の手足は Curve デフォーマ — [Harmony 22: How to Use Deformers](https://docs.toonboom.com/help/harmony-22/premium/getting-started/deformation.html)
- Spine: 腕を 2 枚に分け、関節の下に当て布を敷くと、絵の差し替え(スキン)をしても肘・手首が自由に動く — [Spine forum 14186](https://en.esotericsoftware.com/forum/d/14186-bending-limb-while-keeping-outline-skin-compatible)
- Inochi2D: ノードの木で移動・回転・拡大縮小が子に伝わる(FK 相当)。メッシュをキーの形で変形し、パラメータがそれを動かす。MeshGroup ノードは自分のメッシュの変形を子に渡す。骨・IK・ウェイトの仕組みは開発中(開発側の回答時点) — [Inochi2D docs: Nodes](https://docs.inochi2d.com/en/latest/creator/nodes/index.html) / [Steam: Inochi Creator discussion(開発者の回答)](https://steamcommunity.com/app/2108550/discussions/0/4840897228419140088/)

### Inferences
- ゆるい袖・裾は「腕(脚)本体と同じ関節の軸で回すが、ウェイトの混ぜ幅を体より広くし、関節の内側に寄るしわは補正キー、裾の遅れは物理(振り子)」という 3 段に分けるのが、読んだ出典を合わせた形。布は LBS のままのほうが伸びにくい、という文献の指摘とも合う。
- 袖口・裾口のような「筒の端」は円関節の邪魔になる(質問 2 の部分円型になる)ので、端は体と別レイヤーにして体の上に重ね、端だけ別のデフォーマで動かすのが安全。
- Inochi2D の MeshGroup は Live2D のワープ親と同じ役(親のメッシュ変形を子に流す)で、布を体の変形に乗せつつ個別の揺れを足す構成に使える。

### Gaps
- ゆるい袖・ズボンの裾を関節でどう曲げるかを名指しした公式文書は、Live2D・Spine・Moho・Harmony・Unity のどれにも見つからなかった。
- 布の二次の動きの数字(遅れ・減衰・段数の目安)は、Live2D の「10 段で倍率 20」以外に無い。
- Project Maiko の記事は検索結果の 1 文だけで、本文は未読。
- Inochi2D の公式ドキュメント(0.7)にはデフォームとパラメータ結合の詳しいページが見当たらず、Nodes の概要と Steam の回答だけ。派生の nijigenerate に GridDeformer・DepthBone があるという情報は検索結果の見出しだけで未確認。
- DragonBones、After Effects(Duik・パペットツール)、Adobe Animate は未取得。
