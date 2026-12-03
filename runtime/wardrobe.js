// 髪型と服を別々に選ぶ(台帳 F75。じゅん「なんでもいいが髪の毛と服をわけてくれ」2026-12-03)。
// 服のモデル C を丸ごと使い、髪の側の物だけを髪のモデル H から差し替える。全部のモデルは同じ 960 の絵(ai-st960-expr.psd)から出ていて、
// 頭まわりのデフォーマ(cubism.json の deformers)・体の格子(body.json)・首の絵は同じなので、髪の層は H の物を C の木にそのまま付けられる。
// 何が髪の側か(models/wardrobe.json の hairLayers): 層の絵・描く順・rig.json の layers.<層>・roles(backHair・frontHair・frontLong)・
// 層が使う揺れのばね(spring・springMix)・fluff・rope・color.hair・cubism.json の parts.<層>。顔の絵(face)も髪の側(ほくろは ai6 の系統 = 毛先カール・毛先グラデの髪と組)。
// 服の側に残す物: それ以外全部(服・腕・手・紐・色替え・身振り・仕草)。armFx.frontAfter(手を顔の前へ出す時の描く場所)は C の並びのまま、無い層だけ H の同じ番目に替える。
// C の rig.json の hairSwap = { drop: [層], cut: { layer, mask, x, y } }: drop = H から持って来ない層(サンタは帽子の鈴がリボンの代わり)、
// cut = 持って来た層の絵の透明度を、印の絵(キャンバスの x, y に置く。印の不透明度 = 消す割合)で削る(帽子の下の後ろ髪)。
// ページは、選んだ髪が C 自身の髪の時はこの関数を通さない(= 今までと 1 画素も同じ)。

const HAIR_ROLES = ['backHair', 'frontHair', 'frontLong'];
const clone = (o) => JSON.parse(JSON.stringify(o));

function springsOf(layerCfg) {
  const out = [];
  if (!layerCfg) return out;
  if (layerCfg.spring) out.push(layerCfg.spring);
  if (layerCfg.springMix) out.push(layerCfg.springMix.left, layerCfg.springMix.right);
  return out.filter(Boolean);
}

// C = { model, rig }・H = { model, rig }(rig.cubism は読んだ後の中身)。hairLayers = 髪の側の層の名前。hairDir = C のフォルダから見た H のフォルダ("../ai5/")。
// 返す物: { model, rig, cut }(cut = 削る層の名前と印の絵。無ければ null)。C・H は書き換えない
export function mixHair(C, H, hairLayers, hairDir) {
  const model = clone(C.model), rig = clone(C.rig);
  const hm = H.model, hr = H.rig;
  const swap = rig.hairSwap || {};
  const drop = new Set(swap.drop || []);
  const isHair = new Set(hairLayers);
  const hLayers = hm.layers.filter((l) => isHair.has(l.name) && !drop.has(l.name));
  const hNames = new Set(hLayers.map((l) => l.name));
  const fromH = (l) => ({ ...clone(l), file: hairDir + l.file });

  // ---- 描く順: C の並びのまま。両方にある層はその場で H の絵に、C だけの髪の層は抜く、H だけの髪の層は H の並びで隣の髪の層の前(無ければ後)へ
  const cHairGone = model.layers.filter((l) => isHair.has(l.name) && !hNames.has(l.name)).map((l) => l.name);
  let list = model.layers.filter((l) => !(isHair.has(l.name) && !hNames.has(l.name)));
  list = list.map((l) => (hNames.has(l.name) ? fromH(hLayers.find((h) => h.name === l.name)) : l));
  const hOrder = hLayers.map((l) => l.name);
  hOrder.forEach((n, i) => {
    if (list.some((l) => l.name === n)) return;
    const ent = fromH(hLayers[i]);
    const next = hOrder.slice(i + 1).find((m) => list.some((l) => l.name === m));
    if (next) { list.splice(list.findIndex((l) => l.name === next), 0, ent); return; }
    const prev = hOrder.slice(0, i).reverse().find((m) => list.some((l) => l.name === m));
    list.splice(prev ? list.findIndex((l) => l.name === prev) + 1 : list.length, 0, ent);
  });
  model.layers = list;
  model.hair = { from: hairDir, layers: hOrder };

  // ---- 揺れのばね: C の髪の層だけが使っていた物を抜き、H の髪の層が使う物を H から
  const keepSpr = new Set();
  for (const [n, cfg] of Object.entries(rig.layers || {})) if (!isHair.has(n)) springsOf(cfg).forEach((s) => keepSpr.add(s));
  for (const n of cHairGone.concat([...hNames])) for (const s of springsOf((rig.layers || {})[n])) if (!keepSpr.has(s) && rig.springs) delete rig.springs[s];
  // ---- 層の設定
  for (const n of cHairGone) delete rig.layers[n];
  for (const n of hNames) {
    if (hr.layers && hr.layers[n]) rig.layers[n] = clone(hr.layers[n]); else delete rig.layers[n];
    for (const s of springsOf(hr.layers && hr.layers[n])) { rig.springs = rig.springs || {}; rig.springs[s] = clone(hr.springs[s]); }
  }
  // ---- 役(後ろ髪のグルー・垂れる束)
  for (const r of HAIR_ROLES) { if (hr.roles && hr.roles[r]) rig.roles[r] = clone(hr.roles[r]); else if (rig.roles) delete rig.roles[r]; }
  // ---- ふわふわ・ひもの物理(髪の束)・髪の色
  for (const k of ['fluff', 'rope', '_fluffDoc', '_hairSheetDoc', '_turnSquashDoc']) { if (k in hr) rig[k] = clone(hr[k]); else delete rig[k]; }
  if (hr.color && hr.color.hair) { rig.color = rig.color || {}; rig.color.hair = clone(hr.color.hair); } else if (rig.color) delete rig.color.hair;
  // ---- 頭まわりのデフォーマの子(cubism.json の parts)
  if (rig.cubism && hr.cubism) {
    for (const n of cHairGone) delete rig.cubism.parts[n];
    for (const n of hNames) { if (hr.cubism.parts[n]) rig.cubism.parts[n] = clone(hr.cubism.parts[n]); else delete rig.cubism.parts[n]; }
  }
  // ---- 手を顔の前へ出す時の描く場所: C の並びのまま。無くなった層は H の同じ番目
  const FA = rig.armFx && rig.armFx.frontAfter;
  if (FA) {
    const names = new Set(model.layers.map((l) => l.name)), hFA = [].concat((hr.armFx && hr.armFx.frontAfter) || []);
    rig.armFx.frontAfter = [].concat(FA).map((n, i) => (names.has(n) ? n : (names.has(hFA[i]) ? hFA[i] : n)));
  }
  delete rig.hairSwap;
  const cut = swap.cut && hNames.has(swap.cut.layer) ? { ...swap.cut } : null;
  return { model, rig, cut };
}
