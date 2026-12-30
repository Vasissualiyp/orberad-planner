// The sheets that add and edit tasks and events. Each asks the source for a preview first where it
// has one; the person presses the button.
import { errText } from '../lib/api.js';
import { addDays, dayKey, clock, toS } from '../lib/time.js';
import {
  LIMITS,
  QUICK_HINT,
  editUndo,
  eventBody,
  eventDefaults,
  eventEditBody,
  previewLine,
  taskBody,
  taskChanges,
} from '../lib/writes.js';
import { clear, debounce, h, load, save } from './dom.js';
import { check, errorLine, field, input, select, showError } from './fields.js';
import { askScope, deleteEvent, offerUndo, write } from './actions.js';

const PRIORITIES = [
  ['0', 'No priority'],
  ['1', '!1'],
  ['2', '!2'],
  ['3', '!3'],
  ['4', '!!'],
];

function taskFields(task, projects, labelTitles) {
  const due = String(task.due || '');
  const timed = due.length > 10;
  return {
    title: input('text', 'title', { maxlength: LIMITS.title, value: task.title || '' }),
    project: select(
      'project',
      [['', 'Default project'], ...projects.filter((p) => !p.archived).map((p) => [p.id, p.title])],
      task.project || '',
    ),
    due: input('date', 'due', {
      value: timed ? dayKey(toS(due)) : due,
    }),
    at: input('time', 'due time', { value: timed ? clock(toS(due)) : '' }),
    priority: select('priority', PRIORITIES, String(Math.min(task.priority || 0, 4))),
    labels: input('text', 'labels', { value: labelTitles.join(', ') }),
    description: h('textarea', {
      rows: '3',
      name: 'description',
      'aria-label': 'description',
      maxlength: LIMITS.description,
      value: task.description || '',
    }),
  };
}
/** The values as lib/writes.js takes them: due is a date, or an instant when a time was given. */
function taskValues(f) {
  const day = f.due.value;
  const due =
    day && f.at.value ? new Date(`${day}T${f.at.value}`).toISOString().replace('.000Z', 'Z') : day;
  return {
    title: f.title.value,
    project: f.project.value,
    due,
    priority: f.priority.value,
    labels: f.labels.value,
    description: f.description.value,
  };
}
const fieldRows = (f) =>
  h(
    'div',
    { class: 'pln-fields' },
    field('Title', f.title, 'pln-wide'),
    field('Project', f.project),
    field('Priority', f.priority),
    field('Due day', f.due),
    field('Due time', f.at),
    field('Labels, comma separated', f.labels, 'pln-wide'),
    field('Description', f.description, 'pln-wide'),
  );

/** A new task (a quick-add line, or fields), or the edit of `task`. */
export function taskForm(ctx, { task = null, projects = [], labels = [] } = {}) {
  const titles = task ? task.labels.map((id) => labels.find((l) => l.id === id)?.title || id) : [];
  const f = taskFields(task || {}, projects, titles);
  const quick = input('text', 'task', {
    maxlength: LIMITS.magic,
    placeholder: QUICK_HINT,
    'data-testid': 'pln-quick',
  });
  const state = { quick: !task && load('quickadd', true), seq: 0, sheet: null };
  const preview = h('p', {
    class: 'pln-preview muted',
    role: 'status',
    'data-testid': 'pln-preview',
  });
  const why = errorLine();
  const submit = h('button', {
    type: 'submit',
    class: 'btn primary',
    'data-testid': 'pln-save',
    text: task ? 'Save' : 'Add task',
  });
  const where = h('div', {});
  const toggle = h('button', { type: 'button', class: 'btn quiet', 'data-testid': 'pln-mode' });
  const values = () => (state.quick ? { title: quick.value } : taskValues(f));
  const look = debounce(async () => {
    const body = taskBody(values(), { magic: state.quick, dry: true });
    const my = ++state.seq;
    if (task || !body.ok) return clear(preview);
    try {
      const res = await ctx.client.addTask(body.body, 'click');
      if (my === state.seq) preview.textContent = 'Will add: ' + previewLine(res.event || res.task);
    } catch (error) {
      if (my === state.seq) preview.textContent = errText(error);
    }
  }, 300);
  const show = () => {
    clear(where, state.quick ? field('Task', quick) : fieldRows(f));
    toggle.textContent = state.quick ? 'Use fields' : 'Use a quick line';
    (state.quick ? quick : f.title).focus();
    look();
  };
  toggle.onclick = () => {
    state.quick = !state.quick;
    save('quickadd', state.quick);
    showError(why, '');
    show();
  };
  const send = async (event) => {
    event.preventDefault();
    const checked = task
      ? taskChanges(taskValues(f), task, titles)
      : taskBody(values(), { magic: state.quick });
    showError(why, checked.ok ? '' : checked.why);
    if (!checked.ok) return;
    submit.disabled = true;
    const done = task
      ? await saveTask(ctx, task, checked.body)
      : await write(ctx, () => ctx.client.addTask(checked.body, 'click'));
    submit.disabled = false;
    if (!done) return;
    state.sheet.close();
    if (!task) ctx.toast(`Added #${done.task.id} ${done.task.title}`);
  };
  const form = h(
    'form',
    { class: 'pln-form', 'data-testid': 'pln-task-form', onsubmit: send, oninput: look },
    where,
    preview,
    why,
    h('div', { class: 'pln-actions' }, !task && toggle, submit),
  );
  state.sheet = ctx.sdk.ui.sheet(task ? 'Edit task' : 'New task', form, {
    onClose: () => look.cancel(),
  });
  show();
}
async function saveTask(ctx, task, body) {
  const res = await write(ctx, () => ctx.client.editTask(task.id, body, 'click'));
  const back = res?.undo;
  if (back?.changes)
    offerUndo(ctx, `Saved #${task.id}`, () =>
      write(ctx, () => ctx.client.editTask(task.id, back, 'click')),
    );
  return res;
}

// ---- events ------------------------------------------------------------------------------------
function fromEvent(event) {
  if (event.all_day) {
    const first = event.start.slice(0, 10);
    return {
      ...eventDefaults(first, 0),
      ...pick(event),
      all_day: true,
      date: first,
      end_date: addDays(event.end.slice(0, 10), -1),
    };
  }
  const a = toS(event.start),
    b = toS(event.end);
  return {
    ...pick(event),
    all_day: false,
    date: dayKey(a),
    start: clock(a),
    end: clock(b),
    end_date: dayKey(b),
  };
}
const pick = (event) => ({
  title: event.title,
  cal: event.cal,
  location: event.location || '',
  description: event.description || '',
});

function eventInputs(values, calendars) {
  const writable = calendars.filter((c) => !c.readonly);
  const all = check('all_day', 'All day', values.all_day);
  return {
    title: input('text', 'title', { maxlength: LIMITS.title, value: values.title }),
    date: input('date', 'date', { value: values.date }),
    end_date: input('date', 'end date', { value: values.end_date || values.date }),
    start: input('time', 'start', { value: values.start || '' }),
    end: input('time', 'end', { value: values.end || '' }),
    all,
    cal: select(
      'calendar',
      writable.map((c) => [c.id, c.name]),
      writable.some((c) => c.id === values.cal) ? values.cal : writable[0]?.id,
    ),
    location: input('text', 'location', { maxlength: LIMITS.location, value: values.location }),
    description: h('textarea', {
      rows: '2',
      name: 'description',
      'aria-label': 'description',
      maxlength: LIMITS.description,
      value: values.description,
    }),
  };
}
const eventValues = (f) => ({
  title: f.title.value,
  date: f.date.value,
  end_date: f.end_date.value,
  start: f.start.value,
  end: f.end.value,
  all_day: f.all.box.checked,
  cal: f.cal.value,
  location: f.location.value,
  description: f.description.value,
});
function eventRows(f, isNew) {
  const times = h('div', { class: 'pln-fields' }, field('From', f.start), field('To', f.end));
  const sync = () => (times.hidden = f.all.box.checked);
  f.all.box.addEventListener('change', sync);
  sync();
  let touched = !!f.end_date.value && f.end_date.value !== f.date.value;
  f.end_date.addEventListener('input', () => (touched = true));
  f.date.addEventListener('input', () => {
    if (!touched) f.end_date.value = f.date.value; // the last day follows until it is set by hand
  });
  return [
    field('Title', f.title),
    h('div', { class: 'pln-fields' }, field('Day', f.date), field('Last day', f.end_date)),
    f.all.el,
    times,
    isNew && field('Calendar', f.cal),
    field('Location', f.location),
    field('Description', f.description),
  ];
}

/** A new event (`day` and `slot` of a click in the calendar, `allDay` from its all-day lane), or
 *  the edit of `event`. */
export function eventForm(
  ctx,
  { event = null, day, slot, allDay = false, calendars = [], onClose } = {},
) {
  const writable = calendars.filter((c) => !c.readonly);
  if (!event && !writable.length) {
    ctx.toast('No calendar can be written to.', { tone: 'warn' });
    onClose?.();
    return;
  }
  const values = event
    ? fromEvent(event)
    : {
        ...eventDefaults(day, Date.now() / 1000, slot),
        cal: load('calendar', ''),
        all_day: !!allDay, // a click in the all-day lane
      };
  const f = eventInputs(values, calendars);
  const why = errorLine();
  const submit = h('button', {
    type: 'submit',
    class: 'btn primary',
    'data-testid': 'pln-save',
    text: event ? 'Save' : 'Add event',
    disabled: !!event,
  });
  const state = { sheet: null };
  const checked = () => (event ? eventEditBody(eventValues(f), event) : eventBody(eventValues(f)));
  const changed = () => {
    showError(why, '');
    if (event) submit.disabled = !checked().ok;
  };
  const send = async (e) => {
    e.preventDefault();
    const found = checked();
    showError(why, found.ok ? '' : found.why);
    if (!found.ok) return;
    submit.disabled = true;
    const done = event
      ? await saveEvent(ctx, event, found.body, state.sheet)
      : await addEvent(ctx, found.body);
    submit.disabled = false;
    if (done) state.sheet.close();
  };
  const remove = h('button', {
    type: 'button',
    class: 'btn danger',
    'data-testid': 'pln-delete',
    text: 'Delete',
    onclick: async () => {
      state.sheet.close();
      await deleteEvent(ctx, event);
    },
  });
  const form = h(
    'form',
    {
      class: 'pln-form',
      'data-testid': 'pln-event-form',
      onsubmit: send,
      oninput: changed,
      onchange: changed,
    },
    eventRows(f, !event),
    why,
    h('div', { class: 'pln-actions' }, event && remove, submit),
  );
  state.sheet = ctx.sdk.ui.sheet(event ? 'Edit event' : 'New event', form, { onClose });
  f.title.focus();
}
async function addEvent(ctx, body) {
  save('calendar', body.cal);
  const res = await write(ctx, () => ctx.client.addEvent(body, 'click'));
  if (res) ctx.toast(`Added ${res.event.title}`);
  return res;
}
async function saveEvent(ctx, event, body, sheet) {
  if (event.recurring) {
    sheet.close(); // one sheet at a time: the question takes its place
    const scope = await askScope(ctx, 'save', event);
    if (!scope) return null;
    body = { ...body, scope };
  }
  const res = await write(ctx, () => ctx.client.editEvent(event.id, body, 'click'));
  if (res) offerEventUndo(ctx, res, `Saved ${res.event.title}`);
  return res;
}
export function offerEventUndo(ctx, res, label) {
  const back = editUndo(res);
  if (!back) return ctx.toast(label);
  offerUndo(ctx, label, () => write(ctx, () => ctx.client.editEvent(back.id, back.body, 'click')));
}
