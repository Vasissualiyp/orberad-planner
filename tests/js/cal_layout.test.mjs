process.env.TZ = 'Europe/Berlin';
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { layoutDay } from '../../src/orberad_planner/static/cal/layout.js';
import { eventsByDay } from '../../src/orberad_planner/static/lib/time.js';

const at = (d, t) => `${d}T${t}+01:00`;
const lay = (events, day = '2030-03-18') => layoutDay(eventsByDay(events, [day]).get(day), day);

test('a column: top and height are parts of the day, overlaps share the width', () => {
  const [a, b] = lay([
    { id: 'a', start: at('2030-03-18', '06:00:00'), end: at('2030-03-18', '12:00:00') },
    { id: 'b', start: at('2030-03-18', '09:00:00'), end: at('2030-03-18', '10:00:00') },
  ]);
  assert.deepEqual([a.top, a.height, a.left, a.width], [0.25, 0.25, 0, 0.5]);
  assert.deepEqual([b.left, b.width], [0.5, 0.5]);
});

test('across midnight: the first part has no resize edge, the last one has', () => {
  const late = { start: at('2030-03-18', '23:00:00'), end: at('2030-03-19', '01:00:00') };
  assert.equal(lay([late])[0].ends, false);
  const [rest] = lay([late], '2030-03-19');
  assert.deepEqual([rest.top, rest.ends], [0, true]);
});

test('a very short event can still be hit', () => {
  const [s] = lay([{ start: at('2030-03-18', '10:00:00'), end: at('2030-03-18', '10:05:00') }]);
  assert.ok(s.height >= 0.02);
});

test('only events that overlap share the width', () => {
  const ev = (id, a, b) => ({ id, start: at('2030-03-18', a), end: at('2030-03-18', b) });
  const out = lay([
    ev('alone', '09:00:00', '09:30:00'),
    ev('a', '11:00:00', '12:00:00'),
    ev('b', '11:30:00', '12:30:00'),
    ev('after', '12:30:00', '13:00:00'),
  ]);
  assert.deepEqual(
    out.map((s) => s.width),
    [1, 0.5, 0.5, 1],
  );
});
