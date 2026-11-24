# Live2D: hands, wrists, cuffs, hand-shape swapping and arm draw order (as of 2026-11)

Reading notes for the report writer
- Text-only research. No model files, PSDs or sample data were opened. Images were not analysed.
- Several sources are YouTube videos read through auto-generated captions (marked "auto-captions"). Those captions are noisy, so numbers taken from them are flagged where the wording was unclear.
- "Source says" items are under Cited Findings. My own reading is under Inferences. Disagreements are called out in the bullets.

## 1. Wrist into cuff: how the hand is made to come out of the sleeve opening

### Takeaway
The documented way is layering, not masking: the sleeve end is split into a front piece and a back/inside piece (袖口の表・裏, 袖裏), the hand sits between them by draw order, and the forearm/wrist is painted a short way past the visible edge with a rounded (semicircular) end. No source gives a pixel length for the hidden wrist; the only length rule found is "about half the cuff width, and not longer or it pokes out" (noisy caption), and no source gives a safe wrist-rotation angle before a redraw is needed.

### Cited Findings
Cuff split and layer order
- Sleeve parts in a kimono-style example: sleeve from shoulder to wrist, cuff lace front, cuff lace back, hanging sleeve front, hanging sleeve back (the back further split into pattern / fill / line). Hand parts are separate. — [きぬたまゆ, 【Live2D講座#2】体のパーツ分け(高可動域), 2025-08-28, auto-captions](https://www.youtube.com/watch?v=56imn6f2CrM)
- The same author orders them by draw-order number so that the result is front lace > hand > back lace: the back lace gets a lower draw order than the hand, and the hanging sleeve is pushed lower still. She does this with numbers so that sleeves stay in a sleeve folder and hands in a hand folder, instead of interleaving the hand folder between sleeve layers in the parts list. — [きぬたまゆ, 【Live2D講座#3】データ整理編, 2025-09-08, auto-captions](https://www.youtube.com/watch?v=0qbFhGl5Buo)
- A game-studio arm structure lists the subdivisions as cuff (front/back) and sleeve (upper/lower), "as needed". — [アドグローブ HARU, Live2D cubismで作る！前方に動く腕の作り方, 2024-07-26](https://blog.adglobe.co.jp/entry/2024/07/26/100000)
- A Live2D JUKU stream separates an arm variant into cuff (袖口), sleeve (袖) and sleeve lining (袖裏). The instructor says the cuff should be split off whenever the arm will translate horizontally or vertically (not just rotate), because the cuff's perspective changes. If the arm only rotates, the forearm+sleeve can stay as one piece; if a "forearm Y" (foreshortening / pointing toward the viewer) parameter is planned, split them. — [Live2D JUKU, 第76回 腕差分素材分け①, 2026-04-22, auto-captions](https://www.youtube.com/watch?v=YtoztE7aACU)
- Same stream: when the arm points straight at the viewer the arm becomes visible through the cuff opening, so extra paint is needed for that case; if the arm never points fully forward the existing paint range is enough. — [Live2D JUKU 第76回, 2026-04-22, auto-captions](https://www.youtube.com/watch?v=YtoztE7aACU)
- Same stream: the area inside the cuff opening is filled with the dark/shadow colour, following the curve of the cuff edge. — [Live2D JUKU 第76回, 2026-04-22, auto-captions](https://www.youtube.com/watch?v=YtoztE7aACU)
- Reverse-side parts such as collar and sleeve insides must be drawn including the area hidden by other parts, lines as well as fill, so they do not break off when the model moves. — [夏水かなた, Live2Dパーツ分け補足(イラストレーター様向け), 2023-02-07](https://note.com/kanata_natsumi/n/n7f96b96b6e26)
- An illustrator checklist lists, for "arm raised", the armpit and "the continuation of the arm inside the sleeve" as areas that must be drawn. — [白い鴉, Live2Dパーツ分けでイラストレーターが気をつける注意点【2026年版】](https://shiroikarasu.net/live2d-part-separation-illustrator-guide/)
- Representing the cuff properly needs additional art for the inside/back of the sleeve and more work; the author skipped it. — [さらえみ, 様々なポーズに対応できる！Live2Dで腕と手を動かす方法, 2022-02-09 (updated 2024-11-17)](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)

Hidden wrist length and the shape of the joint end
- When extending the sleeve/arm lines under the cuff, the JUKU instructor says to extend the vertical lines to roughly half the width of the cuff, and warns that extending too far makes the paint stick out. (Caption wording around the number is unclear; treat "half the cuff width" as approximate.) — [Live2D JUKU 第76回, 2026-04-22, auto-captions](https://www.youtube.com/watch?v=YtoztE7aACU)
- For the wrist, a circular guide (circle with a cross-hair) is scaled to the wrist thickness and a semicircle of line art is added at the wrist end of the forearm. Because the wrist does not rotate more than 180 degrees, a hand-drawn semicircle is acceptable there (the elbow, which turns 360 degrees or more, should be an accurate circle). — [Live2D JUKU, 高可動の腕を作ってみよう！ダイジェスト, 2022-07-01, auto-captions](https://www.youtube.com/watch?v=kGPdqdbNnP8)
- Both the forearm end and the palm end are drawn rounded so the wrist joins naturally when it moves (same rule as thigh/calf at the knee). — [きぬたまゆ #2, 2025-08-28, auto-captions](https://www.youtube.com/watch?v=56imn6f2CrM)
- One rigger adds circular joint parts ("ball-jointed doll" idea) not only at the elbow but also at the shoulder and wrist, with a circle guide layer marking the centre for the rotation deformer. — [marunaru, Live2Dモデリングで大きく動く腕を作ろう！, 2021-03-31](https://note.com/marunaru82/n/n03aea05f41d0)
- The wrist was made its own part "to make rotation easier". — [さらえみ, 2022-02-09](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)
- General overlap rule ("のりしろ"): extend each part slightly under its neighbour; the arm root must extend a sufficient range under the shoulder part so no gap opens when rotated. No number given. — [白い鴉, 2026年版](https://shiroikarasu.net/live2d-part-separation-illustrator-guide/)
- Official guidance: paint extra for parts that move a lot or that become visible when another part moves; do the extra paint on new layers in the separation PSD. No number given. — [Live2D Editorマニュアル, 素材分けについて, updated 2024-01-04](https://docs.live2d.com/cubism-editor-manual/divide-the-material/)

Keeping hand, cuff and forearm together when the wrist turns
- The rotation deformer for the forearm contains the sleeve and hand parts that move with it; its centre sits on the centre of the circular joint part. — [さらえみ, 2022-02-09](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)
- Deformer chain for a swaying arm: shoulder rotation > elbow rotation > wrist rotation. The wrist rotation deformer holds palm and fingers, is placed on the wrist, and its handle points to the fingertips. Forearm sleeve + cuff lace front/back go into their own warp deformer (sleeve sway), and the lace front/back into a second warp deformer. — [きぬたまゆ, 【Live2D講座#13】指先までふわふわ, 2026-06-06, auto-captions](https://www.youtube.com/watch?v=UUPNAlTIOSA)
- The forearm–palm seam is joined with Glue: both meshes get identical vertices in the overlap, and the glue weight is set as a gradient (one end follows the forearm, the other the palm, blended in the middle); a fully one-sided weight makes the seam fail. — [きぬたまゆ #13, 2026-06-06, auto-captions](https://www.youtube.com/watch?v=UUPNAlTIOSA)
- Details that sit on a rotating forearm/hand (the tutorial names cufflinks as an example use) are handled by clipping them to the forearm ArtMesh ID and by opacity keys placed 0.1 away from the neutral key so they vanish as soon as the hand turns away. — [Opal Altalune, Live 2D Hand Rigging Tutorial Part 3, 2022-09-03, auto-captions](https://www.youtube.com/watch?v=mXMkmkxylTg)

Rotation ranges that tracking software sends to the wrist/hand
- nizima LIVE recommended ranges: hand angle X −180..180 (palm = 0, horizontal turn about the wrist), angle Y −90..90 (vertical turn), angle Z −180..180 (lean). Angles are computed from the palm only, not the fingers; position is measured at the wrist. — [nizima LIVE マニュアル, ハンドトラッキングの仕様, updated 2024-10-02](https://docs.nizimalive.com/manual/handtracking-parameter-list/)
- VTube Studio: HandLeft/RightAngleX and AngleZ are each between +/−180. — [DenchiSoft, VTube Studio Wiki: Hand Tracking](https://github.com/DenchiSoft/VTubeStudio/wiki/Hand-Tracking)
- One hand-tracking rigger keys hand angle Z "within the range where you can wave bye-bye without it looking broken" and handles the twist by swapping to a back-of-hand set when the hand is exactly edge-on. — [しららぎ, 【Live2Dモデル作成記④】腕の動き(ハンドトラッキング), 2024-04-14](https://coconala.com/blogs/2995247/413880)

Masks as an alternative
- Inverted clipping mask: an ArtMesh clipped to another with [マスクを反転] is hidden where the mask is, instead of shown. Needs SDK 4.0 / Cubism 4.0 target or later. — [Live2D Editorマニュアル, マスクの反転, updated 2019-09-04](https://docs.live2d.com/cubism-editor-manual/invert-mask/)
- An inverted mask can use an invisible (opacity 0 %) mask ArtMesh: shown as a way to hide part of a kimono panel where a transparent mask shape sits, with the line art clipped to the base. The author calls it a rarely needed technique. — [きぬたまゆ #2, 2025-08-28, auto-captions](https://www.youtube.com/watch?v=56imn6f2CrM)
- Mask count limits when exporting for SDK: 36 per model (Native, Web), 64 per scene (Unity); performance cost, "use the minimum necessary". — [Live2D Editorマニュアル, クリッピングマスク, updated 2026-07-30](https://docs.live2d.com/cubism-editor-manual/clipping-mask/)

### Inferences
- The "hand passes through the cuff" look is produced by a three-layer sandwich (cuff/sleeve front, then hand and wrist, then cuff inside/back filled dark), with the wrist end hidden under the front piece. This matches all four cuff descriptions above (きぬたまゆ, アドグローブ, JUKU, 夏水かなた) even though none of them states it as one rule.
- "Half the cuff width" for the hidden extension and "rounded semicircle sized to the wrist thickness" are the only size rules found. A reasonable reading is that the hidden wrist should be at least a semicircle of wrist radius, and not longer than about half the cuff width, because a longer stump swings out of the cuff when the wrist rotates.
- Keeping the hand centred in the cuff follows from where the pivot is: every source puts the wrist rotation deformer on the joint centre (circle-guide centre) and keeps cuff pieces in the forearm's deformer, not the hand's. So the cuff stays with the forearm and the hand pivots inside it.
- No source uses a clipping mask to hide the wrist in the cuff. Masks appear only for details riding on the forearm and for cloth cut-outs. Given the mask limits for SDK targets, layering looks like the default and masking the exception.

### Gaps
- No source states a safe wrist rotation range before the hand must be redrawn. The nearest facts are the tracking ranges (±180 X/Z, ±90 Y) and the practice of redrawing the hand per orientation (さらえみ) or swapping front/back sets at edge-on (しららぎ).
- No pixel or percentage figure for hidden wrist length other than the unclear "half the cuff width" caption.
- No source describes how the hand is kept centred in the cuff during wrist rotation as an explicit rule.
- The CLIP STUDIO TIPS article on dividing parts (tips.clip-studio.com article 2684) could not be fetched; only its snippet (arm split into shoulder–elbow and elbow–wrist) was seen.

## 2. Sweater paws / hand hidden in the sleeve (萌え袖)

### Takeaway
Almost nothing public explains 萌え袖 rigging step by step. What exists shows it treated like any other arm/hand variant: either the base design simply has no visible fingers, or it is an on/off variant listed alongside other hand variants, which implies whole-part replacement by opacity rather than an overlay.

### Cited Findings
- A seller's build log for a model whose base outfit is 萌え袖 says the fingertip modelling step is skipped because there are no fingertips, but adds that the parts are better made anyway. — [もいもい, Live2Dモデル制作～販売まで⑥ 身体のモデリング, 2025-07-16](https://note.com/moimoi_sp/n/n5310a594e40d)
- The same author's next article handles extra arm poses as variants: the lower arm gets a show/hide setting in the base rig, it is hidden, and the added variant parts are rigged in the usual order (mesh, physics, XY, Z, show/hide). Arm variants are in the "cannot be combined" group. — [もいもい, ⑦ 差分のモデリング, 2025-07-18](https://note.com/moimoi_sp/n/n1375ae2f2d09)
- In expression files (exp3.json) each arm variant must also write 0 to every other arm variant's visibility parameter, otherwise several arms show at once. — [もいもい ⑦, 2025-07-18](https://note.com/moimoi_sp/n/n1375ae2f2d09)
- Commercial listings describe 萌え袖 as an ON/OFF switch or as a "hand variant / 萌え袖" option (search-result snippets only, no method given). — [YouTube Shorts listing, 模型展示08](https://m.youtube.com/shorts/00M1Hds1g6o); [Lancers portfolio entry](https://www.lancers.jp/profile/5f609e157a8d9/portfolio_popup/657610)
- Generic rule for a replacing variant: the variant part goes 0 % to 100 % opacity while every part of the normal version is added to the same parameter and goes 100 % to 0 %. — [伊糖だねこ, Live2D練習記録⑨ 差分作成, 2026-01-27](https://note.com/itodaneko/n/ne16209ddafb5)
- One rigger reuses the arms across toggles and draws only new hands for each arm toggle, and notes Glue can be disabled by a toggle. — [Soulty (Live2D modeller), X post 2025-03-11, seen via mirror](https://www.24vids.com/video/multiple-arm-toggles-can-also-become-heavy-because-of-different-arm-parts-so-i-p-tw-1899398561097277927)

### Inferences
- Because sellers list 萌え袖 next to other "hand variants", and because arm variants are rigged as mutually exclusive replacements, the likely standard is a separate sleeve-end drawing that replaces the normal cuff + hand (forearm upper part reused), not a sleeve overlaid on top of a still-visible hand.
- "Two cuffs showing" is the same failure as the "extra arms" case: it happens when the normal cuff's opacity is not keyed to 0 on the variant parameter. The fix in the sources is to add every normal part to the variant parameter, and to zero the competing variants in each expression file.
- Soulty's note suggests the cheapest split: keep upper arm and most of the forearm shared, and swap only the sleeve end + hand.

### Gaps
- No tutorial, note or forum answer was found that explains how a 萌え袖 sleeve is drawn (how far the sleeve covers, whether fingertips peek out) or rigged. Searches in Japanese and English returned listings and the build log above only.
- Whether riggers prefer overlay vs replacement is not stated anywhere I could find; the conclusion above is inference.

## 3. Hand-shape swapping: parameter design, key positions, cross-fade vs instant swap

### Takeaway
Two families exist: the official SDK "pose" system (part groups in pose3.json, step keys, 0.5 s cross-fade handled by the framework) and the VTuber practice of one 0–1 toggle parameter per hand/arm variant with opacity keys. Riggers who care about the transition avoid a true cross-fade and switch within a 0.01–0.1 parameter step, hiding it by moving both arms to a shared in-between pose or by foreshortening the arm at the swap.

### Cited Findings
Official pose system (for SDK-embedded models)
- Each switchable arm set must be its own Part; in the motion, every switchable part gets a key in "Live2D パーツ表示" at frame 0, 100 for shown and 0 for hidden; three or more sets work the same way. Left and right can be switched separately if they are separate parts. All switchable parts must be exported in the moc3. — [Live2D Editorマニュアル, ポーズ切り替えがあるモーションを作る, updated 2020-07-03](https://docs.live2d.com/cubism-editor-manual/change-pose/)
- pose3.json: parts with the same group number show only one at a time; other costumes' arm parts are attached with a parent ID (Link) and follow the parent; default fade is 500 ms; the part-visibility curves must be Step, other curve types can behave unexpectedly. — [Live2D Editorマニュアル, ポーズの設定, updated 2020-07-03](https://docs.live2d.com/cubism-editor-manual/pose-setting/)
- The Unity SDK converts those stepped opacity curves to linear using the fade time; the hidden part's opacity is lowered "to a level where the background does not show through" relative to the appearing part. — [Live2D SDKマニュアル, Pose (Unity), updated 2019-09-03](https://docs.live2d.com/cubism-sdk-manual/pose-unity/)
- In the native framework source the constants are: default fade 0.5 s, Phi 0.5, back-opacity threshold 0.15; the fading-out part's opacity is capped by a piecewise-linear function of the fading-in part's opacity so the see-through amount stays under the threshold. — [Live2D, CubismNativeFramework CubismPose.cpp](https://github.com/Live2D/CubismNativeFramework/blob/develop/src/Effect/CubismPose.cpp)
- Known cross-fade defect: overlapping ArtMeshes (elbow, shoulder root) become noticeable during the fade. Official counter-measures: cut the overlapping area as small as possible, blur the edge of the overlapping texture, deform so the overlap is smaller; check by setting the ArtMeshes to 50 % opacity on a changed background colour. — [Live2D Editorマニュアル, ポーズ切り替えがあるモーションを作る](https://docs.live2d.com/cubism-editor-manual/change-pose/)
- Cubism 5.3 offscreen drawing: a Part can be rendered to memory first and then given one opacity as a whole (also clipping, multiply/screen colour, blend mode); the part opacity can be keyed on parameters; enabling it forces the part to be a draw-order group and costs performance. — [Live2D Editorマニュアル, オフスクリーン描画, updated 2026-01-20](https://docs.live2d.com/cubism-editor-manual/offscreen-drawing/)

Why some riggers avoid fading
- Fade switching is the standard, low-cost method and copes with complex sleeves, but the arm visibly disappears during the fade and hurts immersion, and each arm type needs its own art, parts and parameters. — [marunaru, 2021-03-31](https://note.com/marunaru82/n/n03aea05f41d0)
- A studio method uses only two arm drawings (lowered, raised) with a squash/stretch warp on each; the show/hide parameter is not faded and switches in one frame. Stated weakness: the gap between the two drawings is wide, so slow raises look bad and fast, energetic motion suits it. — [アドグローブ HARU, 2024-07-26](https://blog.adglobe.co.jp/entry/2024/07/26/100000)

Toggle-parameter designs seen in practice
- One blend-shape parameter per variant, min 0 / default 0 / max 1; variant 0 % at 0 and 100 % at 1; normal hand parts 100 % at 0 and 0 % at 1. — [伊糖だねこ, 2026-01-27](https://note.com/itodaneko/n/ne16209ddafb5)
- To make the swap read as motion, the normal arm is keyed to rise slightly at 1.0 and the variant arm to start lower at 0.0, so the arm moves while the opacity changes. The variant was redrawn from the elbow down, because drawing only a new palm and deforming the normal arm proved awkward. — [伊糖だねこ, 2026-01-27](https://note.com/itodaneko/n/ne16209ddafb5)
- Hand-tracking toggle on "HandRightFound" (0..1): three keys at 0, 0.5, 1 for position, with both the lowered arm and the tracked arm moved to roughly the same middle pose at 0.5; extra keys at 0.49 and 0.51 carry the opacity: tracked arm is 0 % at 0 and 0.49, lowered arm is 0 % at 0.51 and 1. The upper arm and its sleeve get the same 0.49 / 0.51 treatment. — [Opal Altalune, Live 2D Hand Rigging Tutorial Part 5, 2022-09-03, auto-captions](https://www.youtube.com/watch?v=IWSwFfBgzNM)
- Swap tied to an elbow-angle parameter over a single 0.1 step: "down" arm 100 % and "up" arm 0 % at 15, reversed at 15.1 (and −5 / −5.1 on the other side), with end keys added so only one arm ever shows. — [Caturteer-Channel, Live2D Rigging 06: Accessories & Hands, 2022-03-04, auto-captions via search excerpt](https://www.youtube.com/watch?v=IO-9w9eTvwU)
- A Live2D JUKU review stream's title states the rule: to switch without showing the moment of switching, specify the parameter at the second decimal place (Cubism parameters display to two decimals). Only title/description text was seen. — [Live2D JUKU, 第59回 Live2D作品添削生配信](https://www.youtube.com/watch?v=D-fZwZxl2rE)
- Simple accessory/hand toggles: one parameter per toggle (0/0/1, blend shape), two keyforms, opacity 0 at 0. — [chupuko, how to rig simple toggles, 2024-10-19, auto-captions via search excerpt](https://www.youtube.com/watch?v=v4WYjTp_T1Y)
- Pose toggle with outfits: one new parameter with two keyforms placed on every item to show/hide; on the "on" key set needed parts to 100 % and all others to 0 %. — [u/BlueRainAnime, r/Live2D "Rigging Multiple Layers and Poses", 2025-06-02, via search excerpt](https://www.reddit.com/r/Live2D/comments/1l17ak7/rigging_multiple_layers_and_poses/)
- Two hand drawings attached to the same forearm with one switching parameter, built "the same way as expression variants". — [Palkaloid, 無料版Live2Dで腕の稼働に挑戦中, 2024-06-12](https://palkaloid.com/922/live2d-diary/)
- Mapping a palm-facing wave onto body-lean Z for IRIAM (range 0..30): no arm raise for 0–10, start raising around 10 and switch the displayed parts there, fully raised by 15, then 15–30 drives the wave (20 one side, 25 middle, 30 other side). The wave needs a separate palm-facing hand drawing and a raised-arm drawing. — [Li:start, Vライバー(IRIAM)が知っておくべきLive2Dの知識, 2022-05-02](https://listart.jp/v%e3%83%a9%e3%82%a4%e3%83%90%e3%83%bc%ef%bc%88iriam%ef%bc%89%e3%81%8c%e7%9f%a5%e3%81%a3%e3%81%a6%e3%81%8a%e3%81%8f%e3%81%b9%e3%81%8dlive2d%e3%81%ae%e7%9f%a5%e8%ad%98-%e5%87%ba%e6%9d%a5%e3%82%8b/)

Hand orientation and finger poses by swapping drawings
- Hand orientation: the hand was drawn once per direction and switched by opacity keys on an orientation parameter (a fade); the forearm thickness is reshaped per direction. Optional refinement: deform each drawing toward the next so the in-between also moves; the author judges it unnecessary because arm moves are brief. — [さらえみ, 2022-02-09](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)
- Finger poses (pointing, peace, fist): palm is one shared part; curled fingers are drawn per pose, one layer per finger; each pose has its own parameter that swaps the finger parts, and is authored at the point of the orientation parameter where the palm looks open. — [さらえみ, 2022-02-09](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)
- Fully rigged hand: front and back sets of the hand switch when the rotating hand is exactly edge-on. — [しららぎ, 2024-04-14](https://coconala.com/blogs/2995247/413880)
- In a finger rig, duplicated segment meshes are used for different halves of the range and are left without keys outside their range ("lost") rather than keyed to 0, which the author says removes the afterimage; nails use the ArtMesh culling option so they vanish when the deformer flips. — [hal, Live2Dで手を作ってみる, 2022-04-24](https://note.com/hal0x0/n/naff761d33fb4)

### Inferences
- The disagreement is real: official docs and marunaru present fade as standard, while アドグローブ, Opal and Caturteer deliberately switch within one frame or a 0.01–0.1 step. The split follows use: SDK/game motions with authored timelines tolerate a 0.5 s framework fade; face-tracked VTuber rigs, where a parameter can sit anywhere, prefer a near-instant switch so a half-transparent double arm can never be held on screen.
- The "double image" has two distinct forms in the sources: (a) both variants visible at once because one was not zeroed (もいもい's extra arms), and (b) overlap darkening or see-through inside one fading arm (official elbow/shoulder note). Form (b) is what Cubism 5.3 offscreen part opacity addresses, since the part is composited before opacity is applied.
- Transition-hiding tricks that recur: meet at a shared pose at the switch value (Opal 0.5), make the arm move during the change (伊糖だねこ), foreshorten/squash the arm at the switch (アドグローブ, marunaru's stretch parameter), and put the switch where the silhouette is thinnest (しららぎ's edge-on hand).
- Parameter design in practice is "one toggle per variant", not "one parameter with N keys", except for orientation, where one parameter cycles through N redrawn hands (さらえみ). The cost of per-variant toggles is that mutual exclusion must be enforced outside the model (expression files, pose groups).

### Gaps
- No source measured or stated why 0.49/0.51 rather than a shared 0.5 key (the practical reason, a held half-transparent frame, is my inference).
- The JUKU 第59回 stream has no captions available; only its title/description rule was seen.
- No source covers "hand in sleeve" or "hand over mouth" as swap examples with numbers.

## 4. Draw order: values, groups, arms passing in front of the face, pitfalls

### Takeaway
Draw order is a 0–1000 number (default 500) that can be keyed on parameters per ArtMesh or, better, per Part via a draw-order group. The common arm recipe is: put forearm + hand in a part, make it a draw-order group, and key the group above body and face on a dedicated parameter or on the toggle. The main pitfalls are that the change is a visible pop, that every keyform combination stores its own value, and that a group's own number overrides the objects inside it.

### Cited Findings
Mechanics
- Draw order ranges 0–1000; larger is in front; on a tie the part higher in the Parts palette is in front; it can be assigned to parameters like a keyform; inspector buttons step by 1, 10, 100. — [Live2D Editorマニュアル, 描画順について, updated 2025-03-13](https://docs.live2d.com/cubism-editor-manual/draworder/)
- Tie-break differed in Cubism 2 (lower in the list in front), so old advice does not transfer. — [須澤元貴, Live2D Cubism 2制作TIPS集, 2016-07-23 (updated 2026-10-31)](https://cg-method.com/vtuber/live2d-cubism2-summary-article/)
- Draw-order group: the Part itself gets a draw order (default 500, effective only once grouped); objects inside take the group's order globally and keep a local order among themselves; this makes the part behave like one layer, prevents the unnatural effect of draw order changing gradually, and a grouped part can take draw-order keyforms. Official advice is to use groups when several objects' order must be parameter-controlled. — [Live2D Editorマニュアル, 描画順グループ, updated 2018-09-06](https://docs.live2d.com/cubism-editor-manual/drawing-order-group/)
- Multi-key editing changes draw order (0–1000) or opacity across many keyforms at once, either overwrite or selected keys only; the manual's example raises eyelashes 500 to 800 so they draw in front of the front hair, for only the four "smiling blink" keyforms. — [Live2D Editorマニュアル, マルチキー編集機能](https://docs.live2d.com/cubism-editor-manual/multi-key/)
- Draw order can be keyed only on drawable objects/parts, not on deformers. — [Rhianna's Studio, Explaining draw order (Live2D Quick Tips #2), 2021-06-01, auto-captions](https://www.youtube.com/watch?v=D17o2OJyDGQ)

Arm recipes
- Forearm in front of / behind the body: the forearm is behind the clothes by default; a dedicated parameter with two keys brings it in front at +1. The hand and forearm objects are gathered into parts, the parts are set as draw-order groups, and the group's draw order is keyed to be in front of the body and the face area. — [Live2D JUKU, 高可動の腕 ダイジェスト, 2022-07-01, auto-captions](https://www.youtube.com/watch?v=kGPdqdbNnP8)
- The lower-arm folder is made a draw-order group so the folder can be keyed to the front of the body for arm toggles. — [Soulty, X post 2025-03-11, via mirror](https://www.24vids.com/video/multiple-arm-toggles-can-also-become-heavy-because-of-different-arm-parts-so-i-p-tw-1899398561097277927)
- When the forearm swings inward, its part draw order is set so it shows in front of the body; finger part draw orders are also keyed with hand rotation because bent fingertips otherwise stack wrongly. — [しららぎ, 2024-04-14](https://coconala.com/blogs/2995247/413880)
- Bringing a tracked arm in front of the body by selecting everything under its deformer and applying multi-key editing, additive, +100. — [Opal Altalune Part 5, 2022-09-03, auto-captions](https://www.youtube.com/watch?v=IWSwFfBgzNM)
- Palm draw order 210 for the lowered hand and 925 for the raised/waving hand in one rig. — [Caturteer-Channel, 2022-03-04, auto-captions via search excerpt](https://www.youtube.com/watch?v=IO-9w9eTvwU)
- A hand that normally draws above the face must drop below the trousers when swung down; expression variants never needed draw order, motion parameters do. — [Palkaloid, 2024-06-12](https://palkaloid.com/922/live2d-diary/)
- A standalone hand-tracking hand model added on top of an existing character uses a base draw order of 600 so it sits above the character's baseline. — [LITTLEBIT CHANNEL, 手のモデルの作り方 #2 パラメータ準備, 2022, auto-captions](https://www.youtube.com/watch?v=NNWe23tWzkE)
- Small order nudges are enough: ear 503 and front hair 504 over a head at 500 so the ear passes in front of the head but stays behind the front hair. — [Rhianna's Studio, 2021-06-01, auto-captions](https://www.youtube.com/watch?v=D17o2OJyDGQ)
- An older study notes Live2D never changes draw order unless set by hand, and that starting with the forearm in front shows a broken elbow line, so the forearm should start behind. (Cubism 2 era.) — [安藤彩乃, 2Dイラストからのアニメーション作成における作業効率化に関する研究, 東京工科大学 卒業論文 2014](https://gamescience.jp/2014/Paper/Andou_2014.pdf)

Pitfalls
- Controlling a wrap-around hair lock by lowering its draw order makes it appear and disappear abruptly; the author recommends avoiding draw order for that and using an inverted mask instead (see section 5). — [Danne JeArc, 【ゆっくりLive2D解説】顔に回り込む髪のモデリング, 2022-12-16, auto-captions](https://www.youtube.com/watch?v=IX7vgdOMjs4)
- If the keyed object is also driven by physics, it can flicker in front of and behind the other object in the viewer/tracking app; suggested fix is an extra key very close to the end key so the order changes only near the extreme. — [Rhianna's Studio, 2021-06-01, auto-captions](https://www.youtube.com/watch?v=D17o2OJyDGQ)
- Draw order is stored per keyform: an object on two 3-key parameters has 9 combinations, and the author found only 1 of 9 had the intended order. Wrong combinations are found fastest by playing the random pose in the physics settings. Changing the global order after rigging also broke the face parts. — [Palkaloid, 2024-06-12](https://palkaloid.com/922/live2d-diary/)
- A forearm at 700 still drew behind the torso (about 500) because its group's draw order was 400; setting the group to 700 fixed it. — [旧Live2Dコミュニティ, 腕を曲げると背中側に表示されてしまう, 2020-06](https://forum.live2d.com/discussion/1909/%E8%85%95%E3%82%92%E6%9B%B2%E3%81%92%E3%82%8B%E3%81%A8%E8%83%8C%E4%B8%AD%E5%81%B4%E3%81%AB%E8%A1%A8%E7%A4%BA%E3%81%95%E3%82%8C%E3%81%A6%E3%81%97%E3%81%BE%E3%81%86)
- Checklist when an order fix does not take: folder/group order, mask source and target swapped, several parameters with competing order settings. Reordering the parts list alone does not change what a numeric order decides. — [白い鴉, Live2Dのパーツが前後関係で隠れる・消える時の直し方【2026年版】, 2026-08-31](https://shiroikarasu.net/live2d%e3%81%ae%e3%83%91%e3%83%bc%e3%83%84%e3%81%8c%e5%89%8d%e5%be%8c%e9%96%a2%e4%bf%82%e3%81%a7%e9%9a%a0%e3%82%8c%e3%82%8b%e3%83%bb%e6%b6%88%e3%81%88%e3%82%8b%e6%99%82%e3%81%ae%e7%9b%b4%e3%81%97/)
- Leave gaps between group values (roughly 100–700 used, in steps of 100) so later insertions are possible. — [黒葛原, 【Live2D】のんびりセルフ受肉していく③データ整理・パーツ整理編, 2026-03-05](https://note.com/tsudurahara/n/n046ac5a66570)

### Inferences
- The official phrase about groups preventing a "gradually changing" order implies that keyed draw-order values are interpolated between keys, so ungrouped objects with different values cross their neighbours at different parameter positions and the arm changes layer piece by piece. Grouping makes the whole arm cross at once. I found no official sentence that states the interpolation rule directly.
- The switch itself can never be smoothed; all sources treat it as a pop to be hidden (near the extreme of a range, during a fast move, or at the same instant as an opacity swap). That is why arm draw order is usually keyed on the same parameter as the toggle or on a dedicated two-key "front/behind" parameter rather than on a continuous angle.
- Three ways to get an arm in front of the face appear, with different costs: (1) key the group's draw order (cheap, one pop); (2) a separate variant arm that simply has a high fixed draw order and is shown by opacity (no order keys at all, the pop is the swap); (3) Opal-style additive offset on all pieces (works without groups but must be repeated per keyform).
- Splitting the arm into a behind-body upper arm and an in-front forearm/hand group is the default structure in the JUKU and Soulty recipes; no source duplicates a whole arm solely for draw order, although hal and LITTLEBIT duplicate finger segments for that purpose.

### Gaps
- No official statement was found on whether draw order interpolates linearly and how it is rounded between keys.
- No source shows draw order keyed in a motion timeline (animation-side) for arms; all examples key it in the model.
- Reddit threads could only be seen as short search excerpts.

## 5. Arms versus long hair and the face

### Takeaway
By default arms sit low in the stack (roughly 250–450) and front/side hair high (roughly 700–830), so hair locks hanging over the chest naturally draw over an arm that crosses the chest. To put a hand in front of face or hair, riggers raise the forearm/hand group above those values; for partial cases (something tucked behind or passing around) they use an inverted clipping mask rather than draw order. No source describes a physics collision between hair and hands.

### Cited Findings
Typical stack values
- One beginner-to-intermediate log: lower body 200, shirt 200, vest 300, arms 300, jacket 400, face 600, eyes 700, hair 700; back hair basically 150, but back-hair strands that should come in front of the shoulder are 400. — [黒葛原, 2026-03-05](https://note.com/tsudurahara/n/n046ac5a66570)
- Kimono example: shoes about 200, torso to hips about 300, face area about 500, sleeves 250 (lower kimono 300), neck 200, back hair 100, ears 600, glasses 700; all parts start at 500. — [きぬたまゆ #2 and #3, 2025-08-28 / 2025-09-08, auto-captions](https://www.youtube.com/watch?v=0qbFhGl5Buo)
- Cubism 2 official sample "千歳" as recorded by a third party: front hair 830, face 500, ears and arms 450, neck 400, back hair and body 300 (eyebrows/eyelid lines 850). — [須澤元貴, Cubism 2制作TIPS集, 2016 (updated 2026)](https://cg-method.com/vtuber/live2d-cubism2-summary-article/)
- A typical complaint is "the arm goes behind the hair when a parameter moves", attributed to draw order; swinging items (hair, chest, accessories) are named as the parts whose front/back relation breaks most easily, and the advice is to confirm the order in the rest pose before adding physics. — [白い鴉, 2026-08-31](https://shiroikarasu.net/live2d%e3%81%ae%e3%83%91%e3%83%bc%e3%83%84%e3%81%8c%e5%89%8d%e5%be%8c%e9%96%a2%e4%bf%82%e3%81%a7%e9%9a%a0%e3%82%8c%e3%82%8b%e3%83%bb%e6%b6%88%e3%81%88%e3%82%8b%e6%99%82%e3%81%ae%e7%9b%b4%e3%81%97/)

Hand in front of the face
- A "right hand at the mouth" variant and "both hands up" variants are built as redrawn elbow-down parts shown by opacity, given their own warp deformer on body rotation X/Y/Z (parented under the shoulder rotation so position roughly matches), then a position deformer above that, then physics for wrist ornaments. — [伊糖だねこ, 2026-01-27](https://note.com/itodaneko/n/ne16209ddafb5)
- The forearm/hand group's draw order is keyed above the body and the face area for poses. — [Live2D JUKU, 高可動の腕 ダイジェスト, 2022-07-01, auto-captions](https://www.youtube.com/watch?v=kGPdqdbNnP8)
- Chin-on-hand and crossed-arm gestures need a rotation deformer on the arm plus a show/hide parameter switched in one frame. — [アドグローブ HARU, 2024-07-26](https://blog.adglobe.co.jp/entry/2024/07/26/100000)

Masks instead of order for "around/behind" cases
- Tucking side hair behind the ear: do not split the hair into above-ear and below-ear pieces; keep it merged, clip it to the ear and tick invert mask. — [Yahoo!知恵袋 answer, question q10281403095](https://detail.chiebukuro.yahoo.co.jp/qa/question_detail/q10281403095)
- Inverted masks are described as convenient for the hair-behind-ear expression; clipping and inverted mask cannot be combined on one object; 36 or fewer masks recommended for app use. — [ナナメ, パーツ分けのススメ, 2021-04-30](https://note.com/7name/n/nbdd9d5a33287)
- Hair that wraps behind the face outline: duplicate the face outline/skin, reshape the duplicate per head angle so it covers exactly what should hide the hair (made larger to allow for hair sway), set the duplicate's opacity to 0 with multi-key editing, clip the hair to it and invert the mask. Result: skin is revealed gradually instead of popping. The author still calls the result slightly unnatural and suggests not designing such hair. — [Danne JeArc, 2022-12-16, auto-captions](https://www.youtube.com/watch?v=IX7vgdOMjs4)
- An inverted mask also stops colour build-up where two semi-transparent objects overlap. — [Live2D Editorマニュアル, マスクの反転](https://docs.live2d.com/cubism-editor-manual/invert-mask/)

Design-side avoidance
- Costumes that interfere with arm motion are handled by restricting motions (a cape: no arm raise; large waist decoration: no hands-on-hips) or limiting the model to A-pose motions, because heavy interference needs wrinkle, crush and slack art. — [marunaru, 2021-03-31](https://note.com/marunaru82/n/n03aea05f41d0)

### Inferences
- With arms near 300–450 and front/side hair near 700–830, an arm raised across the chest goes under the hanging hair locks by default, which is physically right for hair lying on the chest. The arm only "cuts through" hair when part of the arm chain is above the hair and part below (upper arm at 300, hand group at 900). The split point should be chosen where the arm is covered anyway (inside the sleeve or at the elbow circle).
- For a hand in front of the face, the whole forearm+hand group must exceed the highest face-area value (eyes/eyelashes/front hair, often 700–850), not just the face base at 500–600. Caturteer's 925 and the manual's 800 example are consistent with this.
- The inverted-mask technique generalises to hands: a hair lock can be clipped (inverted) to an invisible copy of the hand so the hand appears to pass in front of that one lock while the lock stays in front of the body. No source demonstrates this for hands; it is an extension of the ear and face-outline examples.
- Since no source mentions hair physics reacting to a hand, the practical workaround in the sources is avoidance: mask shapes made larger than needed to allow for sway, checking order in the rest pose before physics, and restricting gestures that would need contact.

### Gaps
- No source describes hair being pushed, lifted or deformed by a hand (pushing hair back, rubbing eyes), nor any collision workaround for physics-driven hair. Searches in Japanese and English found nothing specific.
- No source gives a rule for long front locks versus an arm raised in front of the chest; the layering above is assembled from general stack values.
- No worked example of yawning-hand-over-mouth with draw-order numbers was found; the nearest is the "hand at the mouth" variant (伊糖だねこ), which does not list its draw order.

## 6. Mesh and deformer advice for hands and fingers

### Takeaway
Hands are split into palm (often a separate back-of-hand), thumb and four fingers; for bending, each finger is further split into 2–3 joint segments plus nail, with joint ends drawn as circles/ellipses. Fingers are bent with nested per-joint rotation deformers (often with a warp child), or with deformation paths for light sway; fully trackable hands need front and back sets and per-finger draw-order keys, about 32–37 parts per hand.

### Cited Findings
How the hand is split
- Light split for body-angle motion: thumb, index, palm, middle, ring, pinky (six parts). Splitting fingers lets the hand move naturally with body angle; a streaming-only model whose hands barely show can use one layer. — [きぬたまゆ #2, 2025-08-28, auto-captions](https://www.youtube.com/watch?v=56imn6f2CrM)
- High-mobility split: back of hand, palm, thumb, then index to pinky each cut from root to tip. For the palm, join the finger roots with a line and keep the silhouette smooth without sharp bumps, so a small misalignment between palm and fingers does not show; remove shadows that belong to the thumb from the palm; the thumb part includes the palm line that connects to it; avoid both gaps and excess between palm and finger roots. — [Live2D JUKU, 高可動の腕 ダイジェスト, 2022-07-01, auto-captions](https://www.youtube.com/watch?v=kGPdqdbNnP8)
- Fist-capable split: every finger divided at its three joints; the hidden end of each segment is drawn, with a dark line for the joint, otherwise the joint cannot be shown when bent. — [CGbox, 【Live2D】色んな動作に使える！握りこぶしの作り方, 2020-05-11](https://cgbox.jp/2020/05/11/live2d-hand-nigiru/)
- Hand-tracking split: arm layer at the bottom, hand on top; per finger from the top: nail, first joint, second joint, root; joint and root parts each consist of a black fill plus a skin fill so the black reads as the outline; boundaries between segments are drawn as ellipses so the line looks natural when bent. — [LITTLEBIT CHANNEL, 手のモデルの作り方 #1 パーツ分け, 2022, auto-captions](https://www.youtube.com/watch?v=oX4IFP0I14Y)
- Part count for a hand-tracked hand: 3 parts per finger × 5 fingers × front and back = 30, plus palm front and back = 32, plus 5 nails if bare-handed. Finger joints are drawn as clean circles at the illustration stage. — [しららぎ, 2024-04-14](https://coconala.com/blogs/2995247/413880)
- Finger texture drawn symmetric per segment, with an outlined perfect circle on the middle segment as a silhouette helper; gradients at fingertip and root. Bending "softly without flexing the base" is easier to build than a tight fist, because the base is shared by four fingers. — [hal, 2022-04-24](https://note.com/hal0x0/n/naff761d33fb4)
- Drawing fingers per pose instead of rigging joints is also used (palm shared, fingers redrawn), chosen because splitting and deforming joints was judged far more time-consuming. — [さらえみ, 2022-02-09](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)

Deformers and keys
- Fist rig: deformer parent chain third joint > second > first; each joint is a rotation deformer with a warp deformer child (rotate coarsely, fix the joint bulge with the warp). Start with two keys (open, closed), then add a key where the in-between breaks. — [CGbox, 2020-05-11](https://cgbox.jp/2020/05/11/live2d-hand-nigiru/)
- Finger draw order listed for a palm-facing hand: thumb, pinky, ring, middle, index (order of the list as given; it changes with hand direction). — [CGbox, 2020-05-11](https://cgbox.jp/2020/05/11/live2d-hand-nigiru/)
- Tracking hand: fingertip+first-joint objects go in one rotation deformer, which is nested with the second-joint object in another; the thumb uses warp deformers at the same places because a rotation deformer there would break the shape made for hand rotation X; each finger parameter gets two keys with the bent pose at 0; root-colour objects are keyed too so the knuckle bulges when bent and stretches when straight; nails are restored to their original form at the bent key. — [LITTLEBIT CHANNEL, #4 指を曲げる動き, 2022-05-12, auto-captions](https://www.youtube.com/watch?v=v3Z8PlrTmJE)
- Hand rotation X on that model: each finger, the palm and the arm get warp deformers with three keys (palm front, mid-turn, back front); the palm warp is narrowed toward its centre mid-turn, the thumb's deformer is flipped over, joint groups are made draw-order groups and keyed at the far end, nails get keys so they appear on the back side; warning not to add too many keys. — [LITTLEBIT CHANNEL, #3 手の回転Xの作成, 2022, auto-captions](https://www.youtube.com/watch?v=snPMK_N17RY)
- That model uses 11 parameters per hand (found, position X/Y/Z, angle X, angle Z, five fingers) with IDs and ranges matched to VTube Studio; hand depth Z is made by scaling the hand and thickening/shortening the arm root. — [LITTLEBIT CHANNEL, #2 and #5, 2022, auto-captions](https://www.youtube.com/watch?v=lZ-tUEfKMac)
- Alternative finger rig without rotation deformers, glue or masks: per-finger parameter X with keys at −180, −90, 0, 90, 180 and an open/close parameter with keys at 0, 0.5, 1; tip and middle deformers are duplicated so 0–0.5 and 0.5–1 use different material, hiding the flip; making tip and middle straight at 0.5 eases authoring. — [hal, 2022-04-24](https://note.com/hal0x0/n/naff761d33fb4)
- Light finger sway: each finger gets a deformation path with control points on the joints, influence radius set so the circle roughly reaches the neighbouring path; one "finger" blend-shape parameter −1..1 with three keys (+1 spread, −1 closed); the palm is also keyed to stay attached. Physics: four pendulums output to shoulder, elbow, wrist and finger sway, inputs body rotation X, Z and Y at 50 % each. — [きぬたまゆ #13, 2026-06-06, auto-captions](https://www.youtube.com/watch?v=UUPNAlTIOSA)
- Hand order of work for a tracked hand: angle Z (wave direction) first, then rotation (twist) together with finger joints; the palm is deformed to a side view, fingers are moved along it, the bend is authored in side view, then that bent state is deformed back for the front view; repeat for each finger and for both faces. Arms are built large-to-small (upper arm, forearm, hand), the reverse of the usual small-to-large order. — [しららぎ, 2024-04-14](https://coconala.com/blogs/2995247/413880)

Numbers
- Finger tracking parameters run 0..1 with 1 = straight and 0 = curled (nizima: HandLeftFingerThumb/Index/Middle/Ring/Pinky and HandLeftOpen, default 1; VTube Studio: HandLeftFinger_1_Thumb … _5_Pinky, HandLeftOpen). Hand position is −1..1 in nizima and −10..10 in VTube Studio. — [nizima LIVE マニュアル, 2024-10-02](https://docs.nizimalive.com/manual/handtracking-parameter-list/); [VTube Studio Wiki](https://github.com/DenchiSoft/VTubeStudio/wiki/Hand-Tracking)
- Forearm rotation ranges used: ±270 degrees on a symmetric parameter with three keys (JUKU); about 270 degrees (しららぎ); 0→0°, 5→170°, 10→360° with Repeat on a 0–10 parameter (さらえみ); "nearly 360" with extra range kept for anticipation and follow-through (marunaru). — [Live2D JUKU digest](https://www.youtube.com/watch?v=kGPdqdbNnP8); [しららぎ](https://coconala.com/blogs/2995247/413880); [さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/); [marunaru](https://note.com/marunaru82/n/n03aea05f41d0)
- Joint part geometry: a perfect circle whose diameter equals the width of forearm/upper arm; misaligned lines between the circle and the arm cause failures. — [さらえみ, 2022-02-09](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)
- Mesh: divide more finely around the elbow before shaping it, move groups of vertices coarsely first, keep the number of keys minimal and re-edit the mesh rather than add keys for small errors. — [Live2D JUKU digest, 2022-07-01, auto-captions](https://www.youtube.com/watch?v=kGPdqdbNnP8)
- Warp deformers: adjust the conversion division count so grid cells are close to square; going from 2 to 3 vertical divisions made a three-stage sleeve sway easier. For a partially stopped reach, the cuff's mesh and warp grid should be small and precise because the circular wrap-around must hold. — [きぬたまゆ #13](https://www.youtube.com/watch?v=UUPNAlTIOSA); [アドグローブ HARU](https://blog.adglobe.co.jp/entry/2024/07/26/100000)
- Shadows: avoid strong shadows near rotating joints (ask the illustrator not to shade near the rotation guide; one author removed arm shadows entirely). — [marunaru](https://note.com/marunaru82/n/n03aea05f41d0); [さらえみ](https://saraemi.com/vtuber/2022/02/09/live2d_arm/)

### Inferences
- There are three tiers and the sources agree on what each costs: (A) hand as 1 layer or 6 parts with path/warp sway only; (B) palm + fingers with per-pose redrawn finger sets swapped by opacity; (C) 3-segment fingers with nested rotation deformers, front/back sets and keyed draw order (32+ parts per hand). Tier B is the usual choice for toggled gestures such as peace sign and pointing; tier C exists mainly for hand tracking.
- The only per-finger angle numbers are tracking ranges (0..1) and hal's ±180 finger-X keys; no source gives bend angles per joint in degrees.
- Round joint ends (circle of limb width) are the shared geometric rule from elbow down to finger joints. The size rule is explicit for the elbow and stated only qualitatively for wrist and fingers.

### Gaps
- No source gives mesh division counts for a palm or finger ArtMesh, nor per-joint bend angles.
- The LITTLEBIT series and the JUKU digest were read through noisy auto-captions; parameter names and a few numbers in them could not be confirmed against on-screen text.
- Opal Altalune's Parts 1, 2 and 4 (asset setup, finger rigging, arm rigging) were not read; only Parts 3 and 5 were.
