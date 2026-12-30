// Time maths in the browser's zone, calendar ranges and event packing. No DOM, no fetch, no clock.
// tests/js/time.test.mjs runs with TZ set, to see the DST cases.
export const TABS = ['agenda', 'calendar', 'tasks'];
export const CAL_VIEWS = ['day', 'week', 'month'];
// the 12-entry fallback, the same colours in the same order as PALETTE in data/shapes.py
export const PALETTE = [
  '#4e79a7',
  '#f28e2b',
  '#59a14f',
  '#e15759',
  '#76b7b2',
  '#edc948',
  '#b07aa1',
  '#ff9da7',
  '#9c755f',
  '#bab0ac',
  '#86bcb6',
  '#d37295',
];
export const DAY = 86400;
const pad = (n) => String(n).padStart(2, '0');

// ---- time (all in the browser's zone; a date key is YYYY-MM-DD) -------------------------------
export const toS = (v) => (typeof v === 'number' ? v : v ? Date.parse(v) / 1000 : NaN);
export const dayKey = (t) => {
  const d = new Date(t * 1000);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};
const parts = (key) => key.split('-').map(Number);
/** Local midnight of a date key, in epoch seconds. */
export const dayStart = (key) => {
  const [y, m, d] = parts(key);
  return new Date(y, m - 1, d).getTime() / 1000;
};
export const addDays = (key, n) => {
  const [y, m, d] = parts(key);
  const x = new Date(y, m - 1, d + n);
  return `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`;
};
/** Seconds in that local day: 23 h or 25 h on a DST change. */
export const dayLen = (key) => dayStart(addDays(key, 1)) - dayStart(key);
export const weekday = (key) => {
  const [y, m, d] = parts(key);
  return new Date(y, m - 1, d).getDay(); // 0 = Sunday
};
export const clock = (t) => {
  const d = new Date(t * 1000);
  return pad(d.getHours()) + ':' + pad(d.getMinutes());
};
const MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
export const DOW = 'Sun Mon Tue Wed Thu Fri Sat'.split(' ');
export const dayLabel = (key) => {
  const [, m, d] = parts(key);
  return `${DOW[weekday(key)]} ${d} ${MON[m - 1]}`;
};
export const monthLabel = (key) => {
  const [y, m] = parts(key);
  return `${MON[m - 1]} ${y}`;
};

// ---- events ------------------------------------------------------------------------------------
/** {a, b, allDay, days}: all-day events are dates (end exclusive), never midnight timestamps;
 *  timed ones are epoch seconds. */
export function span(e) {
  if (e.all_day) {
    const a = String(e.start).slice(0, 10),
      b = String(e.end || e.start).slice(0, 10);
    const last = b > a ? addDays(b, -1) : a,
      days = [];
    for (let k = a, i = 0; k <= last && i < 62; k = addDays(k, 1), i++) days.push(k);
    return { a: dayStart(a), b: dayStart(last) + dayLen(last), allDay: true, days };
  }
  const a = toS(e.start),
    b = Math.max(a, toS(e.end || e.start)),
    days = [];
  const lastKey = dayKey(b > a ? b - 1 : b);
  for (let k = dayKey(a), i = 0; k <= lastKey && i < 62; k = addDays(k, 1), i++) days.push(k);
  return { a, b, allDay: false, days };
}
/** Greedy sub-row packing: items overlap-free per row. Returns the items with `row` and the number
 *  of rows. */
export function pack(items, gap = 0) {
  const sorted = [...items].sort((x, y) => x.a - y.a || y.b - x.b),
    ends = [],
    out = [];
  for (const it of sorted) {
    let r = ends.findIndex((e) => e + gap <= it.a);
    if (r < 0) {
      r = ends.length;
      ends.push(0);
    }
    ends[r] = Math.max(it.b, it.a + 1);
    out.push({ ...it, row: r });
  }
  return { items: out, rows: Math.max(1, ends.length) };
}
export const colourFor = (cal, i = 0) => (cal && cal.colour) || PALETTE[i % PALETTE.length];
export const letterFor = (cal) =>
  (
    (cal && (cal.letter || String(cal.name || cal.id || '?').trim()[0] || '?')) ||
    '?'
  ).toUpperCase();
/** Events of each date key (multi-day and all-day included), sorted all-day first then by start. */
export function eventsByDay(events, keys) {
  const m = new Map(keys.map((k) => [k, []]));
  for (const e of events) {
    const s = span(e);
    for (const k of s.days) if (m.has(k)) m.get(k).push({ ...s, e });
  }
  for (const l of m.values()) l.sort((x, y) => y.allDay - x.allDay || x.a - y.a);
  return m;
}
/** The first day of the week from the planner's settings: 0 (Sunday) to 6, else Monday. */
export const weekStartOf = (settings) => {
  const n = settings?.week_start;
  return Number.isInteger(n) && n >= 0 && n <= 6 ? n : 1;
};
export function weekDays(key, weekStart = 1) {
  const back = (weekday(key) - weekStart + 7) % 7,
    s = addDays(key, -back);
  return Array.from({ length: 7 }, (_, i) => addDays(s, i));
}
/** Six weeks covering the month of KEY (the weeks start on weekStart). */
export function monthGrid(key, weekStart = 1) {
  const first = key.slice(0, 8) + '01',
    start = weekDays(first, weekStart)[0];
  return Array.from({ length: 6 }, (_, w) =>
    Array.from({ length: 7 }, (_, i) => addDays(start, w * 7 + i)),
  );
}
export function rangeOf(view, key, weekStart = 1) {
  if (view === 'day') return { from: key, to: addDays(key, 1) };
  if (view === 'week') {
    const d = weekDays(key, weekStart);
    return { from: d[0], to: addDays(d[6], 1) };
  }
  const g = monthGrid(key, weekStart);
  return { from: g[0][0], to: addDays(g[5][6], 1) };
}
export function stepKey(view, key, dir) {
  if (view === 'day') return addDays(key, dir);
  if (view === 'week') return addDays(key, 7 * dir);
  const [y, m] = parts(key),
    x = new Date(y, m - 1 + dir, 1);
  return `${x.getFullYear()}-${pad(x.getMonth() + 1)}-01`;
}
export const rangeLabel = (view, key, weekStart = 1) => {
  if (view === 'day') return dayLabel(key);
  if (view === 'month') return monthLabel(key);
  const r = rangeOf(view, key, weekStart),
    last = addDays(r.to, -1);
  return `${dayLabel(r.from)} – ${dayLabel(last)}`;
};

// ---- stale -------------------------------------------------------------------------------------
/** The status line: "As of 14:02", or "Out of date since 13:40: ..." when the source did not
 *  answer. */
export function statusText(payload, who = 'your assistant') {
  if (!payload) return '';
  const st = payload.stale,
    stale = st && (typeof st !== 'object' || Object.keys(st).length > 0); // an empty `stale` is fresh
  const at = payload.as_of ? clock(toS(payload.as_of)) : '';
  if (!stale) return at ? `As of ${at}` : '';
  const since = st.since ? clock(toS(st.since)) : at;
  if (st.error === 'expired') return `As of ${at || since}`;
  return `Out of date since ${since}: ${who} did not answer`;
}
