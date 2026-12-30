import assert from 'node:assert/strict';
import test from 'node:test';
import * as L from '../../src/orberad_planner/static/graph/layerlogic.js';

const NOW = Date.parse('2030-03-18T14:00:00Z');
const H = 3600e3;
const D = 86400e3;
const iso = (t) => new Date(t).toISOString();
const ev = (id, start, end, extra = {}) => ({
  kind: 'event',
  id,
  when: iso(NOW + start),
  end: iso(NOW + end),
  state: 'ok',
  ...extra,
});
const tk = (id, due, extra = {}) => ({
  kind: 'task',
  id,
  when: due == null ? null : iso(NOW + due),
  state: due != null && due < 0 ? 'overdue' : 'ok',
  ...extra,
});
const dc = (id, extra = {}) => ({ kind: 'doc', id, when: iso(NOW - 9 * D), state: 'ok', ...extra });
const GLYPHS = new Map([
  ['event', '▭'],
  ['task', '☐'],
  ['doc', '▤'],
]);
const LABELS = new Map([
  ['event', 'Event'],
  ['task', 'Task'],
  ['doc', 'Doc'],
]);

test('the order with a frozen now', () => {
  const rows = [
    ev('later', 20 * D, 21 * D),
    dc(1),
    tk(2, null),
    tk(3, 2 * D),
    tk(4, -2 * D),
    tk(5, -5 * D),
    ev('soon', 2 * H, 3 * H),
    ev('now', -H, H),
    tk(6, -D, { state: 'done' }),
    ev('old', -3 * D, -2 * D, { state: 'past' }),
  ];
  assert.deepEqual(
    L.order(rows, NOW).map((r) => r.kind[0] + r.id),
    ['enow', 'esoon', 't5', 't4', 't3', 'd1', 't2', 'elater', 't6', 'eold'],
  );
});
test('rows that rank alike keep the order they came in', () => {
  assert.deepEqual(
    L.order([dc(2), dc(3), dc(1)], NOW).map((r) => r.id),
    [2, 3, 1],
  );
});
test('lod steps and the k ladder', () => {
  assert.equal(L.lodOf(1), 'full');
  assert.equal(L.lodOf(0.8), 'full');
  assert.equal(L.lodOf(0.79), 'glyph');
  assert.equal(L.lodOf(0.45), 'glyph');
  assert.equal(L.lodOf(0.44), 'badge');
  assert.equal(L.kStep(1), 1);
  assert.equal(L.kStep(1.02), 1);
  assert.notEqual(L.kStep(1.3), 1);
  assert.equal(L.kStep(1.3), L.kStep(1.31));
  assert.ok(L.kStep(0) > 0 && L.kStep(1e9) <= 8);
});
test('done, past and gone rows are folded away', () => {
  for (const state of ['done', 'past', 'gone']) assert.ok(!L.isLive({ state }));
  for (const state of ['ok', 'overdue', 'unknown']) assert.ok(L.isLive({ state }));
});

test('arc: no two pills overlap and all lie outside the rim, below the label', () => {
  const W = [60, 118, 22, 90, 50, 118, 70];
  for (const r of [30, 60, 120, 250, 400])
    for (const k of [0.5, 0.8, 1, 1.5, 2, 3])
      for (let n = 1; n <= 7; n++) {
        const ws = W.slice(0, n);
        const p = L.arc(r, k, ws);
        assert.equal(p.length, n);
        p.forEach((a, i) => {
          assert.ok(a.y > 0, `below the centre r${r} k${k} n${n}`);
          assert.ok(a.y - L.PILL_H / k / 2 > -(r + 6), 'below the label');
          assert.ok(Math.hypot(a.x, a.y) >= r, 'outside the rim');
          for (let j = 0; j < i; j++) {
            const b = p[j];
            const dx = Math.abs(a.x - b.x) - (ws[i] + ws[j]) / 2 / k;
            const dy = Math.abs(a.y - b.y) - L.PILL_H / k;
            assert.ok(dx >= 0 || dy >= 0, `overlap ${i}/${j} r${r} k${k} n${n}`);
          }
        });
      }
});
test('arc: equal pills mirror about the vertical axis; the first sits straight down', () => {
  const p = L.arc(100, 1, [60, 60, 60, 60, 60]);
  assert.equal(p[0].x, 0);
  assert.ok(Math.abs(p[1].x + p[2].x) < 1e-6 && Math.abs(p[1].y - p[2].y) < 1e-6);
  assert.ok(Math.abs(p[3].x + p[4].x) < 1e-6);
  assert.ok(p[1].x > 0 && p[3].x > p[1].x);
});
test('arc: the gap to the rim is the same on the screen at every zoom', () => {
  for (const k of [0.5, 1, 2]) {
    const p = L.arc(100, k, [60]);
    assert.ok(Math.abs(p[0].y - (100 + (10 + L.PILL_H / 2) / k)) < 1e-9);
  }
});

const opts = (extra) => ({ glyphs: GLYPHS, now: NOW, ...extra });
test('pills: at most the cap, then +N', () => {
  const rows = Array.from({ length: 10 }, (_, i) => tk(10 + i, i * H));
  const p = L.pills(rows, opts());
  assert.equal(p.pills.filter((x) => x.type === 'item').length, L.CAP);
  assert.equal(p.more, 4);
  assert.equal(p.pills.at(-1).text, '+4');
  assert.equal(p.total, 10);
  assert.equal(L.pills(rows.slice(0, 2), opts()).more, 0);
  const small = L.pills(rows.slice(0, 5), opts({ cap: L.CAP_PROJECT }));
  assert.equal(small.pills.length, 4);
  assert.equal(small.more, 2);
});
test('pills: glyph only and the aggregate badge', () => {
  const rows = [ev('a', H, 2 * H), ev('b', H, 2 * H), tk(1, -H), tk(2, H), dc(3)];
  const g = L.pills(rows.slice(0, 3), opts({ lod: 'glyph' }));
  assert.ok(g.pills.every((x) => x.w === 22 && x.text.length === 1));
  const b = L.pills(rows, opts({ lod: 'badge' }));
  assert.equal(b.pills.length, 1);
  assert.equal(b.pills[0].text, '▭2 ☐2 ▤1');
  assert.equal(b.pills[0].od, true);
  assert.equal(L.pills([], opts({ lod: 'badge' })).pills.length, 0);
});
test('label text is clipped at 18 characters', () => {
  const title = 'A very long report title indeed';
  assert.equal(L.pillText({ title }, '☐', 'full'), '☐ A very long repor…');
  assert.equal(L.pillText({ title: 'x' }, '▤', 'glyph'), '▤');
});

test('tooltip text: title, when, group', () => {
  const now = Date.parse('2030-03-18T14:00:00');
  const task = {
    kind: 'task',
    id: 4,
    title: 'Release notes',
    when: '2030-03-18T17:00:00',
    state: 'ok',
  };
  assert.equal(
    L.tipText(task, '☐', 'demo-project', now),
    'Release notes\ndue today 17:00\nin demo-project',
  );
  const event = {
    kind: 'event',
    id: 'x',
    title: 'Planning',
    when: '2030-03-21T11:00:00',
    end: '2030-03-21T12:00:00',
  };
  assert.equal(L.tipText(event, '▭', 'docs', now), 'Planning\nThu 21 11:00–12:00\nin docs');
  assert.equal(
    L.tipText({ kind: 'doc', id: 8, title: 'Lease', sub: 'Example Labs' }, '▤', '', now),
    'Lease\nExample Labs',
  );
  assert.equal(
    L.whenText({ kind: 'task', when: '2030-03-15', state: 'overdue' }, now),
    'overdue 3d',
  );
  assert.equal(L.whenText({ kind: 'task', when: '2030-03-18', state: 'ok' }, now), 'due today');
});
test('tokens and counts', () => {
  assert.equal(L.tokenOf({ kind: 'event', id: 's-standup' }), '@event:s-standup');
  const rows = [ev('a', H, H), ev('b', H, H), tk(1, H), dc(2)];
  assert.equal(L.countsLine(rows, LABELS), '2 events · 1 task · 1 doc');
  assert.equal(L.countsLine([], LABELS), 'no items');
});
