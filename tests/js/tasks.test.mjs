process.env.TZ = 'Europe/Berlin';
import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as S from '../../src/orberad_planner/static/lib/tasks.js';

const at = (iso) => Date.parse(iso) / 1000;
const now = at('2030-03-18T14:02:00+01:00');
const task = (id, more = {}) => ({
  id,
  title: id,
  done: false,
  due: null,
  priority: 0,
  project: 'p1',
  labels: [],
  ...more,
});

test('due text: times, days and dates without a time', () => {
  const due = (value) => S.dueText({ due: value }, now);
  assert.equal(due('2030-03-18T17:00:00+01:00'), 'today 17:00');
  assert.equal(due('2030-03-19T09:30:00+01:00'), 'tomorrow 09:30');
  assert.equal(due('2030-03-15T09:30:00+01:00'), 'overdue 3d');
  assert.equal(due('2030-03-18T09:30:00+01:00'), 'overdue 09:30');
  assert.equal(due('2030-03-18'), 'today', 'a date is due at the end of its day');
  assert.equal(due('2030-03-15'), 'overdue 3d');
  assert.equal(due('2030-03-25'), '25 Mar');
  assert.equal(due(null), '');
  assert.equal(S.priorityText(3), '!3');
  assert.equal(S.priorityText(5), '!!');
  assert.equal(S.priorityText(0), '');
});

test('filters that apply before the server answers', () => {
  const rows = [
    task('t1', { title: 'Write notes', labels: ['l1'], due: '2030-03-18T17:00:00+01:00' }),
    task('t2', { title: 'Parking', project: 'p2' }),
    task('t3', { done: true }),
    task('t4', { due: '2030-03-10' }),
  ];
  const ids = (f) => S.filterTasks(rows, f, now).map((t) => t.id);
  assert.deepEqual(ids({}), ['t1', 't2', 't4']);
  assert.equal(ids({ done: true }).length, 4);
  assert.deepEqual(ids({ q: 'parking' }), ['t2']);
  assert.deepEqual(ids({ project: 'p2' }), ['t2']);
  assert.deepEqual(ids({ label: 'l1' }), ['t1']);
  assert.deepEqual(ids({ due: 'today' }), ['t1']);
  assert.deepEqual(ids({ due: 'none' }), ['t2']);
  assert.deepEqual(ids({ due: 'overdue' }), ['t4']);
  assert.deepEqual(ids({ due: '7d' }), ['t1']);
});

test('order: due, then priority, then last update; groups follow their first due task', () => {
  const rows = [
    task('none', { priority: 1 }),
    task('high', { priority: 5 }),
    task('soon', { due: '2030-03-19', project: 'p2' }),
    task('late', { due: '2030-03-01' }),
    task('newer', { updated: '2030-03-02' }),
    task('older', { updated: '2030-03-01' }),
  ];
  assert.deepEqual(
    S.sortTasks(rows).map((t) => t.id),
    ['late', 'soon', 'high', 'none', 'newer', 'older'],
  );
  const groups = S.groupByProject(rows, [{ id: 'p2', title: 'Demo', colour: '#000000' }]);
  assert.deepEqual(
    groups.map((g) => [g.id, g.title]),
    [
      ['p1', 'Project p1'],
      ['p2', 'Demo'],
    ],
  );
  assert.equal(S.groupByProject([task('x', { project: null })])[0].title, 'No project');
});
