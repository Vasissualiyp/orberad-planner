import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as G from '../../src/orberad_planner/static/lib/gesture.js';

const g = (o = { holdable: true }, type = 'mouse') => {
  const k = G.createGesture(o);
  k.down(100, 100, 0, type);
  return k;
};

test('hold and slop are the documented values', () => {
  assert.deepEqual([G.HOLD_MS, G.SLOP, G.TOUCH_SLOP], [450, 8, 10]);
});
test('still until the hold time is a hold, once', () => {
  const k = g();
  assert.equal(k.tick(200), null);
  assert.equal(k.tick(449), null);
  assert.equal(k.tick(450), 'hold');
  assert.equal(k.tick(500), null);
  assert.equal(k.up(600), 'hold-click');
});
test('jitter and then still is a hold', () => {
  const k = g();
  assert.equal(k.move(105, 100, 50), 'undecided');
  assert.equal(k.move(100, 105, 120), 'undecided');
  assert.equal(k.tick(460), 'hold');
});
test('a mouse that moves 9 px is a carry, and a carry never holds', () => {
  const k = g();
  assert.equal(k.move(109, 100, 100), 'carry');
  assert.equal(k.tick(600), null);
  assert.equal(k.up(700), 'end');
});
test('a finger that moves before the hold is scrolling; one that does not move lifts', () => {
  const quick = g({ holdable: true }, 'touch');
  assert.equal(quick.move(100, 130, 80), 'cancel');
  assert.equal(quick.tick(600), null);
  const held = g({ holdable: true }, 'touch');
  assert.equal(held.move(105, 105, 80), 'undecided');
  assert.equal(held.tick(450), 'hold');
  assert.equal(held.move(100, 200, 500), 'undecided', "a held event is the holder's");
  assert.equal(held.up(600), 'end');
});
test('a move after the hold time, before the tick ran, is still the hold', () => {
  const k = g();
  assert.equal(k.move(130, 100, 470), 'undecided');
  assert.equal(k.up(500), 'end');
});
test('a press without a move is a click', () => {
  assert.equal(g({}).up(100), 'click');
});
