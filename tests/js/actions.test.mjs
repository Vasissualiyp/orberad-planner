import assert from 'node:assert/strict';
import { test } from 'node:test';

import { offerUndo } from '../../src/orberad_planner/static/page/actions.js';
import { chipText } from '../../src/orberad_planner/static/agent/chips.js';

function fakeCtx() {
  const seen = { pushed: [], toasts: [] };
  const undo = {
    push: (entry) => {
      seen.pushed.push(entry);
      return () => entry.run();
    },
  };
  const ctx = {
    sdk: { services: { get: (name) => (name === 'core.undo' ? undo : null) } },
    toast: (text, opts) => seen.toasts.push({ text, opts }),
  };
  return { ctx, seen };
}

test('the shell keeps a text label for an undo, the toast may show a node', async () => {
  const { ctx, seen } = fakeCtx();
  const node = { nodeType: 1 };
  let runs = 0;
  offerUndo(ctx, 'Added t101 to demo-project', () => runs++, node);
  assert.equal(seen.pushed[0].label, 'Added t101 to demo-project');
  assert.equal(seen.toasts[0].text, node);
  await seen.toasts[0].opts.action.run();
  await seen.pushed[0].run();
  assert.equal(runs, 1); // once, however asked
  offerUndo(ctx, 'Saved #t101', () => {});
  assert.equal(seen.toasts[1].text, 'Saved #t101');
});

test('a chip says gone only when the source said so', () => {
  assert.equal(chipText({ kind: 'task', id: 't101', title: 'Write it' }), '☐ Write it');
  assert.equal(chipText({ kind: 'task', id: 't101', title: '', state: 'gone' }), '☐ #t101 (gone)');
  assert.equal(chipText({ kind: 'event', id: 'e02', title: '', state: 'unknown' }), '▭ #e02');
});
