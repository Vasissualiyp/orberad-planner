process.env.TZ = 'America/New_York'; // the DST cases depend on it; set before any Date maths
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as T from '../../src/orberad_planner/static/lib/time.js';

const at = (iso) => Date.parse(iso) / 1000;

test('day maths: DST days are 23 and 25 hours long, keys step across month ends', () => {
  assert.equal(T.dayLen('2030-03-10') / 3600, 23);
  assert.equal(T.dayLen('2030-11-03') / 3600, 25);
  assert.equal(T.dayLen('2030-12-05') / 3600, 24);
  assert.equal(T.addDays('2030-12-31', 1), '2031-01-01');
  assert.equal(T.addDays('2030-03-01', -1), '2030-02-28');
  assert.equal(T.dayKey(T.dayStart('2030-03-10') + 1), '2030-03-10');
  assert.equal(T.weekday('2030-03-18'), 1);
});

test('all-day events are dates (end exclusive); timed ones touch every day they cross', () => {
  const one = T.span({ all_day: true, start: '2030-03-18', end: '2030-03-19' });
  assert.deepEqual(one.days, ['2030-03-18']);
  assert.equal(one.allDay, true);
  assert.equal(one.b - one.a, 86400);
  const many = T.span({ all_day: true, start: '2030-03-21', end: '2030-03-24' });
  assert.deepEqual(many.days, ['2030-03-21', '2030-03-22', '2030-03-23']);
  const night = T.span({ start: '2030-03-22T22:00:00-04:00', end: '2030-03-23T02:00:00-04:00' });
  assert.deepEqual(night.days, ['2030-03-22', '2030-03-23']);
  const midnight = T.span({ start: '2030-03-22T10:00:00-04:00', end: '2030-03-23T00:00:00-04:00' });
  assert.deepEqual(midnight.days, ['2030-03-22'], 'ending at midnight does not touch the next day');
});

test('pack: overlapping events stack, touching ones share a row', () => {
  const r = T.pack([
    { a: 0, b: 10 },
    { a: 5, b: 15 },
    { a: 10, b: 20 },
    { a: 12, b: 30 },
  ]);
  assert.equal(r.rows, 3);
  assert.deepEqual(
    r.items.map((i) => i.row),
    [0, 1, 0, 2],
  );
  assert.equal(T.pack([]).rows, 1);
});

test('events by day, week days and the month grid', () => {
  const keys = T.weekDays('2030-03-23', 1);
  assert.deepEqual([keys[0], keys[6]], ['2030-03-18', '2030-03-24']);
  assert.equal(T.weekDays('2030-03-23', 0)[0], '2030-03-17');
  const events = [
    { id: 'timed', start: '2030-03-18T10:00:00-04:00', end: '2030-03-18T11:00:00-04:00' },
    { id: 'whole', all_day: true, start: '2030-03-18', end: '2030-03-19' },
  ];
  const by = T.eventsByDay(events, keys);
  assert.deepEqual(
    by.get('2030-03-18').map((s) => s.e.id),
    ['whole', 'timed'],
    'all-day first',
  );
  assert.equal(by.get('2030-03-19').length, 0);
  const grid = T.monthGrid('2030-03-15', 1);
  assert.equal(grid.length, 6);
  assert.equal(grid[0][0], '2030-02-25');
  assert.equal(grid[5][6], '2030-04-07');
});

test('range, step and label of each calendar view', () => {
  assert.deepEqual(T.CAL_VIEWS, ['day', 'week', 'month']);
  assert.deepEqual(T.rangeOf('day', '2030-03-20'), { from: '2030-03-20', to: '2030-03-21' });
  assert.deepEqual(T.rangeOf('week', '2030-03-20'), { from: '2030-03-18', to: '2030-03-25' });
  assert.deepEqual(T.rangeOf('month', '2030-03-20'), { from: '2030-02-25', to: '2030-04-08' });
  assert.equal(T.stepKey('week', '2030-03-20', 1), '2030-03-27');
  assert.equal(T.stepKey('month', '2030-12-31', 1), '2031-01-01');
  assert.equal(T.stepKey('month', '2031-01-15', -1), '2030-12-01');
  assert.equal(T.rangeLabel('month', '2030-03-20'), 'Mar 2030');
  assert.equal(T.rangeLabel('week', '2030-03-20'), 'Mon 18 Mar – Sun 24 Mar');
  assert.equal(T.rangeLabel('day', '2030-03-20'), 'Wed 20 Mar');
});

test('status line: an empty stale object is fresh, a filled one says since when', () => {
  const asOf = '2030-03-18T14:02:00Z'; // 10:02 here
  assert.equal(T.statusText({ as_of: asOf, stale: {} }), 'As of 10:02');
  assert.equal(T.statusText({ as_of: asOf }), 'As of 10:02');
  assert.equal(
    T.statusText({ as_of: asOf, stale: { since: at(asOf) - 1320, error: 'upstream' } }),
    'Out of date since 09:40: your assistant did not answer',
  );
  assert.equal(T.statusText({ as_of: asOf, stale: { error: 'expired' } }), 'As of 10:02');
  assert.equal(T.statusText(null), '');
});

test('the fallback palette is the one of the server', () => {
  const shapes = readFileSync(
    new URL('../../src/orberad_planner/data/shapes.py', import.meta.url),
    'utf8',
  );
  const block = shapes.slice(shapes.indexOf('PALETTE'));
  const server = block.slice(0, block.indexOf(')\n')).match(/#[0-9a-f]{6}/g);
  assert.deepEqual(T.PALETTE, server);
  assert.equal(T.colourFor({}, 1), T.PALETTE[1]);
  assert.equal(T.colourFor({ colour: '#ffffff' }, 1), '#ffffff');
  assert.equal(T.letterFor({ name: 'work' }), 'W');
});

test('the week starts on the day the setting names (0 is Sunday), else on Monday', () => {
  assert.equal(T.weekStartOf({ week_start: 0 }), 0);
  assert.equal(T.weekStartOf({ week_start: 6 }), 6);
  assert.equal(T.weekStartOf({ week_start: 1 }), 1);
  for (const odd of [undefined, null, 'sunday', 7, -1, 1.5])
    assert.equal(T.weekStartOf({ week_start: odd }), 1);
  assert.equal(T.weekStartOf(undefined), 1);
  assert.equal(T.weekDays('2030-03-20', T.weekStartOf({ week_start: 0 }))[0], '2030-03-17');
});
