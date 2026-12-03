// ニットのあい(ai9)は、目をこするの B(rubB)を使わない(じゅん「こするbは難しいから使わなくていいかも」)。ほかのモデルは今までどおり 4 通り
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const root = new URL('..', import.meta.url);
const poses = (m) => JSON.parse(readFileSync(new URL(`models/${m}/rig.json`, root), 'utf8')).auto?.human?.acts?.rubEye?.poses;

test('ai9 の目をこするのくじ引きに rubB が無い', () => {
  assert.deepEqual(poses('ai9'), ['rubA', 'rubC']);
});

test('ほかのモデルの目をこするは A〜C(こする D は全モデルで使わない。じゅん 2026-12-02)', () => {
  for (const m of ['ai4', 'ai5', 'ai6', 'ai7', 'ai8', 'ai10']) assert.deepEqual(poses(m), ['rubA', 'rubB', 'rubC'], m);
  assert.equal(poses('ai4t'), undefined);
});

test('index.html: くじ引きに無い「こする X」のボタンは出さない', () => {
  const html = readFileSync(new URL('index.html', root), 'utf8');
  assert.match(html, /if \(g === 'rubEye' && pose && RUB_POSES && !RUB_POSES\.includes\(pose\)\) continue;/);
});
