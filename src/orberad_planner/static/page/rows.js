// The rows of the lists: a task, an event. The same rows serve Agenda, Tasks and the Today panel.
import { dueText, isOverdue, priorityText } from '../lib/tasks.js';
import { clock } from '../lib/time.js';
import { h, safeColour } from './dom.js';
import { attach, toggleDone } from './actions.js';
import { addTo } from '../graph/drop.js';
import { pickAgent, pickTarget } from './pickers.js';
import { openEvent, openTask } from './sheets.js';

/** What the keys and the row menu do with an item. */
function acts(ctx, item, extra) {
  return {
    ...item,
    insert: () => ctx.insert(item.kind, item.id),
    start: async () => (await import('./start.js')).startSheet(ctx, item),
    attach: async () => {
      const ref = await pickAgent(ctx);
      if (ref) await attach(ctx, item, ref);
    },
    group: async () => {
      const target = await pickTarget(ctx);
      if (target) await addTo(ctx, item, target);
    },
    ...extra,
  };
}
function menuOf(ctx, row, task) {
  const items = [
    { label: 'Start agent', run: row.start },
    { label: 'Insert', run: row.insert },
    { label: 'Attach to agent…', run: row.attach },
    { label: 'Add to group…', run: row.group },
  ];
  if (row.edit) items.push({ label: 'Edit', run: row.edit });
  if (/^https?:\/\//i.test(task?.url || ''))
    items.push({
      label: 'Open in source',
      run: () => window.open(task.url, '_blank', 'noopener,noreferrer'),
    });
  return items;
}
/** Shift+click inserts, a plain click opens. */
const clicked = (row) => (event) => (event.shiftKey ? row.insert() : row.open());

export function taskRow(ctx, task, { now, labels = [], projects = [] } = {}) {
  const edit = ctx.offers('tasks', 'edit')
    ? async () =>
        (await import('./forms.js')).taskForm(ctx, {
          task: await full(ctx, task.id),
          projects,
          labels,
        })
    : null;
  const row = acts(
    ctx,
    { kind: 'task', id: task.id, title: task.title },
    {
      open: () => openTask(ctx, task.id),
      edit,
      done: () => toggleDone(ctx, task, !task.done, 'key'),
    },
  );
  const title = task.title || '(no title)';
  const box = h('input', {
    type: 'checkbox',
    class: 'pln-cb',
    checked: task.done,
    disabled: !ctx.offers('tasks', 'done'),
    'aria-label': `done: ${title}`,
    onchange: (event) => toggleDone(ctx, task, event.target.checked),
  });
  const main = h(
    'button',
    { type: 'button', class: 'pln-main', onclick: clicked(row) },
    h('span', { class: 'pln-name', text: title }),
    metaOf(task, now, labels),
  );
  ctx.drag(main, 'task', task.id, title);
  const more = h('button', {
    type: 'button',
    class: 'btn icon-btn quiet pln-more',
    'aria-label': `actions: ${title}`,
    text: '⋯',
    onclick: (event) => ctx.sdk.ui.menu(event.currentTarget, menuOf(ctx, row, task), { title }),
  });
  const el = h(
    'li',
    {
      class: 'pln-row' + (task.done ? ' pln-is-done' : ''),
      dataset: { row: `task:${task.id}`, testid: 'pln-task' },
    },
    h('label', { class: 'pln-tick' }, box),
    main,
    task.agents?.length > 0 && h('div', { class: 'pln-agents' }, task.agents.map(ctx.chip)),
    more,
  );
  el.plnItem = row;
  return el;
}
const full = async (ctx, id) => (await ctx.client.task(id, { comments: 0 })).task;
function metaOf(task, now, labels) {
  const list = task.checklist;
  const due = dueText(task, now);
  return h(
    'span',
    { class: 'pln-meta' },
    h('span', { class: 'pln-id', text: `#${task.id}` }),
    due && h('span', { class: isOverdue(task, now) ? 'pln-over' : '', text: due }),
    task.priority > 0 && h('b', { text: priorityText(task.priority) }),
    list?.total > 0 && h('span', { text: `☑ ${list.done}/${list.total}` }),
    (task.labels || [])
      .slice(0, 3)
      .map((id) =>
        h('span', { class: 'pill', text: labels.find((l) => l.id === id)?.title || id }),
      ),
  );
}

/** The calendar's colour and its letter, so that colour is never the only cue. */
const letterChip = (calendar) =>
  h('b', {
    class: 'pln-letter',
    title: calendar?.name || '',
    style: { '--c': safeColour(calendar?.colour) || 'var(--accent)' },
    text: calendar?.letter || '?',
  });

/** One event of a day: time, the calendar's letter and colour, title and place. */
export function eventRow(ctx, { event, a, b, allDay }, { calendars = [], agents = [] } = {}) {
  const calendar = calendars.find((c) => c.id === event.cal);
  const row = acts(
    ctx,
    { kind: 'event', id: event.id, seriesId: event.series, title: event.title },
    { open: () => openEvent(ctx, event.id), edit: () => openEvent(ctx, event.id) },
  );
  const title = event.title || '(no title)';
  const main = h(
    'button',
    { type: 'button', class: 'pln-main', onclick: clicked(row) },
    h('span', { class: 'pln-name', text: title }),
    event.location && h('span', { class: 'pln-meta', text: event.location }),
  );
  ctx.drag(main, 'event', event.id, title, event.series);
  const el = h(
    'li',
    {
      class: 'pln-row pln-event' + (event.status === 'cancelled' ? ' pln-cancelled' : ''),
      dataset: { row: `event:${event.id}`, testid: 'pln-event' },
    },
    h(
      'span',
      { class: 'pln-when' },
      allDay ? h('b', { text: 'all day' }) : h('b', { text: clock(a) }),
      !allDay && h('small', { text: clock(b) }),
    ),
    letterChip(calendar),
    main,
    agents.length > 0 && h('div', { class: 'pln-agents' }, agents.map(ctx.chip)),
  );
  el.plnItem = row;
  return el;
}
