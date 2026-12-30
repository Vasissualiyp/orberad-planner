process.env.TZ = 'Europe/Berlin';
import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as M from '../../src/orberad_planner/static/cal/movelogic.js';

const local = (d, t) => new Date(`${d}T${t}`).toISOString().replace('.000Z', 'Z');
const timed = {
  start: local('2030-03-18', '15:00:00'),
  end: local('2030-03-18', '16:30:00'),
  all_day: false,
};

test('minuteAt: the pointer height in a column on the 15-minute grid, clamped', () => {
  assert.equal(M.minuteAt(100, 100, 1440), 0);
  assert.equal(M.minuteAt(700, 100, 1440), 600);
  assert.equal(M.minuteAt(707, 100, 1440), 600, 'down to the grid');
  assert.equal(M.minuteAt(723, 100, 1440), 615);
  assert.equal(M.minuteAt(-50, 100, 1440), 0);
  assert.equal(M.minuteAt(9999, 100, 1440), 1425);
  assert.equal(M.endMinuteAt(9999, 100, 1440), 1440, 'an end may be midnight');
  assert.equal(M.endMinuteAt(708, 100, 1440), 615, 'the nearest line');
});

test('movedTo: a timed event keeps its length and lands at the dropped minute', () => {
  assert.deepEqual(M.movedTo(timed, '2030-03-20', 9 * 60), {
    start: local('2030-03-20', '09:00:00'),
    end: local('2030-03-20', '10:30:00'),
    all_day: false,
  });
  const same = M.movedTo(timed, '2030-03-22', null);
  assert.equal(same.start, local('2030-03-22', '15:00:00'), 'a month cell keeps the time of day');
});

test('movedTo: an all-day event keeps its number of days (end exclusive)', () => {
  const e = { all_day: true, start: '2030-03-21', end: '2030-03-23' };
  const moved = { start: '2030-03-25', end: '2030-03-27', all_day: true };
  assert.deepEqual(M.movedTo(e, '2030-03-25'), moved);
  assert.deepEqual(M.movedTo(e, '2030-03-25', 600), moved, 'a minute does not matter');
});

test('resizedTo: the start stays, at least 15 minutes, up to midnight', () => {
  assert.equal(M.resizedTo(timed, '2030-03-18', 18 * 60).end, local('2030-03-18', '18:00:00'));
  assert.equal(M.resizedTo(timed, '2030-03-18', 8 * 60).end, local('2030-03-18', '15:15:00'));
  assert.equal(M.resizedTo(timed, '2030-03-18', 1440).end, local('2030-03-19', '00:00:00'));
  assert.equal(M.resizedTo(timed, '2030-03-18', 1080).start, timed.start);
});

test('same slot, same end and the label', () => {
  assert.equal(M.sameSlot(timed, { start: timed.start }), true);
  assert.equal(M.sameSlot(timed, M.movedTo(timed, '2030-03-19', 900)), false);
  assert.equal(M.sameEnd(timed, { end: timed.end }), true);
  assert.equal(M.label(M.movedTo(timed, '2030-03-20', 9 * 60)), 'Wed 20 Mar 09:00–10:30');
  assert.equal(M.label({ all_day: true, start: '2030-03-21' }), 'Thu 21 Mar');
});
