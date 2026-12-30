// Pinned items on the graph, the pure part: ordering, zoom steps, pill layout around a circle,
// tooltips and counts. No DOM, no state, no clock.

export const PILL_H = 18;
export const GAP = 6;
export const CAP = 6; // pills of a group
export const CAP_PROJECT = 3;
export const GLOBAL_CAP = 240; // more pills than this in one graph: one badge each
const DAY = 86400e3;

const ms = (v) => {
  if (typeof v === 'string' && /^\d{4}-\d\d-\d\d$/.test(v)) {
    const [y, m, d] = v.split('-').map(Number);
    return new Date(y, m - 1, d).getTime(); // a date is a day here, not an instant in UTC
  }
  const t = typeof v === 'number' ? v : Date.parse(v);
  return Number.isFinite(t) ? t : null;
};

/** Is the row drawn and listed as current? Done, past and gone rows are folded away. */
export const isLive = (r) => !['done', 'past', 'gone'].includes(r.state);

/** The sort key of one row: happening now, upcoming events (7 days), overdue tasks, tasks due in
 *  7 days, other kinds, other tasks, later events, done and past last. */
export function rank(r, now) {
  const s = ms(r.when);
  const e = ms(r.end);
  if (!isLive(r)) return [8, 0];
  if (r.kind === 'event') {
    if (s == null) return [7, 0];
    if (s <= now && now <= (e == null ? s : e)) return [1, s];
    return now < s && s <= now + 7 * DAY ? [2, s] : [7, s];
  }
  if (r.kind === 'task') {
    if (r.state === 'overdue') return [3, s ?? 0];
    return s != null && s <= now + 7 * DAY ? [4, s] : [6, 0];
  }
  return [5, 0];
}
/** Ordered by rank; rows that rank alike keep the order they came in (newest pin first). */
export function order(rows, now) {
  const keyed = rows.map((r, i) => [rank(r, now), i, r]);
  keyed.sort((x, y) => x[0][0] - y[0][0] || x[0][1] - y[0][1] || x[1] - y[1]);
  return keyed.map((x) => x[2]);
}

/** Zoom steps: `full` glyph and label (k >= 0.8), `glyph`, `badge` (one per group, k < 0.45). */
export const lodOf = (k) => (k >= 0.8 ? 'full' : k >= 0.45 ? 'glyph' : 'badge');
/** k snapped to a 15 % ladder: the layout (a pill's size is 1/k) is worked out again only when
 *  the step changes. */
export const kStep = (k) => {
  const x = Math.min(7, Math.max(0.05, Number(k) || 1));
  return +(1.15 ** Math.round(Math.log(x) / Math.log(1.15))).toFixed(4);
};

const clip = (s, n) => {
  const text = String(s || '')
    .replace(/\s+/g, ' ')
    .trim();
  return text.length > n ? text.slice(0, n - 1) + '…' : text;
};
export const textW = (n) => Math.ceil(8 + 6 * n);
/** The visible text of an item's pill: its glyph, then the title at the full zoom step. */
export const pillText = (r, glyph, lod) =>
  lod === 'full' ? `${glyph} ${clip(r.title, 18) || '…'}` : glyph;

/** The pills of one group or project: `{pills, more, total}`. At most `cap` items, then `+N`; one
 *  aggregate badge at the far zoom step. `rows` are the live rows of the kinds that are shown,
 *  `glyphs` is a Map kind -> glyph in the order the badge counts them. */
export function pills(rows, { glyphs, lod = 'full', cap = CAP, now = 0 } = {}) {
  const total = rows.length;
  if (!total) return { pills: [], more: 0, total: 0 };
  if (lod === 'badge') {
    const text = [...glyphs]
      .map(([kind, glyph]) => [glyph, rows.filter((r) => r.kind === kind).length])
      .filter(([, n]) => n)
      .map(([glyph, n]) => glyph + n)
      .join(' ');
    const od = rows.some((r) => r.state === 'overdue');
    return {
      pills: [{ key: 'agg', type: 'agg', text, w: textW(text.length), od }],
      more: 0,
      total,
    };
  }
  const out = order(rows, now)
    .slice(0, cap)
    .map((r) => {
      const text = pillText(r, glyphs.get(r.kind) || '•', lod);
      return {
        key: `${r.kind}:${r.id}`,
        type: 'item',
        row: r,
        text,
        w: lod === 'full' ? textW(text.length + 1) : 22,
        od: r.state === 'overdue',
      };
    });
  const more = total - out.length;
  if (more > 0)
    out.push({ key: 'more', type: 'more', text: `+${more}`, w: textW(String(more).length + 1) });
  return { pills: out, more: Math.max(0, more), total };
}

const touching = (a, b, gap, vgap) =>
  Math.abs(a.x - b.x) < (a.w + b.w) / 2 + gap && Math.abs(a.y - b.y) < (a.h + b.h) / 2 + vgap;

/**
 * Pill centres on arcs outside the bottom of a circle of radius `r` (world units) at zoom step
 * `k`: pills are `widths[i]` x PILL_H screen pixels (drawn at scale 1/k), the first straight down,
 * then alternately right and left, marching along the arc until nothing overlaps; when the lower
 * half is full a second ring starts. Returns [{x, y, ring}] relative to the circle's centre (y
 * grows downwards: always below the label).
 */
export function arc(r, k, widths, { h = PILL_H, gap = GAP, rim = 10 } = {}) {
  const placed = [];
  const out = [];
  const step = Math.PI / 120;
  const maxTh = Math.PI * 0.47;
  const side = { 1: { ring: 0, th: 0 }, '-1': { ring: 0, th: 0 } };
  widths.forEach((wpx, i) => {
    const w = wpx / k;
    const hh = h / k;
    const s = i === 0 ? 0 : i % 2 ? 1 : -1;
    const st = s ? side[s] : { ring: 0, th: 0 };
    for (let guard = 0; guard < 4000; guard++) {
      let R = r + (rim + h / 2 + st.ring * (h + 4)) / k;
      let x;
      let y;
      let near;
      // slide outwards until the pill's inner corner clears the rim
      for (let j = 0; j < 30; j++, R += 4 / k) {
        x = s * R * Math.sin(st.th);
        y = R * Math.cos(st.th);
        near = Math.hypot(Math.max(Math.abs(x) - w / 2, 0), Math.max(y - hh / 2, 0));
        if (near >= r + 4 / k) break;
      }
      const me = { x, y, w, h: hh };
      if (near >= r + 4 / k && !placed.some((p) => touching(me, p, gap / k, 2 / k))) {
        placed.push(me);
        out.push({ x, y, ring: st.ring });
        break;
      }
      st.th += step;
      if (st.th > maxTh) {
        st.ring++;
        st.th = 0;
      }
    }
  });
  return out;
}

const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MO = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const p2 = (n) => String(n).padStart(2, '0');
const clock = (d) => p2(d.getHours()) + ':' + p2(d.getMinutes());
const dayKey = (t) => {
  const d = new Date(t);
  return d.getFullYear() * 400 + d.getMonth() * 32 + d.getDate();
};
const midnight = (t) => new Date(t).setHours(0, 0, 0, 0);

/** `Thu 10 11:00–12:00` for events, `due today 17:00` / `overdue 3d` / `due Dec 12` for tasks,
 *  the row's own `sub` text for other kinds. */
export function whenText(r, now) {
  const t = ms(r.when);
  if (r.kind !== 'event' && r.kind !== 'task') return r.sub || '';
  if (t == null) return '';
  const d = new Date(t);
  const timed = String(r.when).length > 10 && !/T00:00:00/.test(String(r.when));
  const time = timed ? ' ' + clock(d) : '';
  if (r.kind === 'event') {
    const e = ms(r.end);
    const same = e != null && dayKey(e) === dayKey(t);
    const to = same && time ? '–' + clock(new Date(e)) : '';
    return `${WD[d.getDay()]} ${d.getDate()}${time}${to}`;
  }
  const today = dayKey(now);
  if (r.state === 'overdue') {
    const days = Math.max(0, Math.round((midnight(now) - midnight(t)) / DAY));
    return days ? `overdue ${days}d` : 'overdue' + time;
  }
  if (dayKey(t) === today) return 'due today' + time;
  if (dayKey(t) === dayKey(now + DAY)) return 'due tomorrow' + time;
  return `due ${MO[d.getMonth()]} ${d.getDate()}${time}`;
}
/** The tooltip of a pill: title, when, "in NAME". */
export function tipText(r, glyph, groupName, now) {
  return [r.title || `${glyph} ${r.id}`, whenText(r, now), groupName ? `in ${groupName}` : '']
    .filter(Boolean)
    .join('\n');
}
/** The reference of a row: the same text the other views put into a message. */
export const tokenOf = (r) => `@${r.kind}:${r.id}`;
/** `2 events · 3 tasks`; `labels` is a Map kind -> label. */
export function countsLine(rows, labels) {
  const parts = [...labels].map(([kind, label]) => {
    const n = rows.filter((r) => r.kind === kind).length;
    return n ? `${n} ${label.toLowerCase()}${n === 1 ? '' : 's'}` : '';
  });
  return parts.filter(Boolean).join(' · ') || 'no items';
}
