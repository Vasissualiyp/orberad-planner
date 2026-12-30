import assert from 'node:assert/strict';
import { test } from 'node:test';

import { parseRef } from '../../src/orberad_planner/static/lib/api.js';
import { token } from '../../src/orberad_planner/static/lib/tokens.js';

test('the token of an item and the reference on a card', () => {
  assert.equal(token('task', 't101'), '@task:t101');
  assert.deepEqual(parseRef('task/bridge/t101'), { kind: 'task', id: 't101' });
  assert.deepEqual(parseRef('event/bridge/e02'), { kind: 'event', id: 'e02' });
  assert.equal(parseRef('doc/bridge/1'), null);
  assert.equal(parseRef('task/bridge/a b'), null);
  assert.equal(parseRef(undefined), null);
});
