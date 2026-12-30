// The sheet of a task and the sheet of an event.
import { clock, dayKey, dayLabel, addDays, toS } from '../lib/time.js';
import { dueText, priorityText } from '../lib/tasks.js';
import { commentCheck, LIMITS } from '../lib/writes.js';
import { errText } from '../lib/api.js';
import { clear, h, openLink, safeColour } from './dom.js';
import { attach, deleteEvent, toggleDone, write } from './actions.js';
import { addTo, pickAndMove, removeFrom } from '../graph/drop.js';
import { pickAgent, pickTarget } from './pickers.js';

const line = (label, value) =>
  value ? h('p', { class: 'pln-fact' }, h('b', { text: label + ' ' }), String(value)) : null;
const block = (text) => (text ? h('div', { class: 'pln-desc', text }) : null);

/** The sheet, filled by `load(body, close)` and again after every change. */
function itemSheet(ctx, title, testid, load) {
  const body = h(
    'div',
    { class: 'pln-item', 'data-testid': testid },
    h('p', { class: 'muted', text: 'Loading…' }),
  );
  let sheet = null;
  let off = null;
  let seq = 0;
  const fill = async () => {
    const my = ++seq;
    try {
      const nodes = await load(() => sheet.close());
      if (my === seq) keepTyped(body, nodes);
    } catch (error) {
      if (my !== seq) return;
      const gone = error.status === 404;
      clear(body, h('p', { class: 'pln-err', text: gone ? 'This item is gone.' : errText(error) }));
    }
  };
  sheet = ctx.sdk.ui.sheet(title, body, { wide: true, onClose: () => off?.() });
  off = ctx.sdk.events.on('x.planner.changed', fill);
  fill();
  return sheet;
}
/** Fill again without losing a half-written comment. */
function keepTyped(body, nodes) {
  const before = body.querySelector('textarea');
  clear(body, nodes);
  const after = body.querySelector('textarea');
  if (before?.value && after) after.value = before.value;
}

function agentsRow(ctx, item, agents) {
  if (!agents.length) return null;
  return h(
    'div',
    { class: 'pln-agents' },
    agents.map((a) =>
      h(
        'span',
        { class: 'pln-chipx' },
        ctx.chip(a),
        !a.primary &&
          h('button', {
            type: 'button',
            class: 'btn icon-btn',
            'aria-label': `Detach ${ctx.agentName(a)}`,
            text: '×',
            onclick: () => attach(ctx, item, a.ref, { remove: true }),
          }),
      ),
    ),
  );
}
function pinsRow(ctx, item, pins) {
  if (!pins.length) return null;
  return h(
    'div',
    { class: 'pln-agents', 'data-testid': 'pln-pins' },
    pins.map((target) =>
      h(
        'span',
        { class: 'pln-chipx' },
        h('span', { class: 'pill', text: `in ${ctx.targetName(target)}` }),
        h('button', {
          type: 'button',
          class: 'btn quiet',
          'aria-label': `Move from ${ctx.targetName(target)} to another group`,
          text: 'Move',
          onclick: async () => {
            await pickAndMove(ctx, item, target);
            ctx.openItem(item.kind, item.id); // the picker took this sheet's place
          },
        }),
        h('button', {
          type: 'button',
          class: 'btn icon-btn',
          'aria-label': `Remove from ${ctx.targetName(target)}`,
          text: '×',
          onclick: () => removeFrom(ctx, item, target),
        }),
      ),
    ),
  );
}
const act = (testid, text, onclick, cls = '') =>
  h('button', { type: 'button', class: 'btn ' + cls, 'data-testid': testid, text, onclick });

/** Start, Insert, Attach, Add to group: what every item can do. */
function itemActions(ctx, item, close, extra) {
  const kind = ctx.sdk.points.get('planner.item_kinds', item.kind);
  return h(
    'div',
    { class: 'pln-actions' },
    kind?.canStart &&
      act('pln-act-start', 'Start agent', () => startFrom(ctx, item, close), 'primary'),
    act('pln-act-insert', 'Insert', () => {
      close();
      ctx.insert(item.kind, item.id);
    }),
    act('pln-act-attach', 'Attach to agent…', async () => {
      const ref = await pickAgent(ctx);
      if (ref) await attach(ctx, item, ref);
      ctx.openItem(item.kind, item.id); // the picker took this sheet's place
    }),
    act('pln-act-group', 'Add to group…', async () => {
      const target = await pickTarget(ctx);
      if (target) await addTo(ctx, item, target);
      ctx.openItem(item.kind, item.id);
    }),
    extra,
  );
}
async function startFrom(ctx, item, close) {
  const { startSheet } = await import('./start.js');
  close?.();
  startSheet(ctx, item);
}

function taskFacts(ctx, task, projects, labels, now) {
  const project = projects.find((p) => p.id === task.project);
  const names = task.labels.map((id) => labels.find((l) => l.id === id)?.title || id);
  const list = task.checklist;
  return [
    line('Due', task.due && dueText(task, now)),
    line('Project', project?.title),
    line('Labels', names.join(', ')),
    line('Priority', priorityText(task.priority)),
    line('Repeats', task.repeat),
    line('Checklist', list?.total ? `${list.done} of ${list.total}` : ''),
  ];
}
function commentBox(ctx, task) {
  const text = h('textarea', {
    rows: '2',
    maxlength: String(LIMITS.comment),
    placeholder: 'Comment on this task',
    'aria-label': 'comment',
    'data-testid': 'pln-comment-text',
  });
  const why = h('p', { class: 'pln-err', role: 'status', hidden: true });
  const post = act('pln-comment-post', 'Comment', async () => {
    const checked = commentCheck(text.value);
    why.hidden = checked.ok;
    why.textContent = checked.why || '';
    if (!checked.ok) return;
    post.disabled = true;
    const sent = checked.body;
    text.value = '';
    const res = await write(ctx, () => ctx.client.commentTask(task.id, sent, 'click'));
    if (res) ctx.toast(`Commented on #${task.id}`);
    else text.value = sent.text;
    post.disabled = false;
  });
  return h('div', { class: 'pln-comment' }, text, h('div', { class: 'pln-actions' }, post), why);
}
function comments(task) {
  return task.comments.length
    ? h(
        'ul',
        { class: 'pln-comments' },
        [...task.comments].reverse().map((c) =>
          h(
            'li',
            {},
            h('small', {
              class: 'muted',
              text: `${c.author}${c.at ? ' · ' + dayLabel(dayKey(toS(c.at))) + ' ' + clock(toS(c.at)) : ''}`,
            }),
            h('div', { class: 'pln-desc', text: c.text }),
          ),
        ),
      )
    : null;
}

async function loadTask(ctx, id, close) {
  await ctx.loadStatus();
  const [answer, listed] = await Promise.all([
    ctx.client.task(id, { comments: 5 }),
    // the names of the projects and labels come with any list answer
    ctx.client.tasks({ limit: 1 }).catch(() => ({})),
  ]);
  if (answer.configured === false) return h('p', { class: 'muted', text: answer.hint });
  const task = answer.task,
    item = { kind: 'task', id: task.id, title: task.title },
    can = answer.can,
    now = Date.now() / 1000;
  const extra = [
    can.edit &&
      act('pln-act-edit', 'Edit', async () => {
        const { taskForm } = await import('./forms.js');
        close();
        taskForm(ctx, { task, projects: listed.projects, labels: listed.labels });
      }),
    openLink(task.url, 'Open in source'),
  ];
  return [
    h(
      'label',
      { class: 'pln-title' },
      can.done &&
        h('input', {
          type: 'checkbox',
          checked: task.done,
          'aria-label': task.done ? 'mark not done' : 'mark done',
          onchange: (e) => toggleDone(ctx, task, e.target.checked),
        }),
      h('span', { text: `#${task.id} ${task.title || '(no title)'}` }),
    ),
    ...taskFacts(ctx, task, listed.projects || [], listed.labels || [], now),
    agentsRow(ctx, item, answer.agents),
    pinsRow(ctx, item, answer.pins),
    block(task.description),
    line('Related', task.related.map((r) => `#${r.id} ${r.title}`).join(', ')),
    line('Attachments', task.attachments.map((a) => a.name).join(', ')),
    comments(task),
    can.comment && commentBox(ctx, task),
    itemActions(ctx, item, close, extra),
  ];
}
export const openTask = (ctx, id) =>
  itemSheet(ctx, 'Task', 'pln-task-sheet', (close) => loadTask(ctx, id, close));

export function whenText(event) {
  if (event.all_day) {
    const first = event.start.slice(0, 10),
      last = addDays(event.end.slice(0, 10), -1);
    return last > first ? `${dayLabel(first)} to ${dayLabel(last)}` : dayLabel(first);
  }
  const a = toS(event.start),
    b = toS(event.end);
  const to = dayKey(a) === dayKey(b) ? clock(b) : `${dayLabel(dayKey(b))} ${clock(b)}`;
  return `${dayLabel(dayKey(a))} ${clock(a)}–${to}`;
}
function people(event) {
  const who = (p) => p.name || p.email;
  const organizer = event.organizer ? line('Organizer', who(event.organizer)) : null;
  const rows = event.attendees.map((p) =>
    h('li', { text: p.partstat ? `${who(p)}: ${p.partstat}` : who(p) }),
  );
  return [organizer, rows.length ? h('ul', { class: 'pln-people' }, rows) : null];
}
async function loadEvent(ctx, id, close) {
  await ctx.loadStatus();
  const answer = await ctx.client.event(id);
  if (answer.configured === false) return h('p', { class: 'muted', text: answer.hint });
  const event = answer.event,
    item = { kind: 'event', id: event.id, seriesId: event.series, title: event.title },
    can = answer.can;
  const day = event.start.slice(0, 10);
  const listed = await ctx.client
    .calendar({ from: day, to: addDays(day, 2) })
    .catch(() => ({ calendars: [] }));
  const calendar = listed.calendars?.find((c) => c.id === event.cal);
  const here = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const extra = [
    can.edit &&
      act('pln-act-edit', 'Edit', async () => {
        const { eventForm } = await import('./forms.js');
        close();
        eventForm(ctx, { event, calendars: listed.calendars });
      }),
    can.delete &&
      act(
        'pln-act-delete',
        'Delete',
        () => {
          close(); // first: the sheet would ask again for what is being deleted
          deleteEvent(ctx, event);
        },
        'danger',
      ),
  ];
  return [
    h('p', { class: 'pln-title' }, h('span', { text: event.title || '(no title)' })),
    line('When', whenText(event) + (event.tz && event.tz !== here ? ` (${event.tz})` : '')),
    line('Status', event.status !== 'confirmed' ? event.status : ''),
    calendar &&
      h(
        'p',
        { class: 'pln-fact' },
        h('i', { class: 'pln-sw', style: { '--c': safeColour(calendar.colour) } }),
        calendar.name,
      ),
    calendar?.readonly && h('p', { class: 'muted', text: 'Read-only calendar' }),
    line('Where', event.location),
    line('Repeats', event.recurring ? event.rrule_text || 'yes' : ''),
    agentsRow(ctx, item, answer.agents),
    pinsRow(ctx, item, answer.pins),
    block(event.description),
    ...people(event),
    openLink(event.conference, 'Open the call'),
    openLink(event.url, 'Open in source'),
    itemActions(ctx, item, close, extra),
  ];
}
export const openEvent = (ctx, id) =>
  itemSheet(ctx, 'Event', 'pln-event-sheet', (close) => loadEvent(ctx, id, close));
