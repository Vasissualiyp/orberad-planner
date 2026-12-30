// Tasks, the pure part: due texts, priorities, filters, order and grouping. No DOM, no fetch.
import { DAY, addDays, clock, dayKey, dayLabel, dayStart, toS } from './time.js';

export const DUE_FILTERS = ['any', 'overdue', 'today', '7d', 'none'];
const isDate = (due) => /^\d{4}-\d{2}-\d{2}$/.test(String(due));
/** The instant a task is due: a date (no time) is due at the end of that local day. */
export const dueAt = (due) => (isDate(due) ? dayStart(addDays(due, 1)) - 1 : toS(due));
export const isOverdue = (t, now) => !!t.due && !t.done && dueAt(t.due) < now;

export function dueText(t, now) {
  if (!t.due) return '';
  const at = dueAt(t.due),
    k = dayKey(at),
    today = dayKey(now),
    time = isDate(t.due) || /T00:00:00/.test(t.due) ? '' : ' ' + clock(at);
  if (at < now && k < today) {
    const d = Math.round((dayStart(today) - dayStart(k)) / DAY);
    return `overdue ${d}d`;
  }
  if (at < now) return 'overdue' + time;
  if (k === today) return 'today' + time;
  if (k === addDays(today, 1)) return 'tomorrow' + time;
  return dayLabel(k).slice(4) + time;
}
export const priorityText = (n) => (n >= 4 ? '!!' : n >= 3 ? '!3' : n >= 1 ? '!' + n : '');

/** Filters that apply at once, before the server answered: { q, project, label, due, done }. */
export function filterTasks(tasks, f = {}, now) {
  const q = String(f.q || '')
      .trim()
      .toLowerCase(),
    today = dayKey(now),
    wk = dayKey(now + 7 * DAY);
  return (tasks || []).filter((t) => {
    if (!f.done && t.done) return false;
    if (
      q &&
      !String(t.title || '')
        .toLowerCase()
        .includes(q) &&
      !String(t.id).includes(q)
    )
      return false;
    if (f.project && String(t.project) !== String(f.project)) return false;
    if (f.label && !(t.labels || []).map(String).includes(String(f.label))) return false;
    const due = f.due || 'any';
    if (due === 'none') return !t.due;
    if (due !== 'any') {
      if (!t.due) return false;
      const k = dayKey(dueAt(t.due));
      if (due === 'overdue' && !(dueAt(t.due) < now)) return false;
      if (due === 'today' && k !== today) return false;
      if (due === '7d' && (k > wk || dueAt(t.due) < now - DAY)) return false;
    }
    return true;
  });
}
/** Due first (overdue before the rest, no due last), then priority (high first), then most
 *  recently updated. */
export const sortTasks = (tasks) =>
  [...tasks].sort((a, b) => {
    const da = a.due ? dueAt(a.due) : Infinity,
      db = b.due ? dueAt(b.due) : Infinity;
    return (
      da - db ||
      (b.priority || 0) - (a.priority || 0) ||
      String(b.updated || '').localeCompare(String(a.updated || ''))
    );
  });
/** Tasks grouped by the source's project, the group with the earliest due task first. */
export function groupByProject(tasks, projects = []) {
  const title = new Map(projects.map((p) => [p.id, p])),
    by = new Map();
  for (const t of sortTasks(tasks))
    (by.get(t.project) || by.set(t.project, []).get(t.project)).push(t);
  const first = (g) => (g.tasks[0]?.due ? dueAt(g.tasks[0].due) : Infinity);
  return [...by.entries()]
    .map(([pid, list]) => ({
      id: pid,
      title: title.get(pid)?.title || (pid ? 'Project ' + pid : 'No project'),
      colour: title.get(pid)?.colour || '',
      tasks: list,
    }))
    .sort((a, b) => (first(a) === first(b) ? 0 : first(a) - first(b)));
}
