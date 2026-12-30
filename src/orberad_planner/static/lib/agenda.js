// The Agenda, the pure part: days with their events, due tasks and the now line.
import { addDays, dayKey, dayLabel, dayStart, eventsByDay } from './time.js';
import { dueAt } from './tasks.js';

/** Events of one day, those crossing midnight included, all-day first then by time. */
export const eventsOfDay = (events, key) => eventsByDay(events, [key]).get(key);

/** [{day, label, items: [{type: 'allday'|'event'|'task'|'now', t, ...}]}] from the day of `from`
 *  to the day before `to`. Days with nothing are left out, today is always there. */
export function buildAgenda({ events = [], due = [], from, to, now, hidden = [] }) {
  const keys = [];
  for (let k = dayKey(from), i = 0; dayStart(k) < to && i < 62; k = addDays(k, 1), i++)
    keys.push(k);
  const by = eventsByDay(
    events.filter((e) => !hidden.includes(e.cal)),
    keys,
  );
  const today = dayKey(now);
  const out = [];
  for (const day of keys) {
    const items = by.get(day).map((s) => ({
      type: s.allDay ? 'allday' : 'event',
      t: s.allDay ? 0 : Math.max(s.a, dayStart(day)),
      event: s.e,
      a: s.a,
      b: s.b,
    }));
    for (const task of due) {
      const at = dueAt(task.due);
      if (task.due && !task.done && dayKey(at) === day) items.push({ type: 'task', t: at, task });
    }
    if (day === today) items.push({ type: 'now', t: now });
    items.sort((x, y) => (y.type === 'allday') - (x.type === 'allday') || x.t - y.t);
    if (!items.length) continue;
    out.push({ day, label: (day === today ? 'Today, ' : '') + dayLabel(day), items });
  }
  return out;
}
