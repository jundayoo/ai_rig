# Live2D Cubism 公式マニュアル・公式チュートリアルが述べる「部位別のデフォーマ / メッシュ / グルー / 描画順 / 切り替え」の使い方(2026-11-25 時点)

調査の前提(全問共通)
- 読んだのは文字だけ。公式マニュアル docs.live2d.com の日本語版・英語版(Cubism 5.3 系。各ページの「Updated / 最終更新」を併記)、公式チュートリアルの本文、公式 SDK マニュアル、旧公式マニュアル(Cubism 2)、Live2D JUKU の公開ページ。サンプルモデルのデータ・画像・cmo3/moc3 は開いていない。
- 「マニュアルが述べる」ことは Cited Findings、こちらの推測は Inferences に分けた。数値は原文どおり。
- 英語版の日付は MM/DD/YYYY 表記。
- 旧公式マニュアル(Cubism 2、sites.google.com/cybernoids.jp/cubism2)は用語が違う(曲面デフォーマ = 今のワープデフォーマ、描画オブジェクト = 今のアートメッシュ)。現行と食い違う箇所はその都度書いた。

## 1. 各デフォーマは何のための物で、文書化された制限・親子のルールは何か

### Takeaway
公式は「形を変える・複数をまとめて曲げる = ワープ」「形を変えずに角度で回す(首・腕・脚)= 回転」と使い分けを明示し、ワープやアートメッシュを大きく回すと線形補間で縮むので回転デフォーマを使えと書いている。親子の 4 通りの組み合わせには用途が割り当てられており、ワープの子がワープの枠からはみ出すと計算負荷が増える(回転が親ならはみ出しは問題にならない)。

### Cited Findings

デフォーマの種類と用途
- ワープデフォーマ: 「メッシュをワープデフォーマに入れた状態でデフォーマを変形させると、中のメッシュも変形」「大きさや不透明度も調整できる」。回転デフォーマ: 「メッシュを回転デフォーマに入れることで、角度を指定して回転」「大きさや不透明度も調整できる」(Updated 04/07/2026)— [About Deformers EN](https://docs.live2d.com/en/cubism-editor-manual/deformer/) / [デフォーマについて JA](https://docs.live2d.com/cubism-editor-manual/deformer/)
- 第 3 の種類「位置調整用デフォーマ(Deformer for positioning)」: コピー&ペーストやパーツのインポート・エクスポート時に自動で入る一時的な物で、「位置が確定したら削除」— [About Deformers EN](https://docs.live2d.com/en/cubism-editor-manual/deformer/)
- ワープは「複数のオブジェクトをまとめて変形でき、揺れ物の動き付けや顔の向きの変更に便利」(Updated 08/26/2025)— [Warp Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 回転デフォーマは「回転に特化したデフォーマ」「主に首、腕、脚に使い、傾ける動きを作る」(原文: "It is primarily used on the neck, arms, and legs to create a leaning motion.")— [Basic Tutorial 4. Adding Body Movement EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 旧マニュアル: 回転デフォーマは「首や手足の関節など、回転で動き表現する箇所で使うことが多い」、曲面(ワープ)は「曲げて膨らみや潰しを付けることで、平面の絵を立体的に見えるようにする」— [Cubism 2 入門 #04](https://sites.google.com/cybernoids.jp/cubism2/tutorials/beginner-tutorial/04)

線形補間による縮み(回転デフォーマを使う理由)
- 「アートメッシュまたはワープデフォーマを大きく回転させようとすると、補間の形状が縮んだ形状になる」「それぞれの頂点が、直線で結んだ最短ルートで移動するために一度縮んだ形を経由するため」「オブジェクト形状を変えずに回転させたい場合は、回転デフォーマを使用」— [デフォーマについて JA](https://docs.live2d.com/cubism-editor-manual/deformer/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/deformer/)

ワープデフォーマの分割数(作成ダイアログ)
- 変換の分割数(Number of conversion divisions): 横 × 縦。「数が多いほどデフォーマの形に沿った変形になる」「多く設定すると計算処理が多くなり動作が重たくなる可能性があるので、通常は『5 × 5』」— [ワープデフォーマ JA](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- ベジェの分割数(Number of Bezier divisions): 編集できるコントロールポイントで区切られた分割数。「数が多いほど細やかな変形ができるが、調整の手間が増える」「通常は『2 × 2』〜『3 × 3』など」— 同上 [JA](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 公式チュートリアルの部位別の推奨: 「縦長のパーツは 2 x 3、横長は 3 x 2、縦横が同じくらいなら 2 x 2 か 3 x 3。通常この 4 通りを使う」。輪郭 = 2 x 3、目 = 3 x 3(「XY の変形を他より細かく調整するため」「内側 4 つのコントロールポイントが目を囲むと変形しやすい」)、鼻 = 点で描いた小さな鼻は 2 x 2・リアル寄りの縦長の鼻は 2 x 3、口 = 3 x 2(「コントロールポイントが口角に来るように」)、眉 = 2 x 2(「中央のコントロールポイントが眉の線の中央に」)、耳 = 2 x 2、髪 = 長ければ 2 x 3・短ければ 2 x 2(作例では前髪だけ 2 x 2、ほかは 2 x 3)— [Basic Tutorial 5. Adding XY Facial Movement EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/)
- 髪揺れのワープの作例値: 「ベジェの分割数 2 x 2、変換の分割数 5 x 5」— [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 5.3 のベジェ変換の注意: 「[変換の分割数] を [ベジェ分割数] で割った結果が 2 以上の整数の場合は元の形状とほぼ同じ状態に戻せるが、それ以外は少し崩れる可能性」。5.2 以前の方式にしたい時は [ベジェ変換(5.2方式)] にチェック — [Warp Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 3.3 以降はワープの変形アルゴリズムが改良(台形にパースを付けた時の歪みを軽減)。旧方式は [デフォーマ変換(3.2方式)] で選べる。新方式は「従来と動作速度に差がない」— 同上 [EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 旧マニュアル: ベジェは「基本的に 2 x 2」「1 x 1 は形状が変化するものには適していないのでなるべく避ける」。また Cubism 2 では作成後にベジェの分割数を変えられなかった(現行はインスペクタで変更可)— [Cubism 2 デフォーマの配置(曲面)](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/deformer/placement-curve) / [Cubism 2 ベジェの分割数を変更する](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/tips/change-bezier) / 現行: [Basic Tutorial 5 EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/)

ワープデフォーマの大きさ
- 作成時の [サイズ] の選択肢は 2 つ: 「子要素のキーフォームを考慮する(選択オブジェクトの全キーフォーム形状からはみ出さない大きさで作る)」「選択オブジェクトの中心に合わせる」— [Warp Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 「デフォーマを作る時は、親デフォーマが子デフォーマより小さくならないよう注意」— [Basic Tutorial 5 EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/)
- Ctrl + ドラッグで、中のアートメッシュを変形させずにデフォーマだけ位置・大きさを直せる(ワープ・回転とも)— [Warp Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/) / [Rotation Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-rotation-of-rotationdeformer/)

編集レベル(ワープ)
- レベル 1 = 変換の分割数の交点(分割点)だけ編集・微調整用、レベル 2 = 設定したベジェの分割数の全コントロールポイント(既定)、レベル 3 = 1 x 1(外枠のみ)で大きく編集 — [Level edit EN](https://docs.live2d.com/en/cubism-editor-manual/edit-level/)
- 「レベル 3 は大まかな動き、1 は細かい動きに向く。慣れるまでは 2 を推奨」— [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)

回転デフォーマの性質
- 先端をドラッグして回転。丸い「拡大ハンドル」で子を拡大縮小できる。ハンドルの長さは Alt + ドラッグ(表示だけ変わる)(Updated 08/26/2025)— [Rotation Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-rotation-of-rotationdeformer/)
- インスペクタの項目: 角度、基準角度(「0 度とみなす角度。原画のキャラクターが傾いている時に使う」)、倍率(「支点を中心に子要素の倍率を変える」)、不透明度、乗算色、スクリーン色 — [Inspector palette EN](https://docs.live2d.com/en/cubism-editor-manual/inspector-palette/)
- Shift + ドラッグで 45 度刻み(刻みは環境設定で変更可)— [Rotation Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-rotation-of-rotationdeformer/)
- 「回転デフォーマ作成ツール」: ビュー上のドラッグだけで作成。親子関係・向き・長さがその場で決まる — 同上 [EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-rotation-of-rotationdeformer/)
- 1 回転させる時: リピート設定のパラメータで「最初の角度に +360 度を足す」(逆回転は −360 度)。右端のキーを打たないと「逆回転や不自然な動きになる」(Updated 06/18/2026。リピートは Cubism 5 SDK R4 より前の SDK では使えない)— [Repeat EN](https://docs.live2d.com/en/cubism-editor-manual/repeat/)
- 親デフォーマがある回転デフォーマを [元の形状に戻す] と、「角度」の値が記録時と違う値になることがある(親の変形の影響を打ち消してキャンバス上の見た目に戻すため)— [Restore deformer shape EN](https://docs.live2d.com/en/cubism-editor-manual/restore-deformer-shape/)

親子関係の基本と 4 通りの組み合わせ
- 「親を変形するとその変形が子にも反映されるが、子を変形しても親には影響しない」(Updated 03/13/2024)— [Parent-Child Hierarchy Structure EN](https://docs.live2d.com/en/cubism-editor-manual/system-of-parent-child-relation/)
- ワープ(親)+ ワープ(子): 「よく使う仕組み。形を変えるだけでなく移動もできる。眉毛や目パーツ等で使用」— [親子関係の組み合わせ JA](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/combintion-of-parent-child-relation/)
- 回転(親)+ ワープ(子): 「オブジェクトを回転させながら形を変えられるので、首などのようなパーツを作る時にとても役立つ」— 同上
- 回転(親)+ 回転(子): 「回転デフォーマに回転デフォーマをつなげて、足や腕の関節の連結具合を表現する時に用いる」— 同上
- ワープ(親)+ 回転(子): 「親のワープのコントロールポイントを動かすと、子の回転デフォーマとその子は変形されるのではなく、移動と回転をする」「呼吸や肩のすくみなどを再現したい時にとても便利」— 同上
- 旧マニュアルは同じ組み合わせ表に加えて「肩→上腕, 肘→前腕, 手首→手、それぞれ回転させることができる」と腕の割り当てを明記 — [Cubism 2 親子関係の組み合わせ](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/deformer/combination)
- 旧マニュアル: 「どんな種類のデフォーマでも入れ子にできる」— 同上

はみ出しの制限(負荷)
- 「ワープデフォーマで親子関係を組む時は、子のワープが親のワープからはみ出ないように設定することを推奨」「狭い間隔で親子を組むとキーフォームを作った時にはみ出しやすい」「回転デフォーマを親に設定している場合は、はみ出しは問題ない」— [親子関係の組み合わせ JA](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)
- はみ出しても動くが負荷が増える: 範囲内 1 点の計算負荷を 1 とすると、範囲外 n 点は「4 + 2 n」(メモリ使用量は増減なし)。例: 40 点中 1 点が外 = 45(13%増)、10 点が外 = 54(35%増)。「あくまで目安」— 同上
- 検証機能: [表示] →「親デフォーマからはみ出した頂点を強調表示」で水色になる。「はみ出しても動作に問題はないが、モデル作成中に見つけたら調整を推奨」(Updated 02/13/2024)— [Validate Deformer Function EN](https://docs.live2d.com/en/cubism-editor-manual/convenient-function-deformer/)
- 5.3 で追加: [モデリング] → [フォームの編集] → [はみ出た子を基準にワープデフォーマを広げる]。広げる時は「変換の分割数が外側に増える」ので、既存の動きを保ったまま直せる — [Combination EN](https://docs.live2d.com/en/cubism-editor-manual/combintion-of-parent-child-relation/) / [5.3 新機能](https://docs.live2d.com/en/cubism-editor-manual/new-function5-3/)
- 完成後は中身のないデフォーマを削除する([ファイル] → [モデル情報] に空デフォーマ数が出る)— [Validate Deformer Function EN](https://docs.live2d.com/en/cubism-editor-manual/convenient-function-deformer/)

1 オブジェクトに割り当てるパラメータの数
- 「基本的には、パラメーターの割り当ては 2 つまで。どうしても必要な場合で 3 つ。4 つ以上割り当てると動作に負荷がかかるので推奨しない」。眉の例: 変形 3 × 角度 3 × 上下左右 9 = 81 通りを 1 つに持たせず、デフォーマごとに分けて 3 + 3 + 9 = 15 通りにする — [キーフォーム(親子関係のある動き) JA](https://docs.live2d.com/cubism-editor-manual/keyform-parent-chilid-relation/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/keyform-parent-chilid-relation/)
- SDK 負荷の要因 6 つ(アートメッシュ数、ポリゴン数、デフォーマ数、変換の分割数、デフォーマの親子階層数、1 オブジェクトのパラメータ数)のうち「特に 6 が影響が大きく、基本的には 2 つまでを推奨」。掛け合わせが多い時はブレンドシェイプ(差分の加算)に置き換えると計算を大きく減らせる(Updated 06/28/2024)— [Performance EN](https://docs.live2d.com/en/cubism-editor-manual/performance/)
- [モデリング] → [パラメータ] → [割り当てパラメータの確認] で、3 つは黄色、4 つ以上は赤で表示 — [Add/Delete Keys EN](https://docs.live2d.com/en/cubism-editor-manual/edit-parameters/)

負荷の順位
- 「ワープデフォーマ ＞ 回転デフォーマ ＞ グルー」(全頂点をグルーで留めるような極端な場合を除く)— [グルー JA](https://docs.live2d.com/cubism-editor-manual/glue/)

### Inferences
- 「回転が親なら、はみ出しは問題ない」という記述から、回転デフォーマは子の位置に範囲の制約を持たない(枠という概念がない)と読める。腕・脚のように大きく振る部位を回転デフォーマの鎖にするのは、縮みを避けるだけでなく、はみ出し負荷を避ける意味もある。
- 「ワープの子の回転デフォーマは変形されず、移動と回転だけ受ける」ので、体のワープ(呼吸・体の傾き)の下に腕の回転デフォーマを置いても腕の絵そのものは歪まない。逆に腕を体の曲がりに合わせて歪ませたいなら、回転の下にワープを置く(首と同じ形)必要がある。
- 分割数の公式値をまとめると「変換 5 × 5 が通常、ベジェは 2〜3、5.3 では 変換 ÷ ベジェ が 2 以上の整数になる組み合わせが安全」。5 × 5 に対して ベジェ 2 × 2 は 2.5 で整数にならないので、5.3 の注意書きに厳密には当てはまらない(公式はこの食い違いに触れていない)。

### Gaps
- 回転デフォーマが子に与える拡大縮小・角度の正確な計算式、親の変形から回転デフォーマの角度をどう求めるか、は マニュアルに書かれていない(「移動と回転される」という結果だけ)。
- 「ワープデフォーマは○○を含められない」という形の禁止事項は見つからなかった(どの種類も入れ子にできる、が旧マニュアルの記述)。
- 変換の分割数・ベジェの分割数の上限値は本文にない。
- 回転デフォーマの推奨の長さ・大きさは書かれていない(ハンドルの長さは表示だけ)。

## 2. 標準的なキャラクターの公式の推奨デフォーマ階層(木構造)

### Takeaway
公式が「これが標準の木」として名前付きで示しているのは「デフォーマの自動生成」(5.1〜)の固定の構成だが、その木は画像でしか載っておらず、本文から名前の一覧は取れなかった。本文で確定できるのは、チュートリアルと親子関係のページが述べる部分的な入れ子(顔の回転 → 部位ごとの XY ワープ → 揺れ・位置・角度のワープ、体は傾き用と上下用の 2 つのワープ、腕は回転の鎖)。

### Cited Findings

自動生成される構成(名前の木は画像のみ)
- 「デフォーマの自動生成」は人型モデルの全身のデフォーマ構成を自動で作る。「一般的な人物のデフォーマ構成を作り、アートメッシュの配置からどこに入れるかを推定する」(Updated 09/19/2024)— [Auto Generation of Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/auto-generation-of-deformer/)
- 「生成されるデフォーマは以下の構成。この構成はどのモデルに実行しても固定。ただし子オブジェクトのないデフォーマは生成されない(名前の末尾に [Not generated] が付く)」「デフォーマの位置と大きさは子のアートメッシュの位置と大きさで決まる」— 同上
- 向いているモデル: 人型・正面向き・直立。精度が落ちる: 2 頭身などのデフォルメ、大きく斜め向き(30 度くらいまでは影響なし)、腕を組む・上げる、キャンバスの中心からずれている、一部のパーツが体の他の部分をまたいでいる。不向き: 動物など人型でない物 — 同上
- 「デフォーマの形状と位置を左右対称に生成」のチェックあり。生成物はデフォーマパレットのルート直下に置かれ、既存のデフォーマ構成は残る — 同上

本文から確定できる部分構造
- 顔: 頭のアートメッシュ全部(首・腕・体・脚をロックして Ctrl + A)を 1 つの回転デフォーマ「顔の回転」の子にし、回転デフォーマを顎の位置に置く。これに角度 Z を割り当てる — [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)(旧マニュアルは「口の下あたり」— [Cubism 2 入門 #04](https://sites.google.com/cybernoids.jp/cubism2/tutorials/beginner-tutorial/04))
- 顔の XY: 「顔全体を 1 つのデフォーマに入れることもできるが、部位ごとに個別に作る方が視差を作れて立体的に変形でき、細部の調整もしやすい」。XY にはワープを使う。作る物: 輪郭、目(左右別)、鼻、口、眉(左右別)、耳(左右別)、髪(前・左右の横・後ろ)。「デフォーマパレットで、顔の回転の中に各部位のデフォーマが作られているのが分かる」— [Basic Tutorial 5 EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/)
- 髪: 「前回作った揺れのデフォーマの上に(親として)XY 用のデフォーマを作る」([選択オブジェクトの親に設定])。揺れ用のワープは 前髪・横髪・後ろ髪 それぞれに作る — [Basic Tutorial 5 EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/) / [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 眉(3 段の入れ子の公式例): アートメッシュ(眉 変形)← 「Brow L Angle Warp / 左まゆ毛の角度」(眉 角度)← 「Brow L Position / 左まゆ毛の位置」(眉 左右・上下)。「角度のワープは親デフォーマの枠からはみ出さないように」— [Keyforms (Parent-Child Hierarchy Movement) EN](https://docs.live2d.com/en/cubism-editor-manual/keyform-parent-chilid-relation/)
- 目玉: 「Eyeball L Position」というワープに 目玉 X・目玉 Y を割り当てる(3 × 3 = 9 通り)— [Keyforms (Make X, Y Movements) EN](https://docs.live2d.com/en/cubism-editor-manual/keyform-xydirection/)
- 首: 回転(親)+ ワープ(子)が「首などのパーツに役立つ」— [Combination EN](https://docs.live2d.com/en/cubism-editor-manual/combintion-of-parent-child-relation/)
- 体: 「体の傾きと上下の動きは、体全体を 1 つのワープに入れて作る」「デフォーマは 2 つ必要(傾き用と上下用)」「小さい方のワープに上下、大きい方に傾きを付ける」。上下 = 体の回転 Y(3 点)、傾き = 体の回転 Z。頭・髪は既にデフォーマに入っているので、空のデフォーマを先に作ってからデフォーマパレットで中へ入れる — [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 体の回転 X: 「顔と同じようにデフォーマを追加して作れる」— [Basic Tutorial 5 EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/)
- 呼吸・肩すくめ: ワープ(親)+ 回転(子)— [Combination EN](https://docs.live2d.com/en/cubism-editor-manual/combintion-of-parent-child-relation/)
- 腕・脚: 回転(親)+ 回転(子)で関節をつなぐ — 同上。旧マニュアル: 肩 → 上腕、肘 → 前腕、手首 → 手 — [Cubism 2 親子関係の組み合わせ](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/deformer/combination)
- 旧マニュアルの髪の例: 「前髪の曲面」(顔の X,Y を割り当て済み)の子に「前髪の角度Z」— [Cubism 2 ベジェの分割数を変更する](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/tips/change-bezier)
- グルーの例として「胴体」のアートメッシュに「首」「右肩」「左肩」の 3 箇所を設定できる — [グルー JA](https://docs.live2d.com/cubism-editor-manual/glue/)

パーツ(フォルダ)側の構造
- パーツは「キャラクターの構成要素(目、鼻など)ごとにまとめる単位」で多階層にできる。同じ部位のアートメッシュとデフォーマを同じパーツに入れる。組み込み時もパーツ ID で表示を制御する(Updated 11/14/2025)— [About Parts EN](https://docs.live2d.com/en/cubism-editor-manual/parts/)
- PSD のグループがそのままパーツになる。「目・目玉などを頭のパーツの中にまとめる」ような多階層が可能 — [Editing Parts EN](https://docs.live2d.com/en/cubism-editor-manual/edit-parts/)
- 標準パラメータグループ ID: ParamGroupFace / Head / Eyes / Eyeballs / Brows / Mouth / Body / Hands / HandL / HandR / Arms / ArmL / ArmR / Legs / LegL / LegR / Sway / Expression / Hair / Overall — [Standard Parameter List EN](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/)

### Inferences
本文の記述だけをつなぎ合わせた木(推測。名前は出典にある物だけ原文のまま、ほかは説明):

```
(ルート)
└ 体の傾き(大きいワープ: 体の回転 Z)                    … Basic Tutorial 4
   └ 体の上下(小さいワープ: 体の回転 Y)                 … Basic Tutorial 4
      ├ [体の回転 X 用のワープ]                           … Basic Tutorial 5(「顔と同様に追加」)
      │   └ [呼吸・肩すくめ用のワープ] → 子に回転デフォーマ  … 親子関係の組み合わせ
      ├ 首: 回転(親)→ ワープ(子)→ 首のアートメッシュ    … 親子関係の組み合わせ
      ├ 顔の回転(回転: 角度 Z、顎の位置)                 … Basic Tutorial 4
      │   ├ 輪郭の XY ワープ(2x3)
      │   ├ 目 L / 目 R の XY ワープ(3x3)→ Eyeball L Position(目玉 X/Y)
      │   ├ 眉 L / R の XY ワープ(2x2)→ Brow L Position → Brow L Angle Warp → 眉のアートメッシュ
      │   ├ 鼻(2x2 または 2x3)/ 口(3x2)/ 耳 L・R(2x2)の XY ワープ
      │   └ 前髪・横髪 L/R・後ろ髪の XY ワープ(2x2 / 2x3)→ 各 髪揺れワープ(2x2, 変換 5x5)
      └ 腕 L / R: 肩の回転 → 上腕 + 肘の回転 → 前腕 + 手首の回転 → 手   … Cubism 2 / 親子関係の組み合わせ
```

- 体の回転 X、呼吸、首、腕が体のどのワープの下に入るか(順番)は公式の本文に書かれていない。上の配置は「体全体を 1 つのワープに入れる」という記述からの推測。
- 自動生成の固定構成(画像)がこれと同じとは確認していない。

### Gaps
- 自動生成される固定のデフォーマ構成の「名前付きの木」は画像のみ(マニュアルの図 AutoGenerationOfDeformer_03。本文に文字で載っていない)。今回の制約(文字の情報源だけ)では読めていない。必要ならこの図 1 枚を読めば確定する: [Auto Generation of Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/auto-generation-of-deformer/)
- 公式テンプレートモデル(template_official_xx、旧 Epsilon / チトセ / こはる / はると)の階層は、文章では説明されていない(モデルのデータを開かないと分からない)— [About model templates EN](https://docs.live2d.com/en/cubism-editor-manual/template/) / [Cubism 2 テンプレートモデル](https://sites.google.com/cybernoids.jp/cubism2/sample-data/templates)
- 日本語のチュートリアルは動画とマニュアルへのリンクだけで、英語版にある「Video Review」の文字の解説がない(日本語は全 7 本構成、英語のページは全 6 本表記)— [体の動き付け JA](https://docs.live2d.com/cubism-editor-tutorials/deformer/) / [EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)

## 3. 公式チュートリアルは腕をどう作るか(部品の数・回転デフォーマの位置・継ぎ目・角度とキーの数)

### Takeaway
公式の文字の情報源が腕について言うのは「原画は 上腕・前腕・手 の 3 つに分ける」「関節は回転デフォーマを親子につなぐ(肩 → 上腕、肘 → 前腕、手首 → 手)」「腕の角度の標準は −30〜30(可動域が大きければ 50・100、小さければ 10)」まで。基本チュートリアルの実演は、腕全体を 1 つの回転デフォーマに入れ、0〜30 の 2 キーで上げるだけ。肘の継ぎ目(丸い重なり・頂点の置き方・グルー)の具体的な手順と数値は、公開の文字の資料には無い。

### Cited Findings

原画の分け方
- 「腕は 上腕・前腕・手 で分ける」(原文: "The arms should be separated by the upper arm, forearm, and hand.")。体は 首・胴体・腕・脚 に分かれていれば足りる。脚は スカート・左脚・右脚 — [Basic Tutorial 1. Illustration Processing EN](https://docs.live2d.com/en/cubism-editor-tutorials/psd/)
- 「首は、顔を動かした時に切れて見えないよう大きめに描く。口のあたりまであれば足りる」— 同上
- 分ける時は「元絵で隠れていた部分を描き足す。描き足しが無いと動いた時に途切れて見える」「何度も直すのが大変なら、最初から大きめに描き足す」— 同上
- 「大きく動く部品、ほかの部品が動いた時に見える部品から先に描く」「分けるほどモデルの質は上がる」— [About Material Separation EN](https://docs.live2d.com/en/cubism-editor-manual/divide-the-material/)

基本チュートリアル 4 の腕の手順(原文の数値)
- 「顔と同様に、アートメッシュを選んで腕に回転デフォーマを作る」— [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 「そのままだと腕は下がっているのに回転デフォーマは上を向いていて操作しにくいので、Ctrl を押しながらハンドルを回して腕に合わせ、インスペクタの [基準角度を設定] を押す。基準角度を設定すると角度を数値で指定しやすい」— 同上
- 「腕の動きは既定のパラメータに無いので、新規パラメータを作る。名前『Arm』、ID『ParamArm』。腕を上げる動きだけなので範囲は 0〜30。下げる動きも付けるなら 最小 −30、標準 0、最大 30」— 同上
- 「回転デフォーマにキーを 2 点入れ、30 で腕が上がるようにする」— 同上
- 「上げた時に腕が細く見えたので、アートメッシュにもパラメータを付けて太さを調整した」— 同上
- 左腕も同じ手順 — 同上

関節のつなぎ方
- 回転(親)+ 回転(子)は「足や腕の関節の連結具合を表現する時に用いる」— [親子関係の組み合わせ JA](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)
- 「肩→上腕, 肘→前腕, 手首→手、それぞれ回転させることができる」— [Cubism 2 親子関係の組み合わせ](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/deformer/combination)
- グルーは「2 つのアートメッシュの頂点同士をバインド(吸着)させる機能」で、1 つのアートメッシュに複数設定でき、例は「胴体」に「首」「右肩」「左肩」の 3 箇所 — [グルー JA](https://docs.live2d.com/cubism-editor-manual/glue/)

角度の範囲(標準パラメータ)
- 左腕 A = ParamArmLA、右腕 A = ParamArmRA、左腕 B = ParamArmLB、右腕 B = ParamArmRB: いずれも 最小 −30 / 既定 0 / 最大 30、「+ で腕を広げる」。備考「腕の可動域が大きい場合は、50・100 などの値も使用する。逆に可動域が小さい場合、10 などの値にする」(※ = 必要があれば入れるパラメータ)— [標準パラメータリスト JA](https://docs.live2d.com/cubism-editor-manual/standard-parameter-list/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/)
- 左手 = ParamHandL、右手 = ParamHandR: −10 / 0 / 10、「+ で手を変形」(※)— 同上
- 肩をすくめる = ParamShoulderY: −10 / 0 / 10、「+ で肩をすくめる」(※)— 同上

動きの付け方(モーション側)
- 「人は一瞬で止まれない。止めようとした位置を少し行き過ぎてから戻って止まる、または手前でブレーキをかける」。腕も話し始めと同時に顔・体と一緒に動かす — [Motion Quality Hints EN](https://docs.live2d.com/en/cubism-editor-tutorials/motion-hint/)
- 5.2 のパラメータコントローラ: 手や足にターゲットを置くと、手をつなぐ・ジャンプ後に同じ場所へ着地、ができる — [5.2 新機能 EN](https://docs.live2d.com/en/cubism-editor-manual/new-function5-2/)

公式の有料講座(中身は未公開)
- Live2D JUKU(Live2D 公式オンライン講座)に「高可動の腕を作ってみよう!」があり、公開の説明は「一つの腕パーツで様々な動きやポーズが出来るように高可動の腕モデリングについて解説」。動画は 4 本: #1 モデル制作の準備 / #2 上腕・前腕のモデリング / #3 手周りのモデリング / #4 腕の動かし方のコツ — [Live2D JUKU 動画ページ](https://juku.live2dcs.jp/movie/movie-214/)

### Inferences
- 公式の標準パラメータは「腕 A・腕 B」の 2 組を持つが、これは「腕セット A / B」(切り替え用の別の絵の組)に対応する名前であって、「上腕・前腕」の区別ではない(ポーズ設定のパーツ ID が ArmLA / ArmLB であることからの推測。問 5 参照)。肘・手首を別パラメータで動かす時の公式の標準 ID は無い(ParamHandL/R は「手を変形」)。
- 基本チュートリアルは腕 1 本を回転デフォーマ 1 つで 30 度上げるだけなので、公式の初心者向けの基準は「腕はまず肩で回す。太さの崩れはアートメッシュ側のキーで直す」と読める。
- 公式が関節の継ぎ目に勧める道具として文書に出てくるのは、(a) 隠れる部分の描き足し、(b) グルー、(c) アートメッシュ自体のキーでの補正、の 3 つ。丸い関節パーツを別に作る方法は公式の文書には出てこない。

### Gaps
- 肘・手首の回転デフォーマを置く正確な位置、継ぎ目の重ね方(丸い端の重なり)、関節まわりの頂点の置き方、肘の角度の範囲とキーの数: 公開の公式の文字資料には無い。JUKU の該当講座は有料で、公開されているのは章立てだけ。
- 公式 YouTube の基本チュートリアル #4(日本語)の字幕は読めていない(英語ページの「Video Review」を使用)。
- Live2D 公式フォーラム(creatorsforum.live2d.com)には「腕回転デフォーマ ⇒ 腕先回転デフォーマ ⇒ 手回転デフォーマ の順に入れ子にする」という回答があるが、利用者の投稿で公式の見解ではないので本文に入れていない — [フォーラム投稿](https://creatorsforum.live2d.com/t/topic/1054)

## 4. 公式の「スキニング」と「グルー」とは何か、設定値、いつ勧めているか

### Takeaway
グルーは 2 枚のアートメッシュの重なった頂点を留める機能で、頂点ごとの「重み(0〜100%)」とキーフォームごとの「適合度」を持ち、負荷はデフォーマより軽い。スキニングは「1 枚の細長いアートメッシュに複数の回転デフォーマを設定すると、回転デフォーマの中間で自動分割してグルーで貼り合わせる」簡易機能で、公式が挙げる対象は長い髪・揺れるひもなどの細長い物だけ(腕への推奨は書かれていない)。

### Cited Findings

グルー(Updated 12/09/2025)
- 定義: 「2 つのアートメッシュの頂点同士をバインド(吸着)させる機能」。バインド = 2 枚の「重なっている頂点」を留めること — [グルー JA](https://docs.live2d.com/cubism-editor-manual/glue/) / [Glue EN](https://docs.live2d.com/en/cubism-editor-manual/glue/)
- 重み(Glue weight): 留めた頂点が 2 枚のどちらの影響を受けるか。「頂点ごとに設定できるが、キーフォームごとの制御はできない」。0〜100% — 同上
- 適合度(Compatibility): グルーの効き具合。「頂点ごとの制御はできないが、キーフォームごとに数値を設定できる(パラメータでキーを打てる)」。下げると効きが弱まる。ブレンドシェイプでも使える — 同上
- 重みの動き: A 100% = A の動きを 100% 優先し B が伸びる(B の重み 0%)。B 100% はその逆。A:B 50% = 留めた頂点は元の位置の中間に来る。「重みが強いほど、そのオブジェクトの動きが優先される」— 同上
- 設定手順: (1) 2 枚を選んで [メッシュの手動編集](2 枚同時に編集でき、同じ位置に同じ形のメッシュを作る必要がない)、(2) 留めたい範囲の頂点を消しゴム・投げ縄で消して「重なった 2 頂点」に打ち直す(2 枚ともアクティブな状態で頂点を打つと両方に同じ頂点が入る)、(3) [自動接続] でつなぐ、(4) 1 枚ずつ、メッシュが絵を囲んでいるか・つながっていない辺が無いか確認、(5) 留めたい頂点を選んで [ツール詳細] → [バインド](Ctrl + G)— 同上 / [Edit Mesh manually EN](https://docs.live2d.com/en/cubism-editor-manual/mesh-edit-manual/)
- 設定後: ビューに黄色い「Glue」タグが出て、パーツパレットにグルーのオブジェクトが増える。1 枚に複数設定可(例: 胴体に 首・右肩・左肩 の 3 箇所)— 同上
- 重みの調整: [グルーの重み A:B] のブラシでなぞる(ドラッグ = 赤側、Shift + ドラッグ = 緑側を強める)。「ブラシの重み % は低い値から、ブラシの大きさは小さめから始めることを推奨」— 同上
- 片側だけの重み: [グルーの重み A] / [グルーの重み B] で留めた頂点同士を引き離せる。[グルー頂点の再結合ツール] で戻せる — 同上
- 注意: 「グルー設定後にメッシュを編集する時は、バインドを解除してから編集する。そうしないとメッシュの形がおかしくなることがある」— 同上
- 注意: 「グルー設定後は影響するパラメータを動かして、形が崩れていないかよく確認」— 同上
- 複製: グルーごと複製するには、パーツパレットでグルーを選んでコピーする(関連するアートメッシュも自動で選ばれる)。アートメッシュだけコピーするとグルーは複製されない — 同上
- 負荷: 「ワープデフォーマ ＞ 回転デフォーマ ＞ グルー」。「グルーを使うことで、パラメータやデフォーマの構造をシンプルにして軽量化できる」。例: 「グルーを設定してパラメータ割り当て 2 つのオブジェクト」は「パラメータ割り当て 3 つのオブジェクト」より負荷が低い — 同上

スキニング(EN Updated 04/07/2026、JA 最終更新 2022年8月25日)
- 定義: 「1 つのアートメッシュに複数の回転デフォーマを設定して、なめらかに変形させる機能」「長い髪の毛、揺れるひも等、細長いアートメッシュで柔らかな変形の効果が期待できる簡易スキニング機能」「(3D のように自由な変形ができるスキニングは今後の対応を予定)」— [スキニング JA](https://docs.live2d.com/cubism-editor-manual/skinning/) / [Skinning EN](https://docs.live2d.com/en/cubism-editor-manual/skinning/)
- 仕組み: 「1 つのアートメッシュに複数の回転デフォーマを設定すると、回転デフォーマ同士の中間でアートメッシュが自動分割され、グルーで貼り合わされる」— 同上
- 適用前の注意: 「対象のアートメッシュにデフォーマの親子関係を構築してから適用する方法を推奨」。後から親に回転デフォーマなどを入れると、アニメーションワークスペースで変形パスが意図しない動きになることがある — 同上
- 適用後の注意: パラメータがパレットの最下部に自動生成される。「ビュー上でうっかり回転を足すとキーフォームが変わる」のでスライダで確認する — 同上
- 方法 1(回転デフォーマから): [回転デフォーマ作成ツール] で回転デフォーマを置く → アートメッシュと回転デフォーマを全部選んで [モデリング] → [スキニング] → [スキニング]。分割されたアートメッシュとグルーが 1 つのパーツにまとまり、元のアートメッシュは非表示で残る。続けて [回転デフォーマにパラメータを生成]: 回転デフォーマ 1 つにつきパラメータ 1 つ。「デフォルトでは角度の範囲が『30』で、真ん中を『0』として −30〜30」— 同上
- 方法 2(変形パスから。こちらが推奨): 「変形パスからのスキニングはパラメータも自動生成されるので推奨」。最初に打ったコントロールポイントから回転デフォーマが作られるので「髪なら根元から毛先へ」打つ。[モデリング] → [スキニング] → [変形パスをスキニングに使用]。パラメータ名 = 選んだアートメッシュの名前、「パラメータの範囲はデフォルトで −45〜45」— 同上
- Tips: 「変形パスを回転デフォーマに変換する時、変形パスの中間にも回転デフォーマが自動生成される」— 同上
- 推奨バランス(原文): 「例1: メッシュの自動生成による点の間隔 100・変形パスの頂点数 3(等間隔)」「例2: メッシュの自動生成による点の間隔 50・変形パスの頂点数 4(等間隔)」— 同上
- 失敗時: ダイアログが出たら Undo して「アートメッシュのメッシュを細かく割る」か「回転デフォーマ / 変形パスのコントロールポイントの間隔を広げる」— 同上
- 複製: 「関連する回転デフォーマやグルーなどのオブジェクトもあわせてコピーする。含めないとスキニングの状態が正しく再現されないことがある」— 同上
- 揺らし方: 物理演算を設定すると、モデルの動きに合わせてリアルタイムに揺れる — 同上
- アニメーションビューの編集レベル: 1 = 回転デフォーマを操作、2 = 変形パスを操作(「変形パスのコントロールポイント数はスキニングの回転デフォーマの半分」)、3 = モデル全体のバウンディングボックスのみ — [Level edit EN](https://docs.live2d.com/en/cubism-editor-manual/edit-level/)

関連する変形の道具
- 変形パス: 「アートメッシュに大きな変形を付けたい時、髪や長い布のような柔らかい変形に」。1 枚に複数設定できる(マントのような広い面)。[線変形の幅] を大きくすると頂点同士が形を保とうとして「アートメッシュの裏返りを防止」、小さくすると裏返るような大きな変形になる。[線変形の硬さ] 100% = 形を保ちながらゆるやかに、0% = 大きく変形 — [変形パス JA](https://docs.live2d.com/cubism-editor-manual/deformpath/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/deformpath/)
- 揺れの動きの自動生成(5.1): ワープデフォーマに変形を付ける機能で、「回転デフォーマを使った揺れは対象外」— [Auto Generation of Sway Motion EN](https://docs.live2d.com/en/cubism-editor-manual/auto-generation-of-sway-motion/)

### Inferences
- スキニングが作る物は「分割された短冊のアートメッシュ + それぞれの親の回転デフォーマ + 短冊同士をつなぐグルー」。つまり「関節 = 回転デフォーマ、継ぎ目 = グルー」という、公式が腕の関節に使う部品と同じ組み合わせを 1 枚絵に自動で作る機能と読める。
- 「変形パスの頂点数 3 → 中間にも回転デフォーマが生成」「コントロールポイント数は回転デフォーマの半分」から、頂点 3 個なら回転デフォーマは 5 個前後、4 個なら 7 個前後になると推測できる(正確な個数の式は本文に無い)。
- 推奨バランスは「メッシュの点の間隔(100 や 50)に対して、回転デフォーマの間隔が十分広いこと」を求めている。分割線の両側にメッシュの頂点の列が必要だからと推測される(失敗時の対処が「メッシュを細かく」か「間隔を広げる」である点と合う)。
- 公式はスキニングを腕に使うことを勧めても禁じてもいない。「簡易」「細長い」「3D のような自由な変形は今後」という書き方から、太さがあり継ぎ目の見た目が大事な腕には想定されていないと読むのが自然。

### Gaps
- スキニングの関節数の上限、分割位置の規則、生成されるグルーの重みの初期値は本文に無い。
- グルーを「腕の関節(肘)」に使う手順として明記した公式の文は見つからなかった(公式の例は 首・右肩・左肩)。グルーのページ冒頭の動画の中身は読んでいない。
- 日本語版スキニングの最終更新(2022年8月25日)と英語版(04/07/2026)で日付が食い違うが、本文の数値(30、−45〜45、100・3、50・4、複製の注意)は一致していた。

## 5. パラメータによる描画順の変更と、手の形・腕のポーズの切り替えについて

### Takeaway
描画順は 0〜1000 の値で、形と同じようにパラメータのキーで変えられる。複数をまとめて前後させる時はパーツ単位の「描画順グループ」が推奨。腕の差し替えは、パラメータを増やさずに「腕セットごとに別パーツにして、パーツの表示・非表示(モーションのパーツ不透明度、ステップ)で切り替え、pose3.json のグループで 1 つだけ表示・フェード 500ms」が公式の方式。

### Cited Findings

描画順(Updated 03/13/2025)
- 「描画順は 0〜1000 までの値で、大きい値の描画オブジェクトが前面に表示される」— [描画順について JA](https://docs.live2d.com/cubism-editor-manual/draworder/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/draworder/)
- 値が等しい時: 現行は「[パーツ] パレット一覧で上にあるパーツが前面」。旧マニュアル(Cubism 2)は「下にあるパーツが前面」と逆 — [描画順について JA](https://docs.live2d.com/cubism-editor-manual/draworder/) / [Cubism 2 描画順について](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/drawable-object/drawing-order-03)
- 「描画順は、形状(キーフォーム)と同じようにパラメータに割り当てて、パラメータ値によって変化させることができる」— [描画順について JA](https://docs.live2d.com/cubism-editor-manual/draworder/)
- 「複数のオブジェクトの描画順をパラメータで制御したい場合は、描画順グループの使用を推奨」— 同上
- 新規アートメッシュの描画順は、インスペクタの現在値(直前に選んだオブジェクトかパーツ)になる。ボタンで 1・10・100 刻み。一括変更([すべてのアートメッシュの描画順を変更] = 自動 / 間隔指定、[アートメッシュの描画順を一括変更] = 初期値と間隔で上から順に)— 同上
- パーツパレットの並びを変えても「描画順の値が優先されるのでキャンバスの表示は変わらない」— [Parts palette EN](https://docs.live2d.com/en/cubism-editor-manual/partspalatte/)

描画順グループ(Updated 09/06/2018)
- 「パーツ自体に描画順を設定し、中のオブジェクトを一時的に親グループと同じ描画順にする機能」「パーツ自体を 1 枚のレイヤーのように振る舞わせられる」「描画順が徐々に変化するなどの不自然な効果を防ぎ、順序を管理しやすい」— [Draw order group EN](https://docs.live2d.com/en/cubism-editor-manual/drawing-order-group/)
- グループ内の描画順はローカル(そのパーツの中だけの順)。解除すると元のグローバルな描画順に戻る — 同上
- 「パーツの描画順はデフォルトで『500』の設定値を持っているが、グループにすることでその値が有効になる」「グループ化したパーツは、描画順のキーフォームをパラメータに設定できる」— [描画順グループ JA](https://docs.live2d.com/cubism-editor-manual/drawing-order-group/)
- 用途の例: 「1 つのモデルファイルの中で複数のモデルを管理しやすい。人の前後を犬が走り回る、などができる」— 同上 [EN](https://docs.live2d.com/en/cubism-editor-manual/drawing-order-group/)

描画順をまとめて直す・負荷
- マルチキー編集: 複数のキーフォームの 描画順(0〜1000)・不透明度(0〜100%)・乗算色・スクリーン色 を一括で上書き / 加算できる。例: 4 × 2 = 8 個のキーフォームの描画順を一度に 800 へ。一部のキーだけ 500 → 800 も可(Updated 06/05/2025)— [Multiple Keys Editing EN](https://docs.live2d.com/en/cubism-editor-manual/multi-key/)
- 「パラメータで描画順が変わる変形を設定すると、(描画設定の)切り替え回数の予測が難しくなる」。切り替えが増える要因は テクスチャ・ブレンド方式・クリッピングの有無 の違い — [Performance EN](https://docs.live2d.com/en/cubism-editor-manual/performance/)
- 5.0 以降、ブレンドシェイプは 回転デフォーマ・不透明度・描画順・乗算色・スクリーン色・拡張補間・グルー にも使える — [5.0 新機能 EN](https://docs.live2d.com/en/cubism-editor-manual/new-function5-0/)

腕の切り替え(モデル側)
- 「腕など複数パターンの原画があり、モーションごとに違うパターンを表示したい」時の準備: (1) モデル上で切り替えるパーツを分ける、(2) アニメーションで切り替えるパーツにキーを打つ、(3) Original Workflow で組み込むなら Viewer で pose3.json を作る(Updated 07/03/2020)— [Create Motion with Pose Switching EN](https://docs.live2d.com/en/cubism-editor-manual/change-pose/)
- 「複数の腕を持つモデルは、切り替える腕ごとに別のパーツにする」。MOC3 の書き出しは、切り替える全パーツを表示した状態で行う(または [非表示のパーツを書き出す] にチェック)。書き出されなかったパーツは切り替えられない — 同上
- 旧マニュアルの理由の説明: 「腕の切り替え」パラメータを作って不透明度を変える方法だと「腕に関するパラメータが 1 項目増えて、腕の動きのパラメータ設定が複雑になる」ので、「パラメータではなくパーツの表示・非表示を使うと簡単に実装できる」。サンプル「ハル」は腕セット A・B の 2 セット 4 本の腕をそれぞれ 1 パーツにしている — [Cubism 2 腕の切り替えがあるモデル](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/models/change-arms)

腕の切り替え(モーション側)
- モデルトラックの [Live2D パーツ表示] で、切り替える全パーツにキーを打つ。表示 = 100、非表示 = 0。キーは 0 フレーム目に入れる。3 つ以上でも同じ — [Create Motion with Pose Switching EN](https://docs.live2d.com/en/cubism-editor-manual/change-pose/)
- 「『Live2D パーツ表示』のカーブの種類はステップにする(既定はステップ)。ほかの種類だと意図しない動きになる可能性」— [Pose Settings EN](https://docs.live2d.com/en/cubism-editor-manual/pose-setting/)
- 旧マニュアル: 「基本的にモーション中に腕の切り替えを行わない」(表示切替は 0 と 1 しかなく、途中で切り替えると不透明度の変化なしに一瞬で切り替わるため)— [Cubism 2 腕の切り替えがあるモーション作成](https://sites.google.com/cybernoids.jp/cubism2/editor/animator/technic/animator_arms_mtn)

pose3.json(Viewer for OW、Updated 07/03/2020)
- [ファイル] → [追加] → [ポーズ] で pose3.json を追加。パーツ ID の一覧からグループ番号を付ける。「同じグループ番号のパーツは、そのグループで 1 つしか表示されない」— [Pose Settings EN](https://docs.live2d.com/en/cubism-editor-manual/pose-setting/)
- サンプルの割り当て: Part01ArmLA001(左腕・腕セット A・衣装 1)→ 0、Part01ArmRA001 → 1、Part01ArmLB001 → 0、Part01ArmRB001 → 1。腕セットごとに 1 パーツの簡単な構成なら Part01ArmA001 → 0、Part01ArmB001 → 0 — 同上
- 親子設定: 別衣装の腕パーツ(Part01ArmLA002 など)には parent ID に Part01ArmLA001 を入れると、親と同じ切り替えをする。親を複数登録したくなったら親子を入れ替えられないか検討する。「子のポーズ設定の番号を小さくする(Framework は番号の小さい方から計算する)」— 同上
- フェード時間: 「Fade(ms)」スライダ。「デフォルト値は 500」— 同上
- 衣装ごとに MOC3 を複数作っても、共通の pose 設定ファイル 1 つを使える — 同上

SDK 側の動き(Updated 01/29/2026)
- 「ポーズは、複数の似たパーツ(右手 A と右手 B のように同時に表示すると破綻する物)のうち 1 つへの切り替えを、モーションに基づいてフェードさせる機能」— [About Pose (SDK) EN](https://docs.live2d.com/en/cubism-sdk-manual/pose/)
- モーション再生はパーツ不透明度を直接は触らず、同じ ID の(仮想の)パラメータへ上書きする。モーション切り替え時のフェードはせず上書きだけ。ポーズ機能が更新の最後にグループごとに表示パーツを決める — 同上
- 「パーツ操作のカーブはステップを推奨。リニアなどを選んだ場合は 0.001 より大きくなった時に表示状態と判定」— 同上
- 「非表示にする側の新しい不透明度は、表示する側の不透明度との関係で、背景が透けない水準まで下げる」— 同上
- parent ID(Link)の例: PartManteL001 の Link に PartArmLB001・PartArmLC001。「Link は親子関係で、親パーツへの不透明度操作が無ければ連動しない。子同士は連動しない」— 同上

クロスフェードをきれいに見せる
- 「クロスフェードで切り替えると、重なったアートメッシュが目立つことがある(肘と肩の付け根のテクスチャの重なり)」。対策: 原画側 =「重なる範囲をできるだけ少なくする」「重なるテクスチャの輪郭をぼかす」、モデリング側 =「重なりが減るように変形する」。確認方法: 背景色を変え、対象のアートメッシュの不透明度を 50% にして重なりを見る — [Create Motion with Pose Switching EN](https://docs.live2d.com/en/cubism-editor-manual/change-pose/)(旧マニュアルは 70% で確認 — [Cubism 2 クロスフェードによる腕の表示切り替えを綺麗にする](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/tips/switching-arms))
- 5.3 のオフスクリーン描画: パーツ単位で「複数のオブジェクトを描いてから、全体の不透明度を変える」ことができ、「パーツ内のオブジェクトの重なりを気にせず不透明度を調整できる」。有効にすると描画順グループも必ず有効になる。不透明度・乗算色・スクリーン色にキーを打てる。使うほど描画負荷とメモリが増えるので「必要最小限に」— [Offscreen drawing EN](https://docs.live2d.com/en/cubism-editor-manual/offscreen-drawing/) / [5.3 の注意点 EN](https://docs.live2d.com/en/cubism-editor-manual/cubism5-3-notes/)

キーの範囲外で消える性質とマスク
- 「パラメータ上にキーフォームが 1 つしかない場合、オブジェクトはそのキーの値の時だけ表示される。常に表示したいなら、変形しなくても両端にもキーを入れる」— [Add/Delete Keys EN](https://docs.live2d.com/en/cubism-editor-manual/edit-parameters/)
- 「腕の切り替えなどで、キーフォームの範囲外に出ると表示が消える効果」を使う時、消える側をクリッピングマスクにしていると、マスクが全部非表示になった時にクリッピング自体が解除される。回避策: 空のアートメッシュ(当たり判定用アートメッシュ)を、常に表示されるマスクとして一緒に指定する — [Clipping Mask EN](https://docs.live2d.com/en/cubism-editor-manual/clipping-mask/)

クリッピングマスク(関節・目に関係する数値)
- マスクにしたいアートメッシュの ID を、切り抜かれる側の [クリッピング ID] に入れる。カンマ区切りで複数指定可 — 同上
- SDK の標準のマスク上限: Native = 36 / モデル(_useHighPrecisionMask を true にすると描画ごとに生成で上限なし)、Web = 36 / モデル、Unity = 64 / シーン。枚数は ID の並びの種類で数える — 同上
- 「環境によってはクリッピングの負荷が大きい。必要最小限にすることを推奨」「マスクのメッシュが画面の広い範囲を占めると、マスクの解像度が下がる。大きなマスクは避ける」— 同上 / [Performance EN](https://docs.live2d.com/en/cubism-editor-manual/performance/)
- 口は「クリッピングより、肌色の塗りで隠す方を推奨」(クリッピングは負荷になり、線画からはみ出しやすく、変形が大きいほど手間が増える)— [Basic Tutorial 1 EN](https://docs.live2d.com/en/cubism-editor-tutorials/psd/)
- マスクの輪郭の半透明部分から下の色が透けて白い縁に見える時: マスク用アートメッシュを複製して少し大きくし、不透明度 0% にしてそちらをマスクに指定する — [Clipping Mask EN](https://docs.live2d.com/en/cubism-editor-manual/clipping-mask/)

### Inferences
- 「腕が体の前 / 後ろに回る」を 1 本の腕で作る公式の道具は、(a) 腕のパーツを描画順グループにして、パーツの描画順(既定 500)にパラメータでキーを打つ、(b) 腕セットを 2 つ作ってパーツ表示で切り替える、の 2 つ。公式が腕で実例として書いているのは (b)。
- 描画順グループの説明にある「描画順が徐々に変化するなどの不自然な効果」は、個々のアートメッシュに別々に描画順のキーを打つと、途中のパラメータ値で一部だけ前後が入れ替わる状態が起きることを指していると読める。
- 手の形の切り替えは、公式の文書上は腕と同じ仕組み(別パーツ + パーツ表示 + ポーズのグループ)で扱う想定。SDK のポーズの説明が「右手 A と右手 B」を例にしている。
- 5.3 のオフスクリーン描画は、腕セットのクロスフェード中に肘・肩の重なりが濃く見える問題(公式が昔から「輪郭をぼかす」で対処してきた物)をパーツ単位の不透明度で解ける機能だが、公式はその用途を腕の例としては書いていない。

### Gaps
- 描画順のキーの間の値がどう補間されるか(線形に動くのか、どこで切り替わるか)は本文に無い。
- 「腕を体の前後に回す」公式の手順(どの値を使うか)は見つからなかった。
- 手の形の差分(グー・パー・ピースなど)を作る公式の手順・数値は、公開の文字資料には無い(JUKU の「#3 手周りのモデリング」は有料)。
- pose3.json の Viewer 側の説明(日本語版)は英語版と同じ内容か、数値(500)以外は 1 行ずつは照合していない。

## 6. 標準パラメータ ID・範囲・キーの数

### Takeaway
標準パラメータリスト(Updated 08/26/2021、日英で値は一致)は ID・最小・既定・最大・向きを決めているが、キーの数は決めていない。キーの数はチュートリアルの実演から拾える: 開閉(目・口)と腕上げは 2 点、角度・眉・目玉・髪揺れ・体は 3 点、XY の掛け合わせは 3 × 3 = 9。

### Cited Findings

原則
- 「目、口などは、普通に閉じた状態を 0、普通に開いた状態を 1」「しっかり閉じる・大きく開くなどは、0.1 刻みで範囲外を足してよい」「特別な事情が無い限り、このルールに合わせることを推奨」— [標準パラメータリスト JA](https://docs.live2d.com/cubism-editor-manual/standard-parameter-list/) / [EN](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/)
- 仕様に決まりが無ければ、ID も範囲も標準パラメータリストの値を使うことを推奨(同じ ID にするとモーションを共有しやすい)— [About Parameters EN](https://docs.live2d.com/en/cubism-editor-manual/parameter/)

標準パラメータリスト(名前 / ID / 最小 / 既定 / 最大 / 向き。※ = 必要があれば入れる)— すべて [EN](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/) / [JA](https://docs.live2d.com/cubism-editor-manual/standard-parameter-list/)

| 名前 | ID | 最小 | 既定 | 最大 | + の向き・備考 |
|---|---|---|---|---|---|
| 角度 X | ParamAngleX | -30 | 0 | 30 | 画面右を向く。−30〜30 より大きく回すなら −45〜45 など |
| 角度 Y | ParamAngleY | -30 | 0 | 30 | 上を向く |
| 角度 Z | ParamAngleZ | -30 | 0 | 30 | 画面右へ(傾き) |
| 左目 開閉 | ParamEyeLOpen | 0 | 1 | 1 | 目を開く。さらに開くなら最大 1.5・2、強く閉じるなら最小 −0.5 など |
| 左目 笑顔 | ParamEyeLSmile | 0 | 0 | 1 | 笑顔の目 |
| 右目 開閉 | ParamEyeROpen | 0 | 1 | 1 | 同上 |
| 右目 笑顔 | ParamEyeRSmile | 0 | 0 | 1 | 同上 |
| 目玉 X | ParamEyeBallX | -1 | 0 | 1 | 右を見る |
| 目玉 Y | ParamEyeBallY | -1 | 0 | 1 | 上を見る |
| 目玉の拡大縮小※ | ParamEyeBallForm | -1 | 0 | 1 | −1 で小さく、1 で大きく |
| 左眉 上下 | ParamBrowLY | -1 | 0 | 1 | 眉を上げる |
| 右眉 上下 | ParamBrowRY | -1 | 0 | 1 | 眉を上げる |
| 左眉 左右 | ParamBrowLX | -1 | 0 | 1 | − で眉を寄せる |
| 右眉 左右 | ParamBrowRX | -1 | 0 | 1 | − で眉を寄せる |
| 左眉 角度 | ParamBrowLAngle | -1 | 0 | 1 | − で怒り |
| 右眉 角度 | ParamBrowRAngle | -1 | 0 | 1 | − で怒り |
| 左眉 変形 | ParamBrowLForm | -1 | 0 | 1 | − で怒り |
| 右眉 変形 | ParamBrowRForm | -1 | 0 | 1 | − で怒り |
| 口 変形 | ParamMouthForm | -1 | 0 | 1 | + 笑顔、− 怒り |
| 口 開閉 | ParamMouthOpenY | 0 | 0 | 1 | 口を開く。さらに開くなら最大 1.5 など |
| 照れ | ParamCheek | 0 | 適宜 | 1 | 赤面 |
| 体の回転 X | ParamBodyAngleX | -10 | 0 | 10 | 画面右を向く |
| 体の回転 Y | ParamBodyAngleY | -10 | 0 | 10 | 画面上へ動く |
| 体の回転 Z | ParamBodyAngleZ | -10 | 0 | 10 | 画面右へ傾く |
| 呼吸 | ParamBreath | 0 | 0 | 1 | 息を吸う |
| 左腕 A※ | ParamArmLA | -30 | 0 | 30 | 左腕 A を広げる。可動域が大きければ 50・100、小さければ 10 |
| 右腕 A※ | ParamArmRA | -30 | 0 | 30 | 右腕 A を広げる |
| 左腕 B※ | ParamArmLB | -30 | 0 | 30 | 左腕 B を広げる |
| 右腕 B※ | ParamArmRB | -30 | 0 | 30 | 右腕 B を広げる |
| 左手※ | ParamHandL | -10 | 0 | 10 | 左手を変形 |
| 右手※ | ParamHandR | -10 | 0 | 10 | 右手を変形 |
| 髪揺れ 前 | ParamHairFront | -1 | 0 | 1 | 画面右へ。通常は物理演算で動かす |
| 髪揺れ 横 | ParamHairSide | -1 | 0 | 1 | 同上 |
| 髪揺れ 後 | ParamHairBack | -1 | 0 | 1 | 同上 |
| 髪揺れ ふわ※ | ParamHairFluffy | -1 | 0 | 1 | 髪が広がる |
| 肩をすくめる※ | ParamShoulderY | -10 | 0 | 10 | 肩をすくめる |
| 胸揺れ※ | ParamBustX / ParamBustY | -1 | 0 | 1 | 右へ / 上へ揺れる |
| 全体の左右※ | ParamBaseX | -10 | 0 | 10 | 画面右へ動く |
| 全体の上下※ | ParamBaseY | -10 | 0 | 10 | 画面上へ動く |

- 旧 ID(Cubism 2)は PARAM_ANGLE_Z、PARAM_BODY_ANGLE_X、PARAM_ARM_L_A、PARAM_ARM_R_B、PARAM_BUST_Y、パーツは PARTS_01_ARM_L_A_001 の形 — [Cubism 2 腕の切り替えがあるモーション作成](https://sites.google.com/cybernoids.jp/cubism2/editor/animator/technic/animator_arms_mtn)

キーの数(公式の実演に出てくる値)
- キーの追加ボタンは [キーの 2 点追加] と [キーの 3 点追加]。3 点の例は −1.0 / 0 / 1.0 — [Add/Delete Keys EN](https://docs.live2d.com/en/cubism-editor-manual/edit-parameters/)
- 角度 Z(顔の回転デフォーマ): 3 点。「左右それぞれ 10 度動かす」— [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)。旧マニュアルは「−30」「0」「30」の 3 点で、30 と −30 でハンドルを傾ける — [Cubism 2 入門 #05](https://sites.google.com/cybernoids.jp/cubism2/tutorials/beginner-tutorial/05)
- 髪揺れ 前: 3 点 — [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 腕(ParamArm、0〜30): 2 点 — 同上
- 体の回転 Y: 3 点。「足が浮くとモーションを付けにくいので、足が地面から離れないように変形する」— 同上
- 体の回転 Z: 「横に平行移動させるのではなく、弧を描くように変形する」「男性キャラは重心を移す動きにするとよい」— 同上
- 角度 X・角度 Y: 各 3 点。斜めは [四隅の形状を自動生成] で作る(パラメータ 1 = 角度 X、2 = 角度 Y)— [Basic Tutorial 5 EN](https://docs.live2d.com/en/cubism-editor-tutorials/xy/) / [Automatic Generation of Four Corner Forms EN](https://docs.live2d.com/en/cubism-editor-manual/synthesize-corners/)
- 目玉 X・目玉 Y: 各「−1」「0」「1」の 3 点で 3 × 3 = 9 通り — [Keyforms (Make X, Y Movements) EN](https://docs.live2d.com/en/cubism-editor-manual/keyform-xydirection/)
- 眉 変形・角度・左右・上下: 各「−1」「0」「1」の 3 点 — [Keyforms (Parent-Child Hierarchy Movement) EN](https://docs.live2d.com/en/cubism-editor-manual/keyform-parent-chilid-relation/)
- 目の開閉: [キーの 2 点追加]。口の開閉: 2 点 — [Basic Tutorial 3. Adding Facial Expressions EN](https://docs.live2d.com/en/cubism-editor-tutorials/expression/)
- 例として「左目 開閉 に 4 つ、左目 笑顔 に 2 つのキーフォーム(4 × 2 = 8)」というモデルが出てくる — [Multiple Keys Editing EN](https://docs.live2d.com/en/cubism-editor-manual/multi-key/)
- スキニングで自動生成されるパラメータ: 回転デフォーマから = −30〜30、変形パスから = −45〜45 — [Skinning EN](https://docs.live2d.com/en/cubism-editor-manual/skinning/)
- 3D 回転表現の適用: キーが無いパラメータには「既定値・最小値・最大値の 3 点」を打つ。既定値が正面、最小が左(下)、最大が右(上)。既定値にキーが無いとエラーで中止 — [Application of 3D Rotation Expression EN](https://docs.live2d.com/en/cubism-editor-manual/apply-3d-rotation-expression/)
- ブレンドシェイプのパラメータは「最小 0、既定 0、最大 1」を推奨 — [Blend Shape EN](https://docs.live2d.com/en/cubism-editor-manual/blend-shape/)
- スライダでキーを足すと割り切れない値になることがある(キーフォーム編集ダイアログで直す)— [Add/Delete Keys EN](https://docs.live2d.com/en/cubism-editor-manual/edit-parameters/)

### Inferences
- 標準リストの範囲は「実際の回転角」と一致させる決まりではない。基本チュートリアルは角度 Z(範囲 −30〜30)の両端で顔を 10 度しか回していない。腕の備考(50・100・10)も「範囲の数字 = 可動域の大きさの目安」という扱い。
- 体の回転が ±10、顔の角度が ±30 という比は、標準パラメータが想定する動きの大きさの比(体は顔の 3 分の 1)を表していると読める。
- 公式の実演では、関節を回す系(腕)でも中間キーを増やしていない。回転デフォーマは角度の補間なので 2 点で縮みが出ないため、と推測される。

### Gaps
- 標準パラメータリストはキーの数を定めていない。部位ごとの「標準のキー数」という公式の表は無い。
- 脚のパラメータ(グループ ID の ParamGroupLegs / LegL / LegR はあるが、個別の標準 ID は無い)、肘・手首・指の標準 ID は載っていない。
- 「照れ」の既定値は「適宜」(キャラクターごとに決める)とだけある。

## 7. メッシュの裏返り・回転しすぎで変形が壊れる件についての公式の記述と、避け方

### Takeaway
公式は「何度を超えると壊れる」という角度の閾値は書いていない。書いているのは仕組みと対処: アートメッシュやワープを大きく回すと線形補間で縮む → 回転デフォーマを使うか拡張補間を使う、ポリゴンが内側に入り込むと裏返る → 頂点の配置に注意する(見せたくなければカリング)、変形パスは幅で裏返りを防げる、メッシュは正三角形に近く・線をまたぐ頂点を打つ。

### Cited Findings

縮み(線形補間)
- 「アートメッシュまたはワープデフォーマを大きく回転させようとすると、補間の形状が縮む」「各頂点が直線の最短ルートで動くため、一度縮んだ形を経由する」「形を変えずに回したい場合は回転デフォーマを使う」— [デフォーマについて JA](https://docs.live2d.com/cubism-editor-manual/deformer/)
- 拡張補間(Cubism 4.0〜): 「キーフォーム間を直線ではなく曲線で補間」「回転デフォーマを使わずにワープやアートメッシュを直接回すと、中間が縮んだような動きになる」→ 拡張補間を設定すると円や曲線の軌道になる。種類は [楕円補間](点数とスケールを調整。円軌道)と [SNS 補間](点数だけ。既定の「5」で十分きれいな軌道)。拡張補間には「パラメータのキーが 3 点以上必要」(Updated 12/14/2023 / 09/04/2019)— [About Extended Interpolation EN](https://docs.live2d.com/en/cubism-editor-manual/extended-interpolation/) / [Interpolation Type EN](https://docs.live2d.com/en/cubism-editor-manual/extended-type/)
- 拡張補間の注意: 実体は「キーフォームの間に指定した数のキーフォームを自動生成」する物で、複数パラメータの物に設定するとキーが掛け算で増え、モデルのファイルが大きくなり読み込みが遅くなる(実行時の性能への影響は小さい)。「2 つのパラメータを掛け合わせる時は拡張キーを 10 点未満に」「点数 20(最大)の時はキーの間隔を 0.03 以上に(0.03 未満だとファイルに異常が出る可能性)」— [About Extended Interpolation EN](https://docs.live2d.com/en/cubism-editor-manual/extended-interpolation/)
- 楕円補間のスケールを上げすぎると「軌道が振れすぎて警告が出る。オブジェクトが大きく崩れるので値を下げる」— [Interpolation Type EN](https://docs.live2d.com/en/cubism-editor-manual/extended-type/)

裏返り
- 旧マニュアル「ポリゴンの"裏返り"」: 「描画オブジェクトのポリゴンは、その描画オブジェクトの内側に入りこんでしまうと裏返りを起こす」「内側に入りすぎると絵が反転した"裏"が見える」「絵が反転する表現に利用もできるが、それ以外ではモデルが動いた時に目立つので、裏返りが起きないようポリゴンの配置に注意して動かす必要がある」— [Cubism 2 ポリゴンの"裏返り"](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/tips/porigon)
- カリング: 「ポリゴンの裏面を描画しない機能」。既定は [オフ](両面描画)。オン = 裏返った時に描画されない。「裏返った時に消えてほしい部品はオン、裏返して左右反転した部品を作りたい時はオフ」— [About ArtMeshes EN](https://docs.live2d.com/en/cubism-editor-manual/concept-of-artmesh/) / [JA](https://docs.live2d.com/cubism-editor-manual/concept-of-artmesh/)
- 変形パス: [線変形の幅] を大きくすると「アートメッシュの裏返りを防止したり、間隔をある程度保ったまま緩やかに変形」できる。小さくすると「頂点同士の影響が無くなり、裏返ったり大きく変形する」— [変形パス JA](https://docs.live2d.com/cubism-editor-manual/deformpath/)

メッシュの割り方(壊れにくくするための公式の指針)
- 取り込み直後のアートメッシュは頂点が最小限(チュートリアルの表現では 4 頂点)。「頂点が少なすぎて思った変形にならないので、少し細かく割る」。まず全選択して [メッシュの自動生成] を既定値でかける — [Basic Tutorial 2. Preparing to Move the Illustration EN](https://docs.live2d.com/en/cubism-editor-tutorials/import/) / [About ArtMeshes EN](https://docs.live2d.com/en/cubism-editor-manual/concept-of-artmesh/)
- 「全部を細かくするとデータ量が大きくなりすぎる」(SDK を使わない動画用途なら気にしなくてよい)— [About ArtMeshes EN](https://docs.live2d.com/en/cubism-editor-manual/concept-of-artmesh/)
- 自動生成のプリセットは 3 つ: 「標準」「変形度合い(小)」「変形度合い(大)」。設定項目: 点の間隔(外側)、点の間隔(内側)、境界のマージン(外側)、境界のマージン(内側)、境界の最小マージン、境界の最小点数(3 = 三角形が最小、4 = 四角形が最小)、透明とみなすアルファ値(0〜255、通常 0)。数値は「テクスチャサイズ 1024 の時のピクセル数」が単位(10 を指定して 2048 なら実際は 20)(Updated 03/03/2026)— [Automatic Mesh generator EN](https://docs.live2d.com/en/cubism-editor-manual/mesh-edit/)
- 「パラメータを設定した後の自動生成は、形が変わるので推奨しない」「キーフォームを変えてから自動生成すると変形が元の形にリセットされることがある」— 同上
- 5.0 で自動生成の精度が上がり「眉のような細長いアートメッシュを均等に割れる」。外側と内側の密度を別々に調整できる — [5.0 新機能 EN](https://docs.live2d.com/en/cubism-editor-manual/new-function5-0/)
- 手動で割る部位: 「眉、まつ毛、口は大きく変形することが多いので、手動で割ってきれいな形にする」。眉 = 囲む三角形を作る、または眉の中央に線を通す(線の幅は均一に)。まつ毛 = 大きく変形するので少し細かく、中央に線を通す。口 = 唇の線の上に線を通し、境界を肌色の範囲で囲む(上唇も下唇も打ち直す)— [Basic Tutorial 2 EN](https://docs.live2d.com/en/cubism-editor-tutorials/import/)
- 手動で割る時の一般の指針(原文): 「• Make a nice equilateral triangle(きれいな正三角形にする)」「• Add a point across the line(線をまたぐように点を打つ)」— 同上
- 「メッシュが絵を完全に囲んでいないと、メッシュの外の絵は表示されない。完全に囲むように割る」— 同上
- [点の追加](ブラシでなぞった範囲の頂点を細かく再分割)、[4 分割](メッシュの形を保ったまま 4 分割。「形は変えたくないが動きをなめらかにしたい時」)、[ストロークによるメッシュ割り(ベータ)](線を引いて帯状のメッシュを作る。メッシュ幅の頂点数は 1・2・3 の 3 通り)、ミラー編集(Updated 07/30/2026)— [Edit Mesh manually EN](https://docs.live2d.com/en/cubism-editor-manual/mesh-edit-manual/)
- 三角形化: 3.0 以降は、五角形以上や点がうまくつながっていない所も「できるだけ自然に三角形を生成する」方式 — [About ArtMeshes EN](https://docs.live2d.com/en/cubism-editor-manual/concept-of-artmesh/)

そのほか「形が崩れる」と公式が書いている場面と対処
- スキニング適用時にダイアログが出たら: メッシュを細かく割る / 回転デフォーマや変形パスのコントロールポイントの間隔を広げる — [Skinning EN](https://docs.live2d.com/en/cubism-editor-manual/skinning/)
- グルー設定後にメッシュを編集する時は、バインドを解除してから(そのままだとメッシュの形がおかしくなることがある)— [Glue EN](https://docs.live2d.com/en/cubism-editor-manual/glue/)
- ブレンドシェイプは組み合わせによって形が崩れることがあり、[ブレンドシェイプの重みの制限設定] で抑える。「複数のブレンドシェイプで、1 つのオブジェクトの同じ性質を同時に操作するのは推奨しない」— [Blend Shape EN](https://docs.live2d.com/en/cubism-editor-manual/blend-shape/) / [ブレンドシェイプの重みの制限設定 JA](https://docs.live2d.com/cubism-editor-manual/limit-settings-for-blend-shape-weights/)
- 3.2 以前のワープは「台形にパースを付けた時に(特に直線の部分で)歪みが出ることがあった」→ 3.3 で改良 — [Warp Deformer EN](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)
- 腕を上げると細く見えた時は、アートメッシュにパラメータを付けて太さを直す — [Basic Tutorial 4 EN](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)
- 3D 回転表現の適用(5.1): 角度の範囲(回転の限界角度)とパース強度を指定して、X・Y 方向の回転の形を自動生成する。対象は アートメッシュ・アートパス・ワープ・回転デフォーマ。既存のキーフォームは上書きされるので、まだ編集していないオブジェクトに使うことを推奨 — [Application of 3D Rotation Expression EN](https://docs.live2d.com/en/cubism-editor-manual/apply-3d-rotation-expression/)

### Inferences
- 公式の説明をそのまま当てはめると、関節が壊れる原因は 2 種類に分けられる: (1) 頂点を直線で動かすことによる縮み(ワープ・アートメッシュのキーで回した時)、(2) 継ぎ目側の頂点が絵の内側へ入り込むことによる裏返り。(1) は回転デフォーマか拡張補間で消え、(2) は頂点の配置とグルーの重み、または絵の描き足しで避ける、というのが公式の道具立て。
- 「線をまたぐように点を打つ」「正三角形に近く」という指針は顔の部品向けに書かれているが、関節の継ぎ目(曲がる線)にもそのまま当てはまると考えられる。曲がる位置に頂点の列が無いと、その三角形の中では曲がれない。
- 回転デフォーマ自体は角度の補間なので、角度が大きくても子の形は壊れない(1 回転は ±360 度を足す、という記述と整合)。壊れるのは、回転デフォーマの子ではない隣の部品との継ぎ目。

### Gaps
- 「回転が何度を超えるとメッシュが破綻する」という数値の記述は、現行マニュアル・チュートリアル・旧マニュアルのどこにも見つからなかった。
- 自動メッシュのプリセット 3 種の既定の数値は、マニュアルでは画像(図 AutomaticMeshgenerator_12〜14)でしか示されていない。今回の制約(文字だけ)では読めていない — [Automatic Mesh generator EN](https://docs.live2d.com/en/cubism-editor-manual/mesh-edit/)
- 関節(肘・膝・肩)のどこに頂点を足すべきか、を述べた公式の文は見つからなかった(部位別の割り方が書かれているのは 眉・まつ毛・口 だけ)。
- 旧マニュアルの「形状作成のアドバイス」ページは図だけで本文がほぼ無い — [Cubism 2 形状作成のアドバイス](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/tips/advice)
