# 文書の食い違い・古い記述(2026-11-21 に、頭まわりのまとめを書いた係が見つけた物)

スキル `head.md` を書く時に、文書・台帳・実の設定・引き継ぎメモを突き合わせて見つかった物。まだ直していない(やる候補: docs/backlog.md)。

## 今の動きに関わる物
1. **口パクの既定**: 決まり表と README は「プロの型は既定ではない」。`runtime/lipsync.js` の `TRACK.style` は `'pro'`、F28 の status も「既定をプロの型に」。口パクの係のメモは「既定は soft 0・じゅんはまだ選んでいない」(6237fde までの知識)
2. **瞳孔の遅れ**: 決まり表は `irisFx.lag` の `k` 0.05・`zeta` 0.3。rig.json は `k` [0.12, 0.12]・`zeta` 0.2(F24 の「強」)
3. **F24 の rule**「絵を分けない」は、F38(3 層に分ける)で逆になっている
4. **色の `use`**: 決まり表・rig.json の `_colorDoc`・F37 の status は「じゅんが選ぶまで null・選ぶのを待っている」。rig.json は髪 `"weak"`・眉 `"B"`、F37 の `jun_choice` も選択済み
5. **首の `dDiag` の例**: 決まり表は右上で −5・−5・+10・+10・+5。ai4 の実の値は −12.1・36.6・8.5・21.2・11.7・−4.8・−10.0・−5.9・15.2・10.2
6. **F22 の扱い**: 台帳は「塗る案も中間も不採用・元の絵に戻した」。首振りの係(2 人目)のメモは「合格はまだ」で、塗り方の決まりを生きた物として書いている。`backHairArt`・`midHair` の欄は ai4 の `keyforms.src.json` にもう無い

## 文書の古さ
7. README の rig.json の節: `head.turn`(擬似 3D・`pinchUp`・`bendTop`)は ai4 の rig.json に無い。rig.json の `_doc` も「首振りは小さい視差のまま」と古い。首の `headAxis.angleX` は README 0.1・実 0.3
8. README の首振りの節: 「見本 4 枚」「無い斜めのキーは 2 軸の足し合わせ」「髪は足し合わせのまま」「垂れた所は y 400〜498 で 0 へ薄れる」は F08・F16・F29 より前の説明(今は `diag.deformers` に髪も入っている)
9. rig.json の `_springDoc` は横の房も mix 0.6 と書くが実は 0(F30)。`_cameraGazeDoc` は「今の [6, 3]」だが実は [9, 6]
10. F20 の check「まだ道具にしていない」→ `kf_motion.py` がある。F34 の note「GAIN(今 1.6)」→ `kf_lowerlash.py` に GAIN はもう無い
11. `kf_tipfade.py` の docstring は F35 と書くが、台帳では F36(F35 は服)
12. 後ろ髪の格子: 決まり表「`cols` / `rows`(33)」・実は 33 × 34
13. `kf_lockflow.py` の高さの段: README「5 段」・F30 の check「8 段」
14. README「`kf_qa.py` の 16 個」→ 今は 20 個。`kf_report.py` の説明の一覧に crown が無い
15. `kf_qa.py crown` の既定に、使われていない `gap: 8` が残っている
16. F15 の check は `shape の (4)(5)`、決まり表は (1)〜(4) まで
17. 決まり表の「追従の角 かしげ ∓0.25」は、今は 0.75(斜め上)との事。`kf_neck_compare.py`・`kf_qa.py shape` は決め打ちのまま(流して確かめていない)
18. もう無い道具の名前が残る: `tools/keyform_morph.py`(メモ)、rig.json `_exprBlinkDoc` の `tools/split_expr_brows.py`

## メモどうし・メモと台帳
19. 「`maxPx` は tanh の上限」(覚えているだけ)は、F05(tanh をやめた)と合わない
20. 「髪の外形は横向きでも約 3px しか動かない」と、F18 の測り(右向きで −7.1 / −9.1px)が違う
21. 「母音が入れ替わる瞬間の幅の飛びは減らない」は、その後の `visemes.smooth`(F28)より前の話と思われる
22. 首のやり残し(横向きが細い)は、その後の横向きの直し(b2a1b6a)の前かもしれない
23. 「上向きで、垂れた後ろ髪が縦に動かなくなった」(首振りの芯の係のメモ)は、その後 2 人目の係が `follow.vertical` で直している(golden F08-up で守っている)
