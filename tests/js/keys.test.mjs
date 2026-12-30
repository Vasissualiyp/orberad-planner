import assert from 'node:assert/strict';
import { test } from 'node:test';

import { COMMANDS, keyAction } from '../../src/orberad_planner/static/lib/keys.js';

test('the key table, per tab', () => {
  assert.deepEqual(keyAction(']', {}), { type: 'tab', n: 1 });
  assert.deepEqual(keyAction('w', { tab: 'calendar' }), { type: 'calview', view: 'week' });
  assert.deepEqual(keyAction('l', { tab: 'calendar' }), { type: 'step', n: 1 });
  assert.deepEqual(keyAction('.', { tab: 'calendar' }), { type: 'today' });
  assert.equal(keyAction('x', { tab: 'tasks' }).type, 'done');
  assert.equal(keyAction('x', { tab: 'agenda' }), null);
  assert.equal(keyAction('w', { tab: 'tasks' }), null);
  assert.equal(keyAction('s', { tab: 'agenda' }).type, 'start');
  assert.equal(keyAction('1', { tab: 'tasks' }), null, 'digits stay the answers of the shell');
});

test('every command has a key that means something on some tab', () => {
  for (const [id, key, label] of COMMANDS) {
    assert.ok(label && id);
    const somewhere = ['agenda', 'calendar', 'tasks'].some((tab) => keyAction(key, { tab }));
    assert.ok(somewhere, key);
  }
  assert.equal(new Set(COMMANDS.map((c) => c[1])).size, COMMANDS.length, 'no key twice');
});
