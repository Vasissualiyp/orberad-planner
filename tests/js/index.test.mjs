import assert from 'node:assert/strict';
import { test } from 'node:test';

import { register } from '../../src/orberad_planner/static/index.js';

/** An sdk that only records what is added to it. */
function sdk() {
  const added = [];
  return {
    added,
    points: {
      define: (name) => added.push([name]),
      contribute: (name, item) => added.push([name, item]),
    },
  };
}

test('the browser entry adds the page, the keys, the kinds and the parts of agents', () => {
  const seen = sdk();
  register(seen);
  const of = (name) => seen.added.filter(([n, item]) => n === name && item).map(([, item]) => item);
  assert.deepEqual(
    of('core.pages').map((p) => [p.id, p.route, p.key]),
    [['planner', '/app/x/planner', 'g p']],
  );
  assert.deepEqual(
    of('planner.item_kinds').map((k) => k.kind),
    ['task', 'event'],
  );
  assert.deepEqual(
    of('core.drag_kinds').map((k) => k.token),
    ['@task:', '@event:'],
  );
  assert.deepEqual(
    of('core.drop_targets').map((t) => t.zone),
    ['[data-ref]', '[data-group], [data-project]'],
  );
  assert.deepEqual(
    of('core.chat_slots').map((s) => s.place),
    ['header', 'composer-action'],
  );
  assert.ok(of('core.commands').length >= 17);
  assert.ok(of('core.commands').every((c) => c.scope === 'page:planner'));
  const [page] = of('core.pages');
  assert.equal(page.gate({ role: 'viewer' }), false);
  const [badge] = of('core.badges');
  assert.equal(badge.render({ refs: { planner: 'task/bridge/t101' } }).text, 't101');
  assert.equal(badge.render({ refs: {} }), null);
});
