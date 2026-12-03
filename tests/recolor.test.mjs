// 色替え(rig.json の recolor・runtime/puppet.js の setRecolor / recolorPixel): 印の絵の読み込み・既定で変わらない・色を替えると変わる・ほかのモデルは持たない
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { Puppet, recolorPixel, rcTint, rcLum, hexRgb, rgbHex } from '../runtime/puppet.js';

const root = new URL('..', import.meta.url);
const J = (p) => JSON.parse(readFileSync(new URL(p, root), 'utf8'));
const pngSize = (p) => { const b = readFileSync(new URL(p, root)); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };
const RIG = J('models/ai9/rig.json'), MODEL = J('models/ai9/model.json');

test('ai9 の印の絵: 宣言した層が全部あり、印の絵は層の絵と同じ大きさ', () => {
  const R = RIG.recolor;
  assert.ok(R && R.groups.knit && R.groups.string, 'recolor の組 knit・string');
  assert.equal(R.groups.knit.ch, 0); assert.equal(R.groups.string.ch, 1);
  const byName = Object.fromEntries(MODEL.layers.map((l) => [l.name, l]));
  const names = Object.keys(R.layers);
  assert.ok(names.includes('topwear') && names.includes('arm_upper-l') && names.includes('arm_fore-r'));
  for (const n of names) {
    assert.ok(byName[n], 'model.json に無い層: ' + n);
    assert.ok(existsSync(new URL('models/ai9/' + R.layers[n], root)), '印の絵が無い: ' + R.layers[n]);
    assert.deepEqual(pngSize('models/ai9/' + R.layers[n]), pngSize('models/ai9/' + byName[n].file), n);
  }
});

test('色替えの無いモデル(ai4〜ai8・ai10)は recolor を持たない', () => {
  for (const m of ['ai4', 'ai4t', 'ai5', 'ai6', 'ai7', 'ai8', 'ai10']) assert.equal(J(`models/${m}/rig.json`).recolor, undefined, m);
});

test('既定(色を選ばない)・印が 0 の所は、色が変わらない', () => {
  const k = [0.91, 0.84, 0.77];
  assert.deepEqual(recolorPixel(k, [1, 1], [null, null]), k);
  const g = { col: [0.1, 0.2, 0.5], base: hexRgb('#f0dec7') };
  assert.deepEqual(recolorPixel(k, [0, 0], [g, g]), k);
});

test('setRecolor: 元の色・null は「替えない」に戻る(描き方が今までと同じになる)', () => {
  const p = { rig: RIG, recolor: {} };
  const set = Puppet.prototype.setRecolor;
  assert.equal(set.call(p, 'knit', '#1f2a4a'), true);
  assert.deepEqual(p.recolor.knit.map((v) => Math.round(v * 255)), [0x1f, 0x2a, 0x4a]);
  set.call(p, 'knit', RIG.recolor.groups.knit.base.toUpperCase());
  assert.equal(p.recolor.knit, null);
  set.call(p, 'string', '#ff0000'); set.call(p, 'string', null);
  assert.equal(p.recolor.string, null);
  assert.equal(set.call(p, 'nai', '#ffffff'), false);
});

test('色を替えると変わる: 元の色の画素は選んだ色に、陰は同じ割合で暗く', () => {
  const base = hexRgb('#f0dec7'), col = hexRgb('#1f2a4a');
  const out = recolorPixel(base, [1, 0], [{ col, base }, null]);
  out.forEach((v, i) => assert.ok(Math.abs(v - col[i]) < 1e-9));
  const shade = base.map((v) => v * 0.5);
  const o2 = recolorPixel(shade, [1, 0], [{ col, base }, null]);
  o2.forEach((v, i) => assert.ok(Math.abs(v - col[i] * 0.5) < 1e-9));
  // 紐(ch 1)だけ替える: ch 0 の印の所は変わらない
  const s = recolorPixel(base, [1, 0], [null, { col: [1, 0, 0], base: hexRgb('#3e3936') }]);
  assert.deepEqual(s, base);
  assert.equal(rgbHex(hexRgb('#a1b2c3')), '#a1b2c3');
  assert.ok(Math.abs(rcLum([1, 1, 1]) - 1) < 1e-12);
  assert.deepEqual(rcTint([0.5, 0.5, 0.5], 0.5, 0.25), [0.25, 0.25, 0.25]);
});

test('境目の混ざった画素(F75): 印 = ニットの割合の時、元のニットの色が残らない', () => {
  const base = hexRgb('#ebd7be'), inner = [0.15, 0.15, 0.15], col = hexRgb('#222222');
  for (const a of [0.25, 0.5, 0.75]) {
    const px = base.map((v, i) => a * v + (1 - a) * inner[i]);
    const out = recolorPixel(px, [a, 0, 0.5], [{ col, base }, null]);          // B = 0.5 = ニットだけの陰 1.0
    out.forEach((v, i) => assert.ok(Math.abs(v - (a * col[i] + (1 - a) * inner[i])) < 1e-9, `a=${a}`));
  }
  // 印が 1 の所は今までどおり 選んだ色 × 陰
  const o1 = recolorPixel(base, [1, 0, 0.5], [{ col, base }, null]);
  o1.forEach((v, i) => assert.ok(Math.abs(v - col[i]) < 1e-9));
});

test('ai9 の最初の色はじゅんが選んだ色(ニット #e8e8e8・紐 #e89ab0。じゅん 2026-12-03「今の色でお願い」「紐をピンクにして」)', () => {
  const G = J('models/ai9/rig.json').recolor.groups;
  assert.equal(G.knit.start, '#e8e8e8');
  assert.equal(G.string.start, '#e89ab0');
  assert.equal(G.knit.base, '#ebd7be', 'base は絵の元の色のまま');
});
