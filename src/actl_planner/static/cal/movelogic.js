// Calendar: the pure rules of moving and resizing an event (node-tested).
import { addDays, clock, dayKey, dayLabel, dayStart, toS } from '../lib/time.js';

export const STEP = 15;
const iso = (sec) => new Date(sec * 1000).toISOString().replace('.000Z', 'Z');
/** The minute of the day under `y` in a column spanning [top, top + height), on the STEP grid. */
export function minuteAt(y, top, height, step = STEP) {
  const f = Math.max(0, Math.min(0.9999, (y - top) / (height || 1)));
  return Math.floor((f * 1440) / step) * step;
}
/** The nearest grid line under `y`, midnight at the end of the day included: where an end goes. */
export function endMinuteAt(y, top, height, step = STEP) {
  const f = Math.max(0, Math.min(1, (y - top) / (height || 1)));
  return Math.round((f * 1440) / step) * step;
}
const spanDays = (e) => {
  let n = 0;
  const a = String(e.start).slice(0, 10),
    b = String(e.end || e.start).slice(0, 10);
  for (let k = a; k < b && n < 62; k = addDays(k, 1)) n++;
  return Math.max(1, n);
};
/** The range of `e` dropped on `day` (at `minute` of a time column; null keeps its time of day).
 *  A timed event keeps its length, an all-day one its number of days. */
export function movedTo(e, day, minute = null) {
  if (e.all_day) return { start: day, end: addDays(day, spanDays(e)), all_day: true };
  const s = toS(e.start),
    len = Math.max(60, toS(e.end) - s),
    at = minute == null ? s - dayStart(dayKey(s)) : minute * 60;
  const ns = dayStart(day) + at;
  return { start: iso(ns), end: iso(ns + len), all_day: false };
}
/** The range of a timed `e` with its end pulled to `minute` of `day`: at least STEP long. */
export function resizedTo(e, day, minute) {
  const s = toS(e.start);
  const end = Math.max(s + STEP * 60, dayStart(day) + minute * 60);
  return { start: e.start, end: iso(end), all_day: false };
}
export const sameSlot = (e, m) =>
  e.all_day ? String(e.start).slice(0, 10) === m.start.slice(0, 10) : toS(e.start) === toS(m.start);
export const sameEnd = (e, m) => toS(e.end) === toS(m.end);
/** A moved event as "Sat 23 Mar 07:45–08:30", or only its day when it lasts all day. */
export function label(m) {
  if (m.all_day) return dayLabel(m.start.slice(0, 10));
  const a = toS(m.start),
    b = toS(m.end);
  return `${dayLabel(dayKey(a))} ${clock(a)}–${clock(b)}`;
}
/** The drop target under a point: { day, minute } in a time column, { day, minute: null } in an
 *  all-day lane or a month cell, else null. */
export function targetOf(el, y) {
  if (!el || !el.closest) return null;
  const col = el.closest('.pln-cal-col[data-day]');
  if (col) {
    const r = col.getBoundingClientRect();
    return { day: col.dataset.day, minute: minuteAt(y, r.top, r.height), el: col };
  }
  const other = el.closest('.pln-cal-ad[data-day], .pln-cal-cell[data-day]');
  return other ? { day: other.dataset.day, minute: null, el: other } : null;
}
