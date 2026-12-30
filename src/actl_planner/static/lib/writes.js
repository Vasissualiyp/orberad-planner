// The writes of the planner, the pure part: request bodies, validation, the Undo and preview
// texts. No DOM, no fetch, no clock.
export const UNDO_MS = 5000; // the Undo toast is offered for 5 s
export const LIMITS = { comment: 4000, magic: 500, title: 300, description: 8000, location: 300 };
export const QUICK_HINT = 'Order printer toner saturday 9am *office +Home !3';
const DATE = /^\d{4}-\d{2}-\d{2}$/,
  TIME = /^([01]\d|2[0-3]):[0-5]\d$/;

/** The body of POST tasks/ID/done: `rev` is what the person saw, so a task changed meanwhile is
 *  a 409. */
export const doneBody = (task, done) => ({ done: !!done, rev: task.rev || undefined });
/** The reverse of a done answer ({task, undo: {done, rev}}), or null when there is none. */
export function undoBody(res) {
  const u = res && res.undo;
  return u && typeof u.done === 'boolean' ? { done: u.done, rev: u.rev || undefined } : null;
}
export const doneText = (task, done) =>
  `${done ? '☑' : '☐'} #${task.id} ${done ? 'done' : 'not done'}`;
/** What the person reads for a failed write. */
export function failText(error) {
  const status = error?.status,
    code = error?.code,
    wait = error?.extra?.retry_after;
  if (status === 409 && code === 'stale')
    return wait ? `Busy, trying again in ${wait} s` : 'Changed elsewhere, reloaded';
  if (code === 'viewer') return 'Not available on this device.';
  if (code === 'upstream' || code === 'unavailable')
    return 'Your assistant did not answer. Try again.';
  if (status === 429) return 'Too many changes at once; try again in a minute.';
  return error?.message || 'The change was not saved.';
}

export function commentCheck(text) {
  const t = String(text == null ? '' : text);
  if (!t.trim()) return { ok: false, why: 'Write a comment first.' };
  if (t.length > LIMITS.comment)
    return { ok: false, why: `At most ${LIMITS.comment} characters (${t.length}).` };
  return { ok: true, body: { text: t } };
}

/** The body of POST tasks from the add sheet: a quick-add line when the source reads them (else a
 *  title with project, due, priority, labels). `dry` asks for the preview. */
export function taskBody(f, { magic = false, dry = false } = {}) {
  const line = String(f.title || '').trim();
  if (!line) return { ok: false, why: magic ? 'Type the task.' : 'The task needs a title.' };
  const most = magic ? LIMITS.magic : LIMITS.title;
  if (line.length > most) return { ok: false, why: `At most ${most} characters.` };
  const body = magic ? { magic: line } : { title: line };
  if (!magic) Object.assign(body, taskFields(f));
  if (dry) body.dry_run = true;
  return { ok: true, body };
}
function taskFields(f) {
  const out = {};
  if (f.project) out.project = f.project;
  if (f.due) out.due = f.due;
  if (Number(f.priority) > 0) out.priority = Number(f.priority);
  const labels = labelList(f.labels);
  if (labels.length) out.labels = labels;
  if (String(f.description || '').trim()) out.description = String(f.description).trim();
  return out;
}
export const labelList = (text) =>
  String(text || '')
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean);
/** POST tasks/ID/edit: only the changed fields. */
export function taskChanges(f, task, labelTitles = []) {
  const changes = {};
  const title = String(f.title || '').trim();
  if (!title) return { ok: false, why: 'The task needs a title.' };
  if (title.length > LIMITS.title)
    return { ok: false, why: `Title: at most ${LIMITS.title} characters.` };
  if (title !== task.title) changes.title = title;
  const description = String(f.description || '').trim();
  if (description !== String(task.description || '').trim()) changes.description = description;
  if ((f.project || null) !== (task.project || null)) changes.project = f.project || null;
  if (!sameDue(f.due, task.due)) changes.due = f.due || null;
  if (Number(f.priority || 0) !== (task.priority || 0)) changes.priority = Number(f.priority || 0);
  const labels = labelList(f.labels);
  if ([...labels].sort().join() !== [...labelTitles].sort().join()) changes.labels = labels;
  if (!Object.keys(changes).length) return { ok: false, why: 'Nothing changed.' };
  return { ok: true, body: { changes, rev: task.rev || undefined } };
}
const sameDue = (a, b) =>
  !a || !b ? !a && !b : DATE.test(a) || DATE.test(b) ? a === b : Date.parse(a) === Date.parse(b);
/** One line for a task preview: "Order printer toner · due 2030-03-23 09:00 · !3". */
export function previewLine(task) {
  if (!task || !task.title) return '';
  const parts = [task.title];
  if (task.due) parts.push('due ' + String(task.due).replace('T', ' ').slice(0, 16));
  if (task.priority) parts.push('!' + task.priority);
  return parts.join(' · ');
}

// ---- events: the form, edit, move, resize, delete ----------------------------------------------
const pad2 = (n) => String(n).padStart(2, '0');
export const hm = (m) => `${pad2(Math.floor(m / 60))}:${pad2(m % 60)}`;
/** A click `minute` into the day: the half hour it falls in, one hour long (the last slot ends
 *  23:59: an event does not cross midnight from here). */
export function slotAt(minute, len = 60, step = 30) {
  const s = Math.max(0, Math.min(1440 - step, Math.floor(minute / step) * step));
  return { start: hm(s), end: s + len >= 1440 ? '23:59' : hm(s + len) };
}
/** A local date + HH:MM as the instant the server stores (UTC, no fraction). */
export function instant(date, time) {
  const [y, m, d] = date.split('-').map(Number),
    [h, mi] = time.split(':').map(Number);
  return new Date(y, m - 1, d, h, mi).toISOString().replace('.000Z', 'Z');
}
export const nextDay = (date) => {
  const [y, m, d] = date.split('-').map(Number),
    x = new Date(Date.UTC(y, m - 1, d + 1));
  return `${x.getUTCFullYear()}-${pad2(x.getUTCMonth() + 1)}-${pad2(x.getUTCDate())}`;
};
/** The form's range as [start, end] for the server: all-day = dates with the end exclusive,
 *  timed = instants. */
export function formRange(f) {
  const last = f.end_date && f.end_date >= f.date ? f.end_date : f.date;
  if (f.all_day) return [f.date, nextDay(last)];
  return [instant(f.date, f.start), instant(last, f.end)];
}
function checkTimes(f) {
  if (!DATE.test(f.date || '')) return 'Pick the day.';
  const endDay = DATE.test(f.end_date || '') ? f.end_date : f.date; // an event may end on another day
  if (endDay < f.date) return 'The last day is before the first.';
  if (f.all_day) return '';
  if (!TIME.test(f.start || '')) return 'Pick the start time.';
  if (!TIME.test(f.end || '')) return 'Pick the end time.';
  return `${endDay}T${f.end}` <= `${f.date}T${f.start}` ? 'The end must be after the start.' : '';
}
/** The event form -> {ok, body} | {ok: false, why}. */
export function eventBody(f, dry = false) {
  const title = String(f.title || '').trim();
  if (!title) return { ok: false, why: 'The event needs a title.' };
  if (title.length > LIMITS.title)
    return { ok: false, why: `Title: at most ${LIMITS.title} characters.` };
  const why = checkTimes(f);
  if (why) return { ok: false, why };
  const [start, end] = formRange(f);
  const body = { title, all_day: !!f.all_day, start, end };
  for (const k of ['cal', 'location', 'description']) {
    const v = String(f[k] || '').trim();
    if (!v) continue;
    if (v.length > (LIMITS[k] || 100)) return { ok: false, why: `${k}: too long.` };
    body[k] = v;
  }
  if (dry) body.dry_run = true;
  return { ok: true, body };
}
/** Default form for "new event": the clicked day (or today) and the next full hour for one hour;
 *  a clicked slot ({start, end}) wins over the hour. */
export function eventDefaults(day, now, slot) {
  const d = new Date((now || 0) * 1000);
  const date =
    day && DATE.test(day)
      ? day
      : `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  const h = Math.min(22, d.getHours() + 1);
  const ok =
    slot && TIME.test(slot.start || '') && TIME.test(slot.end || '') && slot.end > slot.start;
  return {
    title: '',
    date,
    start: ok ? slot.start : `${pad2(h)}:00`,
    end: ok ? slot.end : `${pad2(h + 1)}:00`,
    all_day: false,
    cal: '',
    location: '',
    description: '',
  };
}
const sameTime = (a, b, allDay) =>
  allDay ? String(a).slice(0, 10) === String(b).slice(0, 10) : Date.parse(a) === Date.parse(b);
/** POST events/ID/edit from the edit form: only what changed, plus the `rev` the person saw (a
 *  409 when it moved meanwhile). */
export function eventEditBody(f, orig, { scope = null } = {}) {
  const checked = eventBody(f);
  if (!checked.ok) return checked;
  const changes = {},
    { start, end } = checked.body,
    title = String(f.title).trim();
  if (title !== orig.title) changes.title = title;
  if (
    !!f.all_day !== !!orig.all_day ||
    !sameTime(start, orig.start, f.all_day) ||
    !sameTime(end, orig.end, f.all_day)
  )
    Object.assign(changes, { start, end, all_day: !!f.all_day });
  for (const k of ['location', 'description']) {
    if (orig[k] === undefined) continue;
    const v = String(f[k] || '').trim();
    if (v !== String(orig[k] || '').trim()) changes[k] = v;
  }
  if (!Object.keys(changes).length) return { ok: false, why: 'Nothing changed.' };
  return { ok: true, body: { changes, ...(scope ? { scope } : {}), rev: orig.rev || undefined } };
}
/** POST events/ID/edit for a drag or a resize: the new range only. */
export const moveBody = (ev, moved, { scope = null } = {}) => ({
  changes: { start: moved.start, end: moved.end },
  ...(scope ? { scope } : {}),
  rev: ev.rev || undefined,
});
/** The reverse of an edit answer ({event, undo: {changes, scope, rev}}), or null. */
export function editUndo(res) {
  const u = res?.undo;
  if (!u || !res.event || !Object.keys(u.changes || {}).length) return null;
  return {
    id: res.event.id,
    body: { changes: u.changes, ...(u.scope ? { scope: u.scope } : {}), rev: u.rev || undefined },
  };
}
export const deleteBody = (ev, { scope = null } = {}) => ({
  ...(scope ? { scope } : {}),
  rev: ev.rev || undefined,
  confirm: true,
});
/** May this event be changed from here: an event of a calendar that is not read-only (a repeating
 *  one asks "this event or all events"; the source refuses the rest too). */
export const editable = (ev, cal) => !!ev && !(cal && cal.readonly);
export const moveText = (label) => `Moved to ${label}`;
export const resizeText = (label) => `Now ${label}`;

/** The repeating-event question: the words of the three buttons for a verb
 *  ('move' | 'save' | 'delete'). */
export const SCOPE_WORDS = { move: 'Move', save: 'Save changes to', delete: 'Delete', pin: 'Add' };
export const scopeTitle = (verb) => (SCOPE_WORDS[verb] || 'Change') + ' a repeating event';
export const scopeText = (verb, title) =>
  `“${String(title).slice(0, 60)}” repeats. ${verb === 'delete' ? 'Delete' : SCOPE_WORDS[verb] || 'Change'} only this one, or the whole series?`;
