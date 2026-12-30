process.env.TZ = 'Europe/Berlin';
import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as W from '../../src/orberad_planner/static/lib/writes.js';

const local = (d, t) => new Date(`${d}T${t}`).toISOString().replace('.000Z', 'Z');

test('done body carries the rev the person saw; the undo uses the new one', () => {
  assert.deepEqual(W.doneBody({ id: 't1', rev: 'r1' }, true), { done: true, rev: 'r1' });
  assert.deepEqual(W.undoBody({ undo: { done: false, rev: 'r2' } }), { done: false, rev: 'r2' });
  assert.equal(W.undoBody({ task: {} }), null);
  assert.equal(W.undoBody(null), null);
  assert.equal(W.UNDO_MS, 5000);
  assert.equal(W.doneText({ id: 't7' }, true), '☑ #t7 done');
  assert.equal(W.doneText({ id: 't7' }, false), '☐ #t7 not done');
});

test('failure texts', () => {
  const fail = (status, code, message = '', extra = {}) =>
    W.failText({ status, code, message, extra });
  assert.equal(fail(409, 'stale'), 'Changed elsewhere, reloaded');
  assert.match(fail(409, 'stale', '', { retry_after: 3 }), /in 3 s/);
  assert.match(fail(403, 'viewer'), /Not available on this device/);
  assert.match(fail(502, 'upstream'), /did not answer/);
  assert.equal(fail(400, 'bad_request', 'title: too long'), 'title: too long');
  assert.equal(fail(500, 'internal'), 'The change was not saved.');
});

test('comment check: not empty, at most 4000', () => {
  assert.equal(W.commentCheck('  ').ok, false);
  assert.equal(W.commentCheck('x'.repeat(4001)).ok, false);
  assert.deepEqual(W.commentCheck('hi <b>').body, { text: 'hi <b>' }); // escaping is not the browser's job
});

test('task body: a quick line or fields, with a dry run for the preview', () => {
  assert.equal(W.taskBody({ title: '   ' }, { magic: true }).ok, false);
  assert.deepEqual(
    W.taskBody({ title: ' Order printer toner ' }, { magic: true, dry: true }).body,
    {
      magic: 'Order printer toner',
      dry_run: true,
    },
  );
  assert.equal(W.taskBody({ title: 'x'.repeat(501) }, { magic: true }).ok, false);
  assert.equal(W.taskBody({ title: 'x'.repeat(301) }).ok, false);
  assert.deepEqual(
    W.taskBody({
      title: 'a',
      project: 'p1',
      due: '2030-03-20',
      priority: '2',
      labels: 'x, y,',
      description: '',
    }).body,
    { title: 'a', project: 'p1', due: '2030-03-20', priority: 2, labels: ['x', 'y'] },
  );
});

test('task changes: only what changed, with the rev', () => {
  const task = {
    title: 'a',
    description: '',
    project: 'p1',
    due: '2030-03-20',
    priority: 2,
    rev: 'r1',
    labels: [],
  };
  const form = {
    title: 'a',
    description: '',
    project: 'p1',
    due: '2030-03-20',
    priority: '2',
    labels: 'x',
  };
  assert.deepEqual(W.taskChanges({ ...form, labels: '' }, task), {
    ok: false,
    why: 'Nothing changed.',
  });
  assert.deepEqual(W.taskChanges(form, task).body, { changes: { labels: ['x'] }, rev: 'r1' });
  assert.deepEqual(W.taskChanges({ ...form, due: '', labels: '' }, task).body.changes, {
    due: null,
  });
  assert.equal(W.taskChanges({ ...form, title: ' ' }, task).ok, false);
});

test('preview line: title, due, priority', () => {
  assert.equal(
    W.previewLine({ title: 'Order printer toner', due: '2030-03-23T09:00:00Z', priority: 3 }),
    'Order printer toner · due 2030-03-23 09:00 · !3',
  );
  assert.equal(W.previewLine({}), '');
  assert.equal(W.previewLine(null), '');
});

const form = (more = {}) => ({
  title: ' Dentist ',
  date: '2030-03-20',
  start: '14:00',
  end: '15:30',
  end_date: '',
  all_day: false,
  cal: 'home',
  location: 'Main St',
  description: '',
  ...more,
});

test('event body: instants for times, dates with an exclusive end for all day, caps', () => {
  assert.deepEqual(W.eventBody(form(), true).body, {
    title: 'Dentist',
    all_day: false,
    start: local('2030-03-20', '14:00:00'),
    end: local('2030-03-20', '15:30:00'),
    cal: 'home',
    location: 'Main St',
    dry_run: true,
  });
  for (const bad of [
    { title: ' ' },
    { date: '' },
    { start: '25:00' },
    { end: '14:00' },
    { end: '13:00' },
    { title: 'x'.repeat(301) },
    { location: 'x'.repeat(301) },
  ])
    assert.equal(W.eventBody(form(bad)).ok, false, JSON.stringify(bad).slice(0, 40));
  const whole = W.eventBody(form({ all_day: true, start: '', end: '' })).body;
  assert.deepEqual([whole.start, whole.end], ['2030-03-20', '2030-03-21']);
  assert.equal(W.eventBody(form({ all_day: true, end_date: '2030-03-22' })).body.end, '2030-03-23');
  assert.equal(W.eventBody(form({ all_day: true, end_date: '2030-03-01' })).ok, false);
});

test('multi-day timed events: a separate last day', () => {
  const f = form({ start: '09:00', end: '17:00', end_date: '2030-03-22' });
  assert.equal(W.eventBody(f).body.end, local('2030-03-22', '17:00:00'));
  assert.equal(
    W.eventBody({ ...f, end_date: '2030-03-19' }).ok,
    false,
    'the last day before the first',
  );
  assert.equal(W.eventBody({ ...f, end_date: '2030-03-20', end: '08:00' }).ok, false);
  assert.equal(W.eventBody({ ...f, end_date: '2030-03-21', end: '08:00' }).ok, true);
});

test('slots and the defaults of a new event', () => {
  assert.deepEqual(W.slotAt(9 * 60 + 10), { start: '09:00', end: '10:00' });
  assert.deepEqual(W.slotAt(9 * 60 + 40), { start: '09:30', end: '10:30' });
  assert.deepEqual(W.slotAt(23 * 60 + 40), { start: '23:30', end: '23:59' });
  assert.deepEqual(W.slotAt(-5), { start: '00:00', end: '01:00' });
  const slot = W.eventDefaults('2030-03-20', 0, { start: '14:30', end: '15:30' });
  assert.deepEqual([slot.date, slot.start, slot.end], ['2030-03-20', '14:30', '15:30']);
  assert.notEqual(
    W.eventDefaults('2030-03-20', 0, { start: '15:30', end: '14:30' }).start,
    '15:30',
  );
  const noon = Date.UTC(2030, 2, 18, 11) / 1000; // 12:00 here
  assert.deepEqual(
    [W.eventDefaults(null, noon).date, W.eventDefaults(null, noon).start],
    ['2030-03-18', '13:00'],
  );
});

const ev = {
  id: 'ev-24',
  title: 'Server tune-up',
  start: local('2030-03-20', '13:30:00'),
  end: local('2030-03-20', '14:15:00'),
  all_day: false,
  location: 'Back yard',
  description: 'pump the tyres',
  rev: 'rv5',
};
const edit = (more = {}) => ({
  title: 'Server tune-up',
  date: '2030-03-20',
  start: '13:30',
  end: '14:15',
  end_date: '',
  all_day: false,
  location: 'Back yard',
  description: 'pump the tyres',
  ...more,
});

test('event edit: only what changed, with the rev the person saw', () => {
  assert.deepEqual(W.eventEditBody(edit(), ev), { ok: false, why: 'Nothing changed.' });
  assert.deepEqual(W.eventEditBody(edit({ title: ' New ' }), ev).body, {
    changes: { title: 'New' },
    rev: 'rv5',
  });
  assert.deepEqual(W.eventEditBody(edit({ date: '2030-03-21' }), ev).body.changes, {
    start: local('2030-03-21', '13:30:00'),
    end: local('2030-03-21', '14:15:00'),
    all_day: false,
  });
  assert.deepEqual(W.eventEditBody(edit({ location: '', description: 'new' }), ev).body.changes, {
    location: '',
    description: 'new',
  });
  assert.equal(W.eventEditBody(edit({ end: '09:00' }), ev).ok, false);
  assert.equal(W.eventEditBody(edit(), ev, { scope: 'all' }).ok, false);
  assert.equal(W.eventEditBody(edit({ title: 'x' }), ev, { scope: 'all' }).body.scope, 'all');
  const whole = { ...ev, all_day: true, start: '2030-03-20', end: '2030-03-21' };
  assert.deepEqual(W.eventEditBody(edit({ all_day: true }), whole), {
    ok: false,
    why: 'Nothing changed.',
  });
  assert.deepEqual(
    W.eventEditBody(edit({ all_day: true, end_date: '2030-03-22' }), whole).body.changes,
    {
      start: '2030-03-20',
      end: '2030-03-23',
      all_day: true,
    },
  );
  assert.equal(W.eventEditBody(edit({ all_day: true }), ev).body.changes.all_day, true);
});

test('move, delete, editable, the reverse of an edit and the words of the scope question', () => {
  assert.deepEqual(W.moveBody(ev, { start: 'S', end: 'E' }), {
    changes: { start: 'S', end: 'E' },
    rev: 'rv5',
  });
  assert.equal(W.moveBody(ev, { start: 'S', end: 'E' }, { scope: 'one' }).scope, 'one');
  assert.deepEqual(W.deleteBody(ev, { scope: 'all' }), { scope: 'all', rev: 'rv5', confirm: true });
  assert.equal(W.editable(ev, { readonly: false }), true);
  assert.equal(
    W.editable({ ...ev, recurring: true }, null),
    true,
    'a repeating event asks this-or-all',
  );
  assert.equal(W.editable(ev, { readonly: true }), false);
  assert.deepEqual(
    W.editUndo({ event: { id: 'e1' }, undo: { changes: { title: 'a' }, scope: 'one', rev: 'r2' } }),
    {
      id: 'e1',
      body: { changes: { title: 'a' }, scope: 'one', rev: 'r2' },
    },
  );
  assert.equal(W.editUndo({ event: { id: 'e1' } }), null);
  assert.equal(W.scopeTitle('move'), 'Move a repeating event');
  assert.match(W.scopeText('delete', 'Standup'), /Delete only this one, or the whole series\?/);
  assert.match(W.scopeText('save', 'Standup'), /Save changes to only this one/);
});
