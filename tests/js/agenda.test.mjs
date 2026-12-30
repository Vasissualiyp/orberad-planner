process.env.TZ = 'Europe/Berlin';
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { buildAgenda } from '../../src/orberad_planner/static/lib/agenda.js';
import { dayStart } from '../../src/orberad_planner/static/lib/time.js';

const now = Date.parse('2030-03-18T10:00:00+01:00') / 1000;
const events = [
  { id: 'late', cal: 'work', start: '2030-03-19T23:30:00+01:00', end: '2030-03-20T00:30:00+01:00' },
  { id: 'conf', cal: 'work', all_day: true, start: '2030-03-19', end: '2030-03-21' },
  { id: 'soon', cal: 'home', start: '2030-03-18T11:00:00+01:00', end: '2030-03-18T12:00:00+01:00' },
  {
    id: 'early',
    cal: 'work',
    start: '2030-03-18T08:00:00+01:00',
    end: '2030-03-18T09:00:00+01:00',
  },
];
const due = [{ id: 't1', title: 'x', due: '2030-03-18T17:00:00+01:00', done: false }];
const build = (more = {}) =>
  buildAgenda({
    events,
    due,
    from: dayStart('2030-03-18'),
    to: dayStart('2030-03-23'),
    now,
    ...more,
  });
const ids = (day) => day.items.map((i) => i.event?.id || i.task?.id || i.type);

test('days in order, all-day first, the now line between, empty days left out', () => {
  const days = build();
  assert.deepEqual(
    days.map((d) => d.day),
    ['2030-03-18', '2030-03-19', '2030-03-20'],
  );
  assert.equal(days[0].label, 'Today, Mon 18 Mar');
  assert.deepEqual(ids(days[0]), ['early', 'now', 'soon', 't1']);
  assert.deepEqual(ids(days[1]), ['conf', 'late']);
  assert.deepEqual(ids(days[2]), ['conf', 'late'], 'across midnight and over two days');
});

test('a hidden calendar stays out; today is there with nothing in it', () => {
  assert.deepEqual(ids(build({ hidden: ['work'] })[0]), ['now', 'soon', 't1']);
  assert.deepEqual(build({ events: [], due: [] }).map(ids), [['now']]);
});
