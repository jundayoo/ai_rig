import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { mixHair } from '../runtime/wardrobe.js';
// 髪型と服を別々に(F75): 服のモデル C + 髪のモデル H の組み合わせの中身
const J = (f) => JSON.parse(readFileSync(new URL('../models/' + f, import.meta.url)));
const M = (m) => { const rig = J(m + '/rig.json'); rig.cubism = J(m + '/' + rig.cubism); return { model: J(m + '/model.json'), rig }; };
const W = J('wardrobe.json');
const names = (x) => x.model.layers.map((l) => l.name);

test('同じ髪を付け直すと、層の並びと設定は元のまま(ai9 + ai6 の髪 = ai9)', () => {
  const C = M('ai9'), X = mixHair(C, M('ai6'), W.hairLayers, '../ai6/');
  assert.deepEqual(names(X), names(C));
  assert.deepEqual(X.rig.springs, C.rig.springs);
  assert.deepEqual(X.rig.cubism.parts, C.rig.cubism.parts);
});
test('T シャツ + ウェーブ: 長い束・三つ編み・リボンが、髪の並びのとおりに入る', () => {
  const X = mixHair(M('ai4t'), M('ai5'), W.hairLayers, '../ai5/'), n = names(X);
  const i = n.indexOf('hair top');
  assert.deepEqual(n.slice(i - 2, i + 4), ['front long-l', 'front long-r', 'hair top', 'front hair', 'braid', 'ribbon']);
  assert.equal(n[0], 'back hair');
  assert.ok(n.indexOf('back hair') < n.indexOf('topwear'));
  assert.equal(X.model.layers.find((l) => l.name === 'front hair').file, '../ai5/layers/front_hair.png');
  for (const s of ['longL', 'longR', 'braid', 'strL', 'strR']) assert.ok(X.rig.springs[s], s);
  assert.deepEqual(X.rig.armFx.frontAfter, ['m_mouth_sad', 'front hair']);
});
test('ニット + ストレート: 無い髪の層とそのばねは抜け、手を前に出す場所は髪のモデルの同じ番目', () => {
  const X = mixHair(M('ai9'), M('ai4'), W.hairLayers, '../ai4/'), n = names(X);
  for (const k of ['front long-l', 'braid', 'ribbon']) assert.ok(!n.includes(k), k);
  for (const s of ['longL', 'longR', 'braid']) assert.ok(!X.rig.springs[s], s);
  for (const s of ['knitTog1', 'knitLace']) assert.ok(X.rig.springs[s], s);
  assert.ok(!X.rig.fluff && !X.rig.rope);
  assert.deepEqual(X.rig.armFx.frontAfter, ['m_mouth_sad', 'front hair', 'm_mouth_sad']);
  assert.ok(X.rig.recolor);
});
test('サンタ + ウェーブ: リボンは持って来ない・後ろ髪を削る印が付く', () => {
  const X = mixHair(M('ai7'), M('ai5'), W.hairLayers, '../ai5/');
  assert.ok(!names(X).includes('ribbon'));
  assert.ok(names(X).includes('santa_bell'));
  assert.equal(X.cut.layer, 'back hair');
  assert.ok(!('hairSwap' in X.rig));
});
