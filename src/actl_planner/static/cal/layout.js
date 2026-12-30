// Where the timed events of one day stand in its column: fractions of the day. Pure.
import { addDays, dayLen, dayStart, pack } from '../lib/time.js';

const MIN_HEIGHT = 0.022; // about half an hour of the column: a short event can still be hit

/** `spans` ({a, b, e}) of the day `key` -> [{e, a, b, top, height, left, width, ends}]; `ends` is
 *  false for a segment of an event that goes on after midnight (it has no resize handle). */
export function layoutDay(spans, key) {
  const from = dayStart(key),
    to = dayStart(addDays(key, 1)),
    len = dayLen(key);
  const clipped = spans.map((s) => ({
    ...s,
    a: Math.max(s.a, from),
    b: Math.min(s.b, to),
    ends: s.b <= to,
  }));
  return clusters(clipped).flatMap((cluster) => {
    const { items, rows } = pack(cluster);
    return items.map((s) => ({
      ...s,
      top: (s.a - from) / len,
      height: Math.max(MIN_HEIGHT, (s.b - s.a) / len),
      left: s.row / rows,
      width: 1 / rows,
    }));
  });
}

/** Runs of spans that overlap each other: only those share the width of the column. */
function clusters(spans) {
  const out = [];
  let end = -Infinity;
  for (const s of [...spans].sort((x, y) => x.a - y.a)) {
    if (s.a >= end) out.push([]);
    out.at(-1).push(s);
    end = Math.max(end, s.b);
  }
  return out;
}
export const percent = (f) => `${f * 100}%`;
