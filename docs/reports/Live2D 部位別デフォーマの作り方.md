# 袖の腕は切って丸い関節で回す

調べた範囲のプロは、腕や袖を「1 枚の絵のまま、回す量を少しずつ変えてなめらかに曲げる」作りにしていません。定番は、絵を**上腕・前腕・手**(必要なら袖、袖口の表と裏、脇)に切り分け、切り口を**関節の中心に合わせた円**で閉じて重ね、**肩 → 肘 → 手首の順に入れ子にした回転デフォーマ**で各部品を固いまま回し、形の直しだけを少ないキーで足す作りです。肘の内側の折れは「消す」のではなく重ね順で隠し、脇は専用の部品と胴体側の連動で埋め、手首は袖口を表と裏に割って「表 > 手 > 裏」の順ではさみます。深い曲げや高い腕上げは 1 本の腕で粘らず、描き直した別の腕に一瞬で差し替えます。Spine・Harmony・Moho も考え方は同じで、Spine の公式フォーラムの回答(回答者の所属は未確認)は「頂点の置き方でできることには限りがあり、十分曲げれば関節でつぶれる」と書いています。つまり今の自作道具の 3 つの症状(肘の内側の折れ重なり、脇の段差、袖口に入らない手首)は調整不足ではなく、作りそのものから来ています。数字は、公式の分割数(変換 5×5、ベジェ 2×2〜3×3)、腕の範囲(−30〜30)、キー 3 点、肘の形のキー最大 5 点などは取れましたが、「何度で壊れるか」「のりしろ何 px」「関節まわりの頂点の間隔」を数字で言った資料は 1 つも見つかりませんでした。

この報告は 5 本の調査ノート(公式マニュアル、日本語のモデラー記事、英語のチュートリアル、手と袖口と描画順、他ツールと文献)をまとめた物です。調査は文字だけで行われ、YouTube は自動字幕、Reddit は検索結果の抜粋で読んだ物が含まれます(該当する所に書きます)。有料の Live2D JUKU 本編は読めていません。また、第三者の保存サイト経由でしか読めなかった記事(有料の可能性がある物)の内容は、この報告から外しました。

言葉の説明を先に置きます。**デフォーマ**は絵を入れて動かす「入れ物」で、**ワープデフォーマ**は格子で形を曲げる入れ物、**回転デフォーマ**は形を変えずに角度で回す入れ物です。**アートメッシュ**は絵 1 枚に三角形の網を張った物、**キー**は「このパラメータの値の時はこの形」と覚えさせた点、**グルー**は 2 枚の絵の重なった頂点を留める機能、**描画順**は絵の前後を決める数字です。

## 腕は「3 つに切る・端を円で閉じる・回転を 3 段」が公式と個人の共通の型

### 回す物は回転デフォーマ、形を変える物はワープ、が公式の線引き

Live2D の公式マニュアルは使い分けをはっきり書いています。アートメッシュやワープデフォーマを大きく回すと、各頂点が直線の最短ルートで動くので**途中で一度縮んだ形を通る**。だから形を変えずに回したい物は回転デフォーマを使う、という説明です([デフォーマについて](https://docs.live2d.com/cubism-editor-manual/deformer/))。公式チュートリアルは回転デフォーマを「主に首、腕、脚に使う」と書いています([Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/))。

親子の組み合わせ 4 通りにも用途が割り当てられています。**回転(親)+ 回転(子)は「足や腕の関節の連結」**、回転(親)+ ワープ(子)は「回しながら形を変えられるので首など」、ワープ(親)+ ワープ(子)は眉や目、そして**ワープ(親)+ 回転(子)では、子の回転デフォーマとその中身は「変形されず、移動と回転だけ」受ける**ので「呼吸や肩のすくみ」に向く、という内容です([親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/))。旧マニュアル(Cubism 2)は腕の割り当てを「肩→上腕, 肘→前腕, 手首→手、それぞれ回転させることができる」と明記しています([Cubism 2 親子関係の組み合わせ](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/deformer/combination))。

原画の分け方も公式が決めています。「腕は上腕・前腕・手で分ける」、分けた時は隠れていた部分を描き足す、何度も直すのが大変なら最初から大きめに描く、という指示です([Basic Tutorial 1](https://docs.live2d.com/en/cubism-editor-tutorials/psd/))。ただし公式の基本チュートリアルの実演は、腕全体を回転デフォーマ 1 つに入れ、新しいパラメータ(範囲 0〜30)にキーを 2 点打って上げるだけで、上げた時に腕が細く見えた分はアートメッシュのキーで太さを直しています([Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/))。肘の継ぎ目の具体的な作り方は、公開されている公式の文字資料にはありません。

### 肘の作り方は個人モデラーの記事が埋めていて、答えは「円」

肘の具体策は個人の記事に集まっています。2018 年から 2026 年まで途切れずに出てくるのが「関節の端を丸く描く」です。上腕の肘側を半円に、前腕の切れ目は半円の真ん中を突っ切る形に描く([カワナミ 2018](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151))、上腕と前腕の関節側の端は丸く描く([ささめた 2026](https://note.com/sasametaru/n/n990a34a92d02))、関節を回転軸の中心に合わせてきれいな円に描けばグルー無しでもなめらかに動く([しららぎ 2024](https://coconala.com/blogs/2995247/413880))。大きく動かす腕では、**独立した正円の肘パーツ**を足す流派もあります。直径は前腕・上腕の幅と同じで([さらえみ 2022](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))、原画の段階で中心点つきの正円ガイドを別レイヤーに作り、回転デフォーマの中心と軌道を先に決めます([marunaru 2021](https://note.com/marunaru82/n/n03aea05f41d0))。初制作の反省記も「関節をある程度単純に動かすなら、原画の切り分けは球体関節式がほぼ最適解」と結論しています([sonar 2021](https://note.com/sonar_pic/n/n4056a2a30363))。

のりしろ(隣の部品の下に伸ばして描く量)を px や % で書いた資料は日本語にも英語にもありませんでした。ノートの読みでは、丸い端の半径(= 腕の幅の半分)がそのまま重なり量になるので数字が要らない、ということです(これは出典が直接言った数字ではなく推測です)。

### 腕まわりの部位別の表

表の「数字」は出典に書かれた値をそのまま写しています。パラメータの値(30 など)は角度そのものではありません。公式の実演は角度 Z(範囲 −30〜30)の両端で顔を 10 度しか回していませんし([Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/))、個人の例では「値 30 で回転 20°」([猫様の下僕姉弟の生活 2020](https://www.geboku-kyoudai.com/entry/Live2D-ArmTilt))や「値 10 で 360°」([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))と自由に割り当てています。

| 部位 | 絵の分け方 | 動かす道具と親子 | 継ぎ目と重ね順 | 出典にある数字 |
|---|---|---|---|---|
| 肩(付け根) | 上腕の付け根も丸く。大きく動かすなら肩にも円の関節([marunaru](https://note.com/marunaru82/n/n03aea05f41d0))。胴は肩の部品に重なる高さまで描く([ささめた](https://note.com/sasametaru/n/n990a34a92d02)) | 肩の回転デフォーマが腕の一番上の親。体のワープの子に置けば、腕は歪まず位置と向きだけ体についていく([公式](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)) | 胴と腕をグルーで留める。公式の例は胴に「首・右肩・左肩」の 3 か所([グルー](https://docs.live2d.com/cubism-editor-manual/glue/))。重みは色が急に変わらないようなだらかに塗る([Opal Altalune、自動字幕](https://www.youtube.com/watch?v=xsP0UGrX85I)) | 腕 A・B: −30 / 0 / 30(可動域が大きければ 50・100、小さければ 10)。肩すくめ ParamShoulderY: −10 / 0 / 10([標準パラメータ](https://docs.live2d.com/cubism-editor-manual/standard-parameter-list/))。公式実演は 0〜30 にキー 2 点 |
| 脇 | 脇を独立した部品にして腕をはさむ([ささめた](https://note.com/sasametaru/n/n990a34a92d02))。上腕に脇へ続く線を残さない([sonar](https://note.com/sonar_pic/n/n4056a2a30363)) | 腕のパラメータに、接している胴・襟・脇・胸の変形も一緒に入れる([恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb)) | 描画順は上から「胸 ▶ 腕 ▶ 脇 ▶ 背中」。グルーは脇を引き延ばす形([朝sin](https://note.com/asasinstudio/n/nbb0828a59425)) | 数字なし |
| 上腕 | 肘側の端を半円にする([カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151)) | 肩の回転の子。太さや奥行きの直しはアートメッシュのキーか、上腕(と肘の回転デフォーマ)を包むワープ([makotok1](https://note.com/makotok1/n/n66c575df14c9)) | 円の肘パーツを使う時、その両端のグルーは上腕に付ける([marunaru](https://note.com/marunaru82/n/n03aea05f41d0)) | 可動は「外側は水平より少し上、内側は若干背中に回り込むぐらい」([しららぎ](https://coconala.com/blogs/2995247/413880)) |
| 肘 | 半円の端、または正円の肘パーツ(直径 = 腕の幅)([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))。関節の近くに濃い影や柄を置かない([marunaru](https://note.com/marunaru82/n/n03aea05f41d0)) | 肘の回転デフォーマを円の中心に置く。まず変形なしで回して破綻しない状態を作り、そのあと肘の形をキーで足す([カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151)) | 上腕と前腕を直接グルーで留めると曲げきれない([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))。留めるなら肘に見える部分だけ([さらえみ グルー](https://saraemi.com/vtuber/2022/02/02/live2d_glue/)) | 肘の形のキーは「最大 5 点ほど」([カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151))。前腕の回転は「270° ぐらい」([しららぎ](https://coconala.com/blogs/2995247/413880))、0→0°・5→170°・10→360° の 3 キー([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)) |
| 前腕 | 袖と手も、前腕の回転デフォーマに一緒に入れる([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)) | 肘の回転の子として固いまま回す。手前に出す奥行きは別パラメータにして、ワープで縮め+拡大する([makotok1](https://note.com/makotok1/n/n66c575df14c9)) | 前腕と手を 1 つのパーツにまとめて「描画順グループ」にし、体と顔の前に出すキーを打つ([JUKU ダイジェスト、自動字幕](https://www.youtube.com/watch?v=kGPdqdbNnP8)) | 描画順の既定は 500。差し替えで手前に出す組は +100([Opal Altalune Part 5、自動字幕](https://www.youtube.com/watch?v=IWSwFfBgzNM)) |
| 手首 | 前腕の手首側と手のひら側の端をどちらも丸く描く([きぬたまゆ #2、自動字幕](https://www.youtube.com/watch?v=56imn6f2CrM))。手首は 180 度以上回らないので手描きの半円でよい(肘は正確な円)([JUKU ダイジェスト、自動字幕](https://www.youtube.com/watch?v=kGPdqdbNnP8)) | 手首の回転デフォーマに手のひらと指を入れ、手首に置く([きぬたまゆ #13、自動字幕](https://www.youtube.com/watch?v=UUPNAlTIOSA)) | 前腕と手のひらをグルーで留め、重みはグラデーションにする(片側に寄せると継ぎ目が失敗する)(同上)。黒い線が見えたら前腕の描画順を上げる([Opal Altalune Part 4、自動字幕](https://www.youtube.com/watch?v=xsP0UGrX85I)) | 左手・右手 ParamHandL/R: −10 / 0 / 10([標準パラメータ](https://docs.live2d.com/cubism-editor-manual/standard-parameter-list/))。追跡ソフトの手の角度は X −180〜180、Y −90〜90、Z −180〜180([nizima LIVE](https://docs.nizimalive.com/manual/handtracking-parameter-list/)) |
| 手 | 軽い作りは 6 部品(親指・人差し指・手のひら・中指・薬指・小指)([きぬたまゆ #2、自動字幕](https://www.youtube.com/watch?v=56imn6f2CrM))。追跡用は 1 本の指を 3 つに切り表裏を持つ([しららぎ](https://coconala.com/blogs/2995247/413880)) | 指は関節ごとの回転デフォーマ + 子のワープ(回転で大まかに、ワープでふくらみを直す)([CGbox](https://cgbox.jp/2020/05/11/live2d-hand-nigiru/)) | 形の違う手は別の絵にして不透明度で差し替える([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)) | 追跡用の手は 3 × 5 本 × 表裏 = 30、手のひら表裏を足して 32 部品、素手なら爪 5 枚を追加([しららぎ](https://coconala.com/blogs/2995247/413880))。指のキーはまず 2 点(開く・閉じる)([CGbox](https://cgbox.jp/2020/05/11/live2d-hand-nigiru/)) |
| 袖 | 袖は腕と別に描く([Jueri Haan、自動字幕](https://www.youtube.com/watch?v=rhDTAiIcyxU))。袖の内側も描く([Lyss](https://lyssstudio.ru/en/guides/how-to-prepare-psd-for-live2d-rigging)) | 腕と同じ大きなデフォーマに入れ、袖だけに小さなデフォーマと物理を足す([Kuroama、自動字幕](https://www.youtube.com/watch?v=vWFv218cYk4)) | 袖を胴の服にグルーで留める。袖の描画順は上腕より +1([Opal Altalune Part 4、自動字幕](https://www.youtube.com/watch?v=xsP0UGrX85I)) | 袖のワープは X に 3 キー、Y に 3 キー(同上)。肘にかかる 5 分丈、振袖、大口の袖は高コスト([marunaru](https://note.com/marunaru82/n/n03aea05f41d0)) |
| 袖口 | 袖口を表と裏に分ける([アドグローブ](https://blog.adglobe.co.jp/entry/2024/07/26/100000))。袖口・袖・袖裏の 3 つに分け、袖口の中は影の色で塗る([JUKU 第76回、自動字幕](https://www.youtube.com/watch?v=YtoztE7aACU)) | 袖口は前腕側のデフォーマに入れる。前腕の袖と袖口の表裏を揺れ用ワープに入れる([きぬたまゆ #13、自動字幕](https://www.youtube.com/watch?v=UUPNAlTIOSA)) | 重ね順は「表 > 手 > 裏」。番号で指定する([きぬたまゆ #3、自動字幕](https://www.youtube.com/watch?v=0qbFhGl5Buo)) | px の指定なし。袖口の下へ伸ばす線は「袖口の幅の半分ほど」(字幕が不明瞭)([JUKU 第76回](https://www.youtube.com/watch?v=YtoztE7aACU)) |

### 形の直しは「回転の下にワープ」か「アートメッシュのキー」、付け根のズレはグルー

回転デフォーマだけで大きく曲げると肘が「骨折」するので、回転デフォーマの位置調整、ワープデフォーマ、部品自体の変形で直す、というのが個人の記事の共通の言い方です([恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb))。肘は回転デフォーマに加えて「肘が外れて見えないように」ワープも設定する、肩は回転デフォーマに加えてメッシュを調整する、という分担も書かれています([makotok1](https://note.com/makotok1/n/n66c575df14c9))。Live2D JUKU の有料講座「高可動の腕」の章立ても「上腕の回転、前腕の回転、手首の回転、上腕の Y 変形、前腕の Y 変形、前腕の描画順変更」で、同じ骨組みです([JUKU 紹介ページ](https://juku.live2dcs.jp/movie/movie-216/))。

グルーは「デフォーマの親子では吸収しきれない付け根のズレ」を消す道具として使われています。グルーが無かった頃は「呼吸」「体の Y」「体の Z」「二の腕可動」の全部の組み合わせで肩のズレを直していた、グルーなら一発で済む、という証言があります([rariemonn 2021](https://note.com/rariemonn/n/nd4eee57f9de3))。公式の仕様では、重みは頂点ごとに 0〜100% で塗れますがキーごとには変えられず、効き具合(適合度)はキーごとに変えられますが頂点ごとには変えられません。負荷は「ワープデフォーマ > 回転デフォーマ > グルー」の順です([グルー](https://docs.live2d.com/cubism-editor-manual/glue/))。

1 つの物に付けるパラメータの数にも公式の上限の目安があります。「基本的には 2 つまで。どうしても必要な場合で 3 つ。4 つ以上は推奨しない」です([キーフォーム(親子関係のある動き)](https://docs.live2d.com/cubism-editor-manual/keyform-parent-chilid-relation/))。3 点キーを 3 本掛けると 27 通り、4 本で 81 通りの形を直すことになるからです([rariemonn](https://note.com/rariemonn/n/nd4eee57f9de3))。

## 4 つの困りごとには、それぞれ決まった逃げ道がある

### 肘を深く曲げる: 前腕は固いまま回し、伸び縮みは上腕側の丸い部分だけに持たせる

深く曲げる肘の手順は 3 段です。回転の中心を丸い端の円の中心に置く。アートメッシュを変形させずにぐるぐる回しても大きな破綻がない状態を先に作る。そのあと肘の形(とがり・丸み)をキーで足す([カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151))。肘まわりのメッシュは「そこそこ細かめ」にしますが、頂点を詰めすぎると変形がしんどくなる、頂点は「円の表面を滑るように」動かす、とも書かれています(同上)。形の決め方は、上に上げる時は肘を丸め、内側に曲げる時は肘が少し出っ張るように、です([恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb))。

グルーの使い方は 3 人の記述が並びます。上腕と前腕を直接グルーで留めると曲げきれない([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))。円形の肘パーツの両端を上腕に留める([marunaru](https://note.com/marunaru82/n/n03aea05f41d0))。円に描いてあればグルー無しでよい([しららぎ](https://coconala.com/blogs/2995247/413880))。ノートの読みでは 3 つは矛盾せず、共通点は「前腕は回転デフォーマで固いまま回し、伸び縮みは上腕側に付いた丸い部分だけに持たせる」ことです(推測)。継ぎ目の全部を留めると、曲げた内側の線がつぶれます([さらえみ グルー](https://saraemi.com/vtuber/2022/02/02/live2d_glue/))。

曲げを 2 本のパラメータに分けるのは失敗例として語られています。「軽く曲げる」「大きく曲げる」に分けたら掛け合わせの調整が増え、途中で肘がズレてキーを細かく打つ羽目になった、1 本にすべきだった、という反省です([恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb))。

絵が 1 枚しか無い腕については、英語の動画が抜け道を示しています。腕を複製して不透明度 0 の控えを作り、元と控えをグルーで留め、控えは 2 つ目の回転デフォーマに入れない。本人の評価は「1 枚でも作れるがずっと難しい」です([viiccciishowcase、自動字幕](https://www.youtube.com/watch?v=UusoqHY9RkM))。

Live2D 自身の「1 枚を複数の回転で曲げる」機能はスキニングですが、公式の説明は「長い髪の毛、揺れるひも等、細長いアートメッシュ」向けの簡易機能です([スキニング](https://docs.live2d.com/cubism-editor-manual/skinning/))。腕に使うことには賛否があり、肩・肘・手首に回転デフォーマ 3 つを置いてスキニングをかけた人は「腕の肌が重なり大きな穴が開いた」と報告し、経験者は「腕にスキニングの自動生成は勧めない。グルーは肩だけにするか、回転デフォーマの下のワープで変形する」と答えています([Reddit 2025、検索結果の抜粋](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/))。

### 肩と脇: 腕だけ回すと「脱臼」するので、胴体側も同じパラメータで動かす

肩の作法は「腕だけ回すと外れる」が前提です。上腕を動かすパラメータには、接している体と服の部品(胴体部、襟、脇、胸)の動きも入れ、肩の動きに服が引っ張られるように調整します([恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb))。腕が外側へ動く時は肩や胸が上がるように連動させるとロボット感が減ります([しららぎ](https://coconala.com/blogs/2995247/413880))。英語の動画でも、体の向きや上下に合わせて肩そのものを上げ下げしています([Vyris2D、自動字幕](https://www.youtube.com/watch?v=I-GTExhIRjQ))。

脇の段差には絵の側の対策が効きます。上腕の部品に脇へつながる線を残すと、肩を上げた時に余計な脇下が見え、無理な変形で隠すことになる。いちばん手軽な解決は「原画の脇部分を削る」ことだった、という反省があります([sonar](https://note.com/sonar_pic/n/n4056a2a30363))。その上で、脇を表す専用の部品を胴体と腕の間に置き、重ね順を「胸 ▶ 腕 ▶ 脇 ▶ 背中」にします([朝sin](https://note.com/asasinstudio/n/nbb0828a59425))。胴体の絵が狭いのはよくある失敗で、肩の部品と重なるくらい上まで描きます([ささめた](https://note.com/sasametaru/n/n990a34a92d02))。

グルーの具体的な手順は英語の動画にあります。胴のメッシュを細かくし、脇になる所で腕と胴の頂点が大きく重ならないよう少し動かし、腕の頂点を胴にコピーして留め、重みをなだらかに塗る。袖(T シャツの袖)も同じ方法で服の胴に留めます([Opal Altalune Part 4、自動字幕](https://www.youtube.com/watch?v=xsP0UGrX85I))。腕の絵を複製して自分自身とグルーで留め、肩だけを胸のデフォーマ側に置いて不透明度 0 にすると「腕が胴から離れず、胴から伸びるようになる」というやり方も出ています([Reddit 2025、検索結果の抜粋](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/))。

高く上げる腕は別扱いです。バンザイのように上腕を上げるのは「かなり難しい」、肩の高さまでなら円の関節の延長でできそう、という評価があります([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))。すっぽりかぶるケープやストールの衣装では腕上げ自体をさせない、という判断も実務で使われています([marunaru](https://note.com/marunaru82/n/n03aea05f41d0))。小さな腕上げ(回転 20°)でも肩付近にズレは出て、直しきれなければ原画に戻る方が早い、とも書かれています([猫様の下僕姉弟の生活](https://www.geboku-kyoudai.com/entry/Live2D-ArmTilt))。

肩をどれだけ持ち上げるかの数字は Live2D の資料にはありません。参考になるのは 3D のリグの記事で、腕を真横から真上へ上げる時、鎖骨を「腕の挙上 90° までは 0°、そこから比例して真上(約 180°)で 35°」上げた、25° では足りず 45° ではすくめた形になった、という値です([wanijima_fuka 2026](https://note.com/wanijima_fuka/n/n5d407999a1c4))。Live2D の出典ではない点に注意が要ります。

### 手の差し替えと袖口: マスクではなく「表 > 手 > 裏」の 3 枚重ね

手首を袖口に入れる方法として資料に出てくるのは、切り抜き(マスク)ではなく重ね順です。袖の先を表の部品と裏(内側)の部品に分け、手をその間に置きます。着物風の例では、袖口のレースの裏を手より低い描画順にして「表のレース > 手 > 裏のレース」の順にしています([きぬたまゆ #3、自動字幕](https://www.youtube.com/watch?v=0qbFhGl5Buo))。ゲーム会社の腕の構成も袖口(表・裏)と袖(上・下)を「必要に応じて」分けています([アドグローブ](https://blog.adglobe.co.jp/entry/2024/07/26/100000))。襟や袖の内側のような裏側の部品は、ほかに隠れる所まで塗りと線の両方を描きます([夏水かなた](https://note.com/kanata_natsumi/n/n7f96b96b6e26))。ノートの確認では、手首を袖口にマスクで隠す例は 1 つもありませんでした。マスクには書き出し時の上限(Native と Web は 1 モデル 36 枚、Unity は 1 シーン 64 枚)と負荷があり、公式も「必要最小限に」と書いています([クリッピングマスク](https://docs.live2d.com/en/cubism-editor-manual/clipping-mask/))。

袖口を分けるかどうかの線引きは JUKU の配信が言っています。腕が回るだけなら前腕と袖は 1 枚のままでよい。腕が横や縦に平行移動する、または手前に向ける動き(前腕の Y)を作るなら、袖口の見え方が変わるので袖口を分ける([JUKU 第76回、自動字幕](https://www.youtube.com/watch?v=YtoztE7aACU))。

手が袖口の中心に収まり続ける理由は、支点の置き方にあります。どの資料も手首の回転デフォーマを関節の中心(円ガイドの中心)に置き、袖口の部品は手ではなく前腕のデフォーマに入れています。袖口は前腕と一緒に動き、手はその中で回ります(この一文はノートの推測です)。長袖で袖のワープの下に手を置く時は、回転デフォーマを 1 つはさんで「手がワープで伸び縮みしないよう守る」と説明されています([Cutie Dragon、自動字幕](https://www.youtube.com/watch?v=7NyXRIaSLZs))。腕を上げると袖がずり上がる動きを付けるなら、袖に隠れている指も描いておきます([Cutie Dragon、自動字幕](https://www.youtube.com/watch?v=Cwr95PeUgUQ))。

手の形の差し替えは 2 系統あります。公式は、差し替える腕ごとに別のパーツにして、パーツの表示を 100 と 0 で切り替え、組み込み用の設定ファイル(pose3.json)で「同じグループ番号のパーツは 1 つだけ表示」、フェードの既定は 500 ミリ秒、という方式です([ポーズ切り替え](https://docs.live2d.com/cubism-editor-manual/change-pose/)、[ポーズの設定](https://docs.live2d.com/en/cubism-editor-manual/pose-setting/))。VTuber 向けの実務は、差分 1 つにつき 0〜1 のパラメータを 1 本作り、差分は 0 で 0%・1 で 100%、普通の手は逆、という作りです([伊糖だねこ 2026](https://note.com/itodaneko/n/ne16209ddafb5))。どちらも、ほかの差分を必ず 0 にする指定を入れないと腕が何本も出ます([もいもい 2025](https://note.com/moimoi_sp/n/n1375ae2f2d09))。指のポーズ(指差し・ピース・グー)は、手のひらを共通にして、曲げた指だけをポーズごとに描いて差し替える作りが使われています([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))。

重ね順の数字も出典から拾えます。描画順は 0〜1000 で大きいほど手前、同じ値ならパーツ一覧で上にある方が手前です([描画順について](https://docs.live2d.com/cubism-editor-manual/draworder/))。複数の物をまとめて前後させるなら「描画順グループ」が推奨で、パーツ自体の描画順は既定 500 です([描画順グループ](https://docs.live2d.com/cubism-editor-manual/drawing-order-group/))。実例の値は、腕 300・顔 600・髪 700([黒葛原 2026](https://note.com/tsudurahara/n/n046ac5a66570))、下ろした手のひら 210・上げて振る手 925([Caturteer-Channel、自動字幕の抜粋](https://www.youtube.com/watch?v=IO-9w9eTvwU))です。落とし穴は 2 つ報告されています。前腕を 700 にしても、入っているグループが 400 だと胴(約 500)の後ろに描かれる([旧 Live2D コミュニティ 2020](https://forum.live2d.com/discussion/1909/%E8%85%95%E3%82%92%E6%9B%B2%E3%81%92%E3%82%8B%E3%81%A8%E8%83%8C%E4%B8%AD%E5%81%B4%E3%81%AB%E8%A1%A8%E7%A4%BA%E3%81%95%E3%82%8C%E3%81%A6%E3%81%97%E3%81%BE%E3%81%86))。描画順はキーごとに保存されるので、3 点キー 2 本の 9 通りのうち 1 通りしか意図どおりでなかった([Palkaloid 2024](https://palkaloid.com/922/live2d-diary/))。

### 深く曲げた時の崩れ: 公式の道具は 4 つ、それで足りなければ絵を差し替える

公式が崩れに対して用意している道具は 4 つです。回す物は回転デフォーマに入れる(縮みを避ける)。ワープやアートメッシュを直接回すなら「拡張補間」でキーの間を円や曲線の軌道にする(キーが 3 点以上必要)([拡張補間](https://docs.live2d.com/en/cubism-editor-manual/extended-interpolation/))。三角形が絵の内側に入り込むと裏返るので、頂点の配置に注意する([Cubism 2 ポリゴンの裏返り](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/tips/porigon))。裏返った面を描かない設定(カリング)を使う([アートメッシュについて](https://docs.live2d.com/cubism-editor-manual/concept-of-artmesh/))。メッシュの割り方の指針は「きれいな正三角形にする」「線をまたぐように点を打つ」です([Basic Tutorial 2](https://docs.live2d.com/en/cubism-editor-tutorials/import/))。ただし公式は「何度を超えると壊れる」という角度は書いていません。

それで足りない所は、絵の差し替えに逃がします。差し替えには 2 つの立場があります。フェードで切り替える方法は作る手間が小さく複雑な袖(振袖など)にも対応できますが、腕が消えるのが見え、腕の種類だけ絵と部品とパラメータが増えます。モデリングで動かす方法は腕が消えずなめらかですが、手間が大きく、実現が難しい服があります。実際の運用では「浴衣や着物の時はフェード切り替え」と両方を混ぜています([marunaru](https://note.com/marunaru82/n/n03aea05f41d0))。ゲームの事例では、腕は 1 本のまま前腕の回転域を大きく持たせ、奥行きのパラメータが一定の値を超えたら**前腕の服の部分を、よりパースのかかった絵に切り替える**(前腕の絵 2 枚)という作りでした([インサイド 2018、うたプリの講演レポート](https://www.inside-games.jp/article/2018/02/11/112707.html))。

切り替えの瞬間の隠し方は、フェードを避ける方向にそろっています。両方の腕を同じ中間の姿勢まで動かし、不透明度のキーを **0.49 と 0.51** に打って、その間で一瞬で入れ替える([Opal Altalune Part 5、自動字幕](https://www.youtube.com/watch?v=IWSwFfBgzNM))。下ろした腕と上げた腕の 2 枚だけを用意し、表示の切り替えはフェードせず 1 フレームで行う。弱点は 2 枚の差が大きいことで、ゆっくり上げる動きは見栄えが悪く、速く元気な動きに向く([アドグローブ](https://blog.adglobe.co.jp/entry/2024/07/26/100000))。肘の角度のパラメータの 0.1 の幅(15 と 15.1)で入れ替える例もあります([Caturteer-Channel、自動字幕の抜粋](https://www.youtube.com/watch?v=IO-9w9eTvwU))。公式のフェードを使う時は、肘と肩の付け根で重なった絵が濃く見えるので、重なる範囲を減らす、重なる絵の輪郭をぼかす、という逆向きの注意が付きます([ポーズ切り替え](https://docs.live2d.com/cubism-editor-manual/change-pose/))。

平らに体の前を回る「ワイパー」のような腕には、回転とは別の奥行きのパラメータを足します。コツは「こちら側に向けるほど部品は大きくなり、肩からの長さが短くなる」([makotok1](https://note.com/makotok1/n/n66c575df14c9))。前腕を限りなくつぶす伸縮のパラメータを用意して、回転の軌道を小さくします([marunaru](https://note.com/marunaru82/n/n03aea05f41d0))。

度数を言っているのは Live2D 以外の自作リグの記事だけです。垂らした腕は 3 本の骨で「数十度以内」だけ曲げ、大きな動きはポーズごとの別の絵 6 組に差し替える。理由は「正面から描いた腕を画面上で 100 度以上回すと必ず板に見える」。差し替えはフェードにせず、振りの途中の 1 コマで入れ替え、30fps のコマ送りで半透明の手が 1 コマも無いことを合格条件にしています([JonesHong 2026](https://blog.joneshong.com/en/blog/axolotl-2d-playground/))。

## 腕以外の部位は「回転で大きく動かし、ワープで直す」。公式の数字は分割数と範囲まで

### 首・胴・呼吸・髪の表

| 部位 | デフォーマと親子 | 分割数 | パラメータとキー | 出典 |
|---|---|---|---|---|
| 頭の傾き | 頭の部品をまとめて回転デフォーマ 1 つ。位置はあご | — | 角度 Z −30 / 0 / 30、キー 3 点。公式の実演は左右それぞれ 10 度 | [Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/) |
| 首 | 回転(親)+ ワープ(子)。個人の例は回転デフォーマ 2 個(胴側に 1、顔と首の付け根に 1) | — | 首専用の数字は無し。首の絵は口のあたりまで大きめに描く | [親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)、[ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544)、[Basic Tutorial 1](https://docs.live2d.com/en/cubism-editor-tutorials/psd/) |
| 首と胴のつなぎ | グルー。胴に首・右肩・左肩の 3 か所 | — | 重み 0〜100% | [グルー](https://docs.live2d.com/cubism-editor-manual/glue/) |
| 胴(公式) | 全身を入れたワープ 2 段。小さい方に上下、大きい方に傾き | — | 体の回転 X・Y・Z −10 / 0 / 10、各キー 3 点。傾きは横滑りでなく弧にする | [Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/) |
| 胴(個人 A) | 胴・右腕・左腕・服・足それぞれにワープ。全部を Y 用ワープに入れ、それを Z 用ワープに入れる | ベジェ 2×3 / 変換 5×5 | −10 / 0 / 10 の 3 点 | [進藤まゆり](https://mayurishindoh.com/9026-2/) |
| 胴(個人 B) | 上半身の回転デフォーマをへそに置き、腕と首も中に入れる。その下にワープ | — | — | [ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544) |
| 呼吸 | 下半身以外を全部入れたワープ 1 個 | ベジェ 2×3 / 変換 5×5 | 呼吸 0 / 0 / 1、キー 2 点 | [進藤まゆり](https://mayurishindoh.com/9026-2/) |
| 胴の服・スカート | 服の部品ごとにワープで囲み、体の回転に結ぶ | — | — | [進藤まゆり](https://mayurishindoh.com/9026-2/) |
| 髪(公式) | 前髪・横髪・後ろ髪それぞれに揺れ用ワープ。その親に顔の向き用のワープ | ベジェ 2×2 / 変換 5×5。長ければ 2×3、短ければ 2×2 | 髪揺れ −1 / 0 / 1、キー 3 点。通常は物理で動かす | [Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)、[Basic Tutorial 5](https://docs.live2d.com/en/cubism-editor-tutorials/xy/) |
| ひも・長い髪 | スキニング(1 枚に回転デフォーマを複数。自動で分割してグルーでつなぐ) | メッシュの点の間隔 100 に変形パス 3 点、または 50 に 4 点 | 自動で付く範囲は −30〜30(変形パスから作ると −45〜45) | [スキニング](https://docs.live2d.com/cubism-editor-manual/skinning/) |
| 脚 | 回転(親)+ 回転(子)。個人の例は、膝から下のワープの上に回転デフォーマ | — | 標準パラメータ無し。膝に「曲げる」「上げる」の 2 つ | [親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)、[恒石涼平](https://note.com/ryodist/n/nec849ba4ccfe) |

使い分けの一般則は、ワープは顔の輪郭・髪の毛先・体の厚み、回転は首・腕・脚など支点がある関節、基本形は回転を親にしてワープを子にする(回転で大きく動かしたあと、子のワープで付け根の伸びを直せる)、と整理されています([白い鴉](https://shiroikarasu.net/live2d-deformer-guide/))。体の回転では、腕を先に回転デフォーマへ入れておかないと変形してずれます([CGBox](https://cgbox.jp/2020/05/12/live2d-body-xyz/))。これは公式の「ワープの子の回転デフォーマは変形されず移動と回転だけ受ける」の裏返しです。

### 共通の数字の表

| 項目 | 値(出典どおり) | 出典 |
|---|---|---|
| ワープの変換の分割数 | 「通常は 5 × 5」。多いほど形に沿うが重くなる | [ワープデフォーマ](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/) |
| ワープのベジェの分割数 | 「通常は 2 × 2 〜 3 × 3」。縦長は 2 x 3、横長は 3 x 2 | [ワープデフォーマ](https://docs.live2d.com/cubism-editor-manual/making-and-placement-of-warp-deformer/)、[Basic Tutorial 5](https://docs.live2d.com/en/cubism-editor-tutorials/xy/) |
| 子が親のワープからはみ出した時の負荷 | 範囲内 1 点を 1 とすると、範囲外 n 点は「4 + 2 n」。40 点中 10 点で 35% 増。親が回転ならはみ出しは問題ない | [親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/) |
| 1 つの物に付けるパラメータ | 2 つまで。必要なら 3 つ。4 つ以上は推奨しない | [キーフォーム(親子関係のある動き)](https://docs.live2d.com/cubism-editor-manual/keyform-parent-chilid-relation/) |
| キーの数(公式の実演) | 目と口の開閉と腕上げは 2 点。角度・眉・目玉・髪揺れ・体は 3 点。X と Y の掛け合わせは 3 × 3 = 9 | [Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)、[キーフォーム(XY)](https://docs.live2d.com/en/cubism-editor-manual/keyform-xydirection/) |
| 拡張補間 | キー 3 点以上が必要。SNS 補間の点数は既定「5」。2 つのパラメータを掛ける時は 10 点未満に | [拡張補間](https://docs.live2d.com/en/cubism-editor-manual/extended-interpolation/)、[補間の種類](https://docs.live2d.com/en/cubism-editor-manual/extended-type/) |
| 描画順 | 0〜1000、既定 500 | [描画順について](https://docs.live2d.com/cubism-editor-manual/draworder/) |
| 腕の差し替えのフェード | 既定 500 ミリ秒。表示のカーブはステップ | [ポーズの設定](https://docs.live2d.com/en/cubism-editor-manual/pose-setting/) |
| 腕の差分の数 | 販売モデルで「つけても 3〜5 つが限度」。同梱モデルの例は前腕から手まで 6 枚 | [もいもい](https://note.com/moimoi_sp/n/n267967b33084)、[3tene](https://3tene.github.io/WebDocument/AboutLive2D.html) |

標準パラメータリストはキーの数を決めていません。上のキーの数は公式の実演から拾った値です。脚、肘、手首、指には標準の ID がありません([標準パラメータ](https://docs.live2d.com/cubism-editor-manual/standard-parameter-list/))。

## ほかの 2D の道具も「円で重ねる」「曲がらない区間は 100%」「つぶれは別の手で直す」で解いている

### 道具ごとの解き方の表

| 道具・文献 | 1 枚の絵の関節の曲げ方 | 数字や決まり | 限界と直し方 |
|---|---|---|---|
| カットアウトアニメ全般 | 2 つの部品の端を重なる円にして、回転の軸を円の中心に置く | 関節は 3 種(重なる 2 つの円 / 円が一部だけ / 円なしの角) | 円の関節は決して割れないが、丸みがはっきり見える。円を一部だけにすると可動域が狭くなり、角度ごとに部品の状態を複数持つ([Adobe Community](https://community.adobe.com/questions-540/types-of-joints-used-in-digital-cutout-animation-106544)) |
| Spine | 頂点ごとに骨の重みを混ぜる(線形ブレンド)。曲がらない区間は片方の骨に 100%、関節の頂点だけ混ぜる | 上腕の形を保つのに少なくとも 4 頂点。頂点は最少から、等間隔、左右対称。まっすぐな絵の方がよく曲がる([Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)、[vertex placement](https://esotericsoftware.com/blog/Mesh-creation-tips-vertex-placement)) | 十分曲げれば関節でつぶれる。関節に骨を 1 本足して拡大縮小でふくらませる([Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints))。重なる必要がある時は 2 枚に分けるのが一番([Spine forum 14186](https://en.esotericsoftware.com/forum/d/14186-bending-limb-while-keeping-outline-skin-compatible)) |
| Toon Boom Harmony | Bone デフォーマ。関節ごとに半径(円)を持たせ、その円で「絵のどこまでを関節に含めるか」を決める | 設定は Radius(関節の大きさ)、Bias(関節の丸さ)。影響域の既定は横 2、縦 0.25([Bone ノード](https://docs.toonboom.com/help/harmony-22/premium/reference/node/deformation/bone-node.html)) | マントや肩など流れる形は別の道具(Envelope)を使う([How to Use Deformers](https://docs.toonboom.com/help/harmony-22/premium/getting-started/deformation.html)) |
| Moho | Smooth Joint(2 本の骨の間に円形の域を作り、その中で曲げる)。補正は Smart Bones(骨の角度に連動して絵を動かす) | 骨 2 本の組だけ | 制約が多い([Moho forum](https://lostmarble.net/forum/viewtopic.php?t=36269))。Smart Bones の売り文句は「関節がゆがまずに曲がる」([Moho Features](https://moho.lostmarble.com/pages/features)) |
| Unity 2D Animation | 自動の重み付け、ブラシ、Smooth | 骨の Depth 値で、その骨が効く頂点の前後が決まる([Unity マニュアル](https://docs.unity3d.com/Packages/com.unity.2d.animation@10.1/manual/SkinEdToolsShortcuts.html)) | 肘や膝の頂点の置き方の数字は見つからず |
| 文献(混ぜ方) | 線形ブレンドは曲げで関節の断面が減る。回転で混ぜる方法(デュアルクォータニオン)はそれを消すが、外にふくらみ、曲げの内側に折り目を作れない | 布のような平らな物は線形ブレンドの方が伸びが少なく自然 | 頂点ごとに回転の中心を前もって計算する方法が両方を抑える([Le & Hodgins 2016](https://studios.disneyresearch.com/wp-content/uploads/2020/04/Real-time-Skeletal-Skinning-with-Optimized-Centers-of-Rotation.pdf)) |
| 文献(補正) | Pose Space Deformation: ポーズを作り、その形を彫り直し、元との差を保存して、角度に応じて足す | 肘は関節角 1 つ = 1 次元。足りなければポーズを追加 | 線形ブレンドは肩や肘で「重みをいくら直しても良くならない」([Lewis ら 2000](https://www.cs.toronto.edu/~jacobson/seminar/lewis-et-al-2000.pdf)) |

### 自分に重なる所は、どの道具も「前後の決まり」で隠している

1 枚のメッシュが自分に重なった時、どの三角形が上に描かれるかを、各道具は決まりで固定しています。Spine は重み一覧の骨の順番で決まり(三角形ごとに一番重みの大きい骨を見る)、これはアニメーションでキーを打てません([Spine Weights](https://esotericsoftware.com/spine-weights))。Unity は骨の Depth です([Unity マニュアル](https://docs.unity3d.com/Packages/com.unity.2d.animation@10.1/manual/SkinEdToolsShortcuts.html))。Live2D の円の関節は、2 枚に分かれているので描画順でそのまま隠れます。

Spine の利用者の並べ方も具体的です。線の太さを保つための平行な 2 本の頂点の列と、2 本の骨の先端と根元が重なる**関節の中心に 1 頂点**。下側の手足の絵は関節全体を覆うように描いてもらい、曲げた時に丸く見せる。曲げると内側の頂点は重なるので、先に重みを詰め、そのあとキーで頂点を動かす(本人は経験 5 か月と断っています)([Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints))。線画つきの腕を 2 枚に分ける場合は、上腕の下に線だけの当て布を敷いて、回した時に線が欠けないようにします([Spine forum 14186](https://en.esotericsoftware.com/forum/d/14186-bending-limb-while-keeping-outline-skin-compatible))。

確かめ方も Spine の公式が書いています。必要な角度より少し先まで曲げて直す所を目立たせる。骨を最大の可動域まで動かす確認用のアニメーションを流しながら重みを直す([Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)、[Spine Weights](https://esotericsoftware.com/spine-weights))。

### 補正キーの数は「少なく」。個数を決めた出典は無い

補正の数については、どの出典も「少なく」と言うだけです。Spine は形を直接書き換えるキーを「まれに、控えめに」、重みで足りない特定のポーズにだけ「1〜2 個」と書いています。キー 1 個が「頂点 × 効く骨の数」の位置を持つからです(40 キー × 100 頂点 × 4 骨 = 16,000 個)([Mesh weight workflows](https://esotericsoftware.com/blog/Mesh-weight-workflows)、[Spine Mesh attachments](https://esotericsoftware.com/spine-meshes))。Live2D 側の数字はカワナミの「最大 5 点ほど」です([カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151))。

計算で分かることが 1 つあります(ノートの計算で、出典の数字ではありません)。線形ブレンドで 2 本の骨に半分ずつ重みを持つ頂点は、関節からの距離が cos(曲げ角 ÷ 2) 倍に縮みます。90° で 0.71、120° で 0.50、150° で 0.26 です。150° まで曲げるなら、混ぜる頂点は関節の軸の上に置くか、混ぜる幅を狭くするか、補正を足すかの 3 択になります。Spine の利用者の「関節の中心に 1 頂点」はこの理屈に合います。

関節まわりの布(ゆるい袖、ズボンの裾)を名指しした公式の文書は、Live2D・Spine・Moho・Harmony・Unity のどれにも見つかりませんでした。読めた範囲で共通するのは「布は体と別の部品にして、別のデフォーマで動かし、揺れは物理に任せる」です。Live2D では脚を上げる動きで「膝・足首・太もも・スカート」を同時に動かし、スカートの裾は別に揺れを付けて物理で揺らしています([恒石涼平](https://note.com/ryodist/n/nec849ba4ccfe))。

## 出典同士が食い違う所と、数字が見つからなかった所

### 食い違いの表

| 論点 | 立場 A | 立場 B | 読み方 |
|---|---|---|---|
| 肘のグルー | 肩や肘の関節はグルーの基本の使いどころ([rariemonn](https://note.com/rariemonn/n/nd4eee57f9de3)) | 上腕と前腕をグルーで留めると曲げきれない([さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/))。グルーは肩だけにする([Reddit、抜粋](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/)) | 曲げが小さい腕は留めてよい。深く曲げる腕は「肘に見える部分だけ」か、円の部品を上腕に留める(推測) |
| 肘の円の作り方 | 上腕の端を半円にするだけ([カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151)、[ささめた](https://note.com/sasametaru/n/n990a34a92d02)) | 独立した正円の肘パーツを足す([marunaru](https://note.com/marunaru82/n/n03aea05f41d0)、[さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)) | どちらも現役。大きく動かすほど独立パーツ側 |
| 腕にスキニング | 勧める([Reddit 2026、抜粋。手順は途中で切れている](https://www.reddit.com/r/Live2D/comments/1u1gjlx/arm_toggle_questions/)) | 勧めない([Reddit 2025、抜粋](https://www.reddit.com/r/Live2D/comments/1lz9dfz/help_with_arm_rotation_deformer_error/))。公式の対象は髪やひも([スキニング](https://docs.live2d.com/cubism-editor-manual/skinning/)) | 細長くて輪郭が単純な物には可、太さのある腕には不向き(推測) |
| 1 本の腕で回せる範囲 | 公式の腕は −30〜30。別の自作リグは「100 度以上は板に見える」([JonesHong](https://blog.joneshong.com/en/blog/axolotl-2d-playground/)) | 約 360° 近く回る([marunaru](https://note.com/marunaru82/n/n03aea05f41d0))、270° ぐらい([しららぎ](https://coconala.com/blogs/2995247/413880)) | 360° は円の関節を足した肘の話。条件が違う |
| 差し替えの切り替え方 | フェードが標準(公式は既定 500 ミリ秒)([ポーズの設定](https://docs.live2d.com/en/cubism-editor-manual/pose-setting/)) | 一瞬で切り替える(0.49 / 0.51、1 フレーム)([Opal Altalune](https://www.youtube.com/watch?v=IWSwFfBgzNM)、[アドグローブ](https://blog.adglobe.co.jp/entry/2024/07/26/100000)) | 時間の決まったモーションはフェード、顔の追跡で値がどこにでも止まる VTuber 用は一瞬(推測) |
| 重なりの量 | 変形でつなぐ腕は多めに描き足す([素材分けについて](https://docs.live2d.com/cubism-editor-manual/divide-the-material/)) | フェードで差し替える腕は重なりをできるだけ減らし、輪郭をぼかす([ポーズ切り替え](https://docs.live2d.com/cubism-editor-manual/change-pose/)) | 同じ腕でも方式で原画の作り方が逆になる |
| 袖を肘で切るか | 上腕と前腕で分け、関節は重ねる([Cutie Dragon、自動字幕](https://www.youtube.com/watch?v=Cwr95PeUgUQ)) | 透ける袖は切らない。ふくらんだ部分は曲げず、まっすぐな部分を肘に回す([Reddit 2023、抜粋](https://www.reddit.com/r/Live2D/comments/142rcir/how_to_cut/)) | 不透明な袖は切る、半透明やひだの多い袖は 1 枚(推測)。比べた資料は無い |
| 腕を作る順 | 末端から(手 → 前腕 → 上腕)([恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb)) | 根元から(上腕 → 前腕 → 手)([しららぎ](https://coconala.com/blogs/2995247/413880)) | 例が少なく決められない |
| 腕 A・腕 B の意味 | 公式は差し替え用の腕の組(A の腕、B の腕)([ポーズの設定](https://docs.live2d.com/en/cubism-editor-manual/pose-setting/)) | フォーラムで引用された書籍は A = 肘、B = 肩([Creators Forum 2022](https://creatorsforum.live2d.com/t/topic/1054)) | 同じ ID でも資料で意味が違う。書籍名は未確認 |
| 体の傾き | ワープ([Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)、[進藤まゆり](https://mayurishindoh.com/9026-2/)) | 腰の回転デフォーマ([ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544)) | 公式に決まり無し([白い鴉](https://shiroikarasu.net/live2d-body-angle-x-y-z-movement-guide-2026/)) |
| 髪の揺れ | ワープ([Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)、[乾物ひもの](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)) | 房ごとの回転([ツナ瓶](https://note.com/tunabin27bin/n/n350355b0e544)) | 可動域の広いモデルのスキニングは設定が大変すぎるので勧めない([乾物ひもの](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)) |
| 親のワープからのはみ出し | はみ出さないことを推奨([親子関係の組み合わせ](https://docs.live2d.com/cubism-editor-manual/combintion-of-parent-child-relation/)) | VTuber 向けの追跡ソフトでは問題なく動く([乾物ひもの](https://note.com/himono_vtuber/n/ne6f7c0fdfdaa)) | 負荷の話で、形は壊れない |
| 分割数の組み合わせ | 公式の作例は「ベジェ 2 x 2、変換 5 x 5」([Basic Tutorial 4](https://docs.live2d.com/en/cubism-editor-tutorials/deformer/)) | 5.3 の注意は「変換 ÷ ベジェが 2 以上の整数ならほぼ元に戻せる」([ワープデフォーマ](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)) | 5 ÷ 2 = 2.5 で整数にならない。公式はこの点に触れていない(ノートの指摘) |
| 同じ描画順の時の前後 | 現行はパーツ一覧で上が手前([描画順について](https://docs.live2d.com/cubism-editor-manual/draworder/)) | Cubism 2 は下が手前([Cubism 2 描画順](https://sites.google.com/cybernoids.jp/cubism2/editor/modeler/drawable-object/drawing-order-03)) | 古い記事の助言はそのまま使えない |

### 見つからなかった物

**角度の境目**は見つかりませんでした。「回転が何度を超えるとメッシュが壊れる」という数字は、現行の公式マニュアルにも旧マニュアルにも無く、「肘が何度を超えたら別の絵に差し替える」と度数で言った Live2D の資料も日本語・英語のどちらにもありませんでした。45°・90°・頭上という角度別に肩と脇の処理を書いた資料もありません。手首を何度まで回したら手を描き直すか、もありません。

**長さと密度の数字**も見つかりませんでした。のりしろを px や % で指定した資料は無く、見つかったのは「関節の円の直径 = 腕の幅」と、字幕が不明瞭な「袖口の幅の半分ほど」だけです。肘や肩まわりの頂点の数や間隔、グルーの重みを肩と肘で何 % に塗るか、奥行きで前腕を何 % まで縮めるかも数字がありません。自動メッシュの 3 つの設定の既定値は、公式マニュアルでは画像でしか示されていません([メッシュの自動生成](https://docs.live2d.com/en/cubism-editor-manual/mesh-edit/))。

**袖に絞った説明**はほとんどありません。長袖やだぼだぼのパーカーの袖の切り方、袖を上腕側と前腕側の 2 枚にするか 1 枚にするかの比較、曲げた時の袖のしわやたるみの打ち方、肘の内側の肉のたまりの作り方、手を袖に入れた差分(萌え袖)の描き方と作り方は、どれも説明した資料が見つかりませんでした。袖口に手首をマスクで入れる手順も見つかっていません。

**仕組みの細部**にも穴があります。描画順のキーの間がどう補間されるか(どこで前後が切り替わるか)は公式の本文にありません。肩の回転デフォーマを体のどのワープの何段目に入れるかを明示した資料もありません。公式の「デフォーマの自動生成」が作る標準の木は画像でしか載っておらず、今回は読めていません([デフォーマの自動生成](https://docs.live2d.com/en/cubism-editor-manual/auto-generation-of-deformer/))。公式の有料講座「高可動の腕を作ってみよう!」の本編も未読で、章立てだけの確認です([JUKU](https://juku.live2dcs.jp/movie/movie-214/))。2024 年のモデラー 4 人による Tips 集の目次(74 項目)にも「腕」「肘」「肩」を名前に含む項目はありませんでした([技術評論社](https://gihyo.jp/book/2024/978-4-297-14429-6))。

**ほかの道具**では、補正キーの標準の個数を決めた出典、Unity の関節の頂点の置き方、Moho の Smart Bones のキーの間隔が見つからず、DragonBones と After Effects は調べられていません。脚は記事 1 本だけです。

## 自作の道具は、作りを 3 か所入れ替えると定番に合う(ここは推測)

この節は、上の出典を組み合わせた推測です。出典が自作の道具を直接評価したわけではありません。

今の作り(1 枚の袖の絵を、肩と肘のまわりで回す量を少しずつ変えて曲げる)は、Live2D でいえばスキニング、Spine でいえば重みで曲げる 1 枚メッシュに当たります。Live2D の公式はこの作りを髪やひも向けとし、Spine のフォーラムの回答は「十分曲げればつぶれる」、Spine のスタッフは「重なる必要がある時は 2 枚に分けるのが一番」と書き、文献は「回転で混ぜる方法は内側に折り目を作れない」と書いています。3 つの症状は、この作りの既知の限界とそのまま重なります。

| 症状 | 出典が説明する原因 | 定番の直し方 | 根拠 |
|---|---|---|---|
| 肘を深く曲げると内側が折れ重なる | 1 枚を混ぜて曲げると内側の頂点は必ず重なる。頂点の置き方だけでは限界がある | 袖を肘で上腕側と前腕側の 2 枚に切り、両方の端を**肘の中心を中心とした同じ円(直径 = その位置の袖の幅)**で閉じる。前腕側は固いまま回す。なめらかに混ぜるのは肘の外側の形だけにして、内側は重ね順で隠す。まず変形なしで回して破綻が無いことを確かめ、そのあと形のキーを足す(最大 5 点ほど) | [カワナミ](https://kw-nmnm.hatenablog.com/entry/2018/11/06/203151)、[さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)、[Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)、[Spine forum 14186](https://en.esotericsoftware.com/forum/d/14186-bending-limb-while-keeping-outline-skin-compatible) |
| 1 枚のまま残したい場合 | 同上 | 内側で混ぜる頂点を関節の軸の上に寄せる。重なる三角形の前後を「どちらの骨の物が上か」で固定する。関節に補助の骨を足し、角度に連動する拡大縮小でつぶれを戻す。曲げは数十度以内にとどめる | [Spine Weights](https://esotericsoftware.com/spine-weights)、[Spine forum 7673](https://en.esotericsoftware.com/forum/d/7673-best-practices-for-rigging-mesh-joints)、[JonesHong](https://blog.joneshong.com/en/blog/axolotl-2d-playground/) |
| 脇に段差が出る | 上腕(袖の上部)に脇へ続く線が残っている。腕だけ回して胴体側が動いていない | 袖の上部から脇へ続く部分を切り離し、脇を別の部品にして「胸 ▶ 腕 ▶ 脇 ▶ 背中」の順に重ねる。腕を上げるパラメータに、胴・襟・脇の変形と肩の持ち上げを一緒に入れる。胴の絵は肩に重なる高さまで描き足す。留めるなら脇を引き延ばす形で、重みはなだらかに | [sonar](https://note.com/sonar_pic/n/n4056a2a30363)、[朝sin](https://note.com/asasinstudio/n/nbb0828a59425)、[恒石涼平](https://note.com/ryodist/n/n2a2b17463aeb)、[ささめた](https://note.com/sasametaru/n/n990a34a92d02) |
| 手首が袖口に入らない | 袖口が 1 枚で、手をはさむ裏側が無い。手が袖と同じ曲げを受けている | 袖口を表と裏に割り、「表 > 手 > 裏」の順に重ねる。裏は影の色で塗る。手首の端は手首の太さの半円にして表の下に隠す。袖口は前腕側に入れ、手は手首の中心で回す入れ物に入れて、袖の曲げを受けないようにする | [きぬたまゆ #3](https://www.youtube.com/watch?v=0qbFhGl5Buo)、[JUKU 第76回](https://www.youtube.com/watch?v=YtoztE7aACU)、[JUKU ダイジェスト](https://www.youtube.com/watch?v=kGPdqdbNnP8)、[Cutie Dragon](https://www.youtube.com/watch?v=7NyXRIaSLZs) |
| それでも深い曲げや高い腕上げが苦しい | 1 本の腕で全部はまかなえない | 曲げた腕や上げた腕を別の絵にして差し替える。両方を同じ中間の姿勢まで動かし、フェードせず狭い幅(0.49 / 0.51)か 1 コマで入れ替える。上腕と袖は共通にして、前腕と手だけ差し替えると絵が少なくて済む | [Opal Altalune Part 5](https://www.youtube.com/watch?v=IWSwFfBgzNM)、[アドグローブ](https://blog.adglobe.co.jp/entry/2024/07/26/100000)、[marunaru](https://note.com/marunaru82/n/n03aea05f41d0) |

初期値として出典から借りられる数字は次のとおりです。ワープに当たる格子は変換 5×5(動かす点は 2×2〜3×3、縦長は 2×3)。胴は −10〜10 でキー 3 点、呼吸は 0〜1 でキー 2 点、髪は −1〜1 でキー 3 点。腕上げは小さな身振りなら回転 20〜30° の範囲でキー 2〜3 点、肘の形のキーは最大 5 点。確かめる時は、必要な角度より少し先まで曲げて崩れを目立たせます。

例外も出典にあります。半透明の袖やひだの多い袖は、切ると重なった所が濃く出るので 1 枚のまま残し、曲がる所をまっすぐで単純な布の部分に寄せます。腕が回るだけで平行移動も手前向きも無いなら、前腕と袖は 1 枚のままで足ります。ゆるい袖そのものの曲げ方は資料が無いので、ここは作って見て決めるしかありません。

## 結論

いちばん大きな発見は、プロの世界に「関節まわりの重みや頂点の数字」がほとんど無いことです。数字の代わりに使われているのは形の決まり、つまり「端を関節の中心の円で閉じる」「円の直径は腕の幅」「支点は円の中心」です。だから自作の道具が持つべきなのは、頂点ごとの回す量の配分表ではなく、関節ごとの「中心・半径・丸さ」と、部品の重ね順です。Harmony が関節に半径と丸さの 2 つの値だけを持たせているのは、同じ考えの実装例です。

もう 1 つは、崩れを「直す」より「見せない」方が定番だということです。肘の内側は重ね順で隠し、手首は袖口の裏で隠し、切り替えの瞬間は速い動きの中に隠し、無理なポーズは絵を描き直すか、そもそもやらせません。1 本の腕をどこまでも曲げようとする方向は、資料の中では高コストの特殊な作り(追跡用の腕)にだけ出てきます。次に確かめる価値が高いのは、文字で読めなかった 2 つ、公式の自動生成が作る標準の木(図 1 枚)と、有料講座「高可動の腕」の本編です。肘の継ぎ目と袖口について、公式が数字を出しているとすればそこです。
