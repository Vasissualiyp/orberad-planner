// Agenda: today and the days after it, events and due tasks, with "now" marked.
import { errText, zone } from '../lib/api.js';
import { buildAgenda } from '../lib/agenda.js';
import { addDays, clock, dayKey, dayStart, statusText } from '../lib/time.js';
import { sortTasks } from '../lib/tasks.js';
import { clear, h, load } from './dom.js';
import { select } from './fields.js';
import { eventRow, taskRow } from './rows.js';
import { eventForm } from './forms.js';

const OVERDUE_OPEN = 5;
const NEEDS_SHOWN = 4;
const iso = (t) => new Date(t * 1000).toISOString().replace('.000Z', 'Z');

async function fetchAgenda(ctx, state) {
  const my = ++state.seq;
  try {
    const status = await ctx.loadStatus();
    const today = dayKey(Date.now() / 1000);
    const days = status.settings.agenda_days;
    const from = dayStart(today),
      to = dayStart(addDays(today, days));
    const answer = await ctx.client.agenda({ from: iso(from), to: iso(to), tz: zone() });
    if (my !== state.seq) return;
    Object.assign(state, { data: answer, from, to, error: '' });
  } catch (error) {
    if (my !== state.seq) return;
    state.error = errText(error);
  }
  draw(ctx, state);
}

/** Is the item pinned to the group, or has one of its agents there? */
function inGroup(ctx, data, key, group) {
  if (data.pins[key]?.includes(group)) return true;
  const cards = ctx.sdk.state.get().fleet?.cards || {};
  return (data.agents[key] || []).some((a) =>
    [cards[a.ref]?.group_id, cards[a.ref]?.project_id].includes(group),
  );
}
function visible(ctx, state) {
  const data = state.data,
    group = state.group.value;
  const keep = (kind) => (item) =>
    !group ||
    inGroup(ctx, data, `${kind}:${item.id}`, group) ||
    !!data.pins[`${kind}:${item.series}`]?.includes(group);
  const hidden = load('hidden', null) ?? ctx.status.settings.hidden_calendars;
  return {
    events: data.events.filter(keep('event')).filter((e) => !hidden.includes(e.cal)),
    due: data.due.filter(keep('task')),
    overdue: data.overdue.filter(keep('task')),
  };
}

function dayNode(ctx, state, day) {
  const data = state.data,
    now = Date.now() / 1000;
  const rows = day.items.map((it) => {
    if (it.type === 'now')
      return h(
        'li',
        { class: 'pln-now', 'data-testid': 'pln-now' },
        h('span', { text: clock(it.t) }),
      );
    if (it.type === 'task')
      return taskRow(ctx, withLinks(data, it.task), { now, labels: data.labels });
    return eventRow(
      ctx,
      { event: it.event, a: it.a, b: it.b, allDay: it.type === 'allday' },
      { calendars: data.calendars, agents: data.agents[`event:${it.event.id}`] || [] },
    );
  });
  return h(
    'section',
    { class: 'pln-section', dataset: { day: day.day } },
    h('h2', { text: day.label }),
    h('ul', { class: 'pln-rows' }, rows),
  );
}
const withLinks = (data, task) => ({ ...task, agents: data.agents[`task:${task.id}`] || [] });
function overdueNode(ctx, state, tasks) {
  if (!tasks.length) return null;
  const now = Date.now() / 1000;
  const list = h(
    'ul',
    { class: 'pln-rows' },
    sortTasks(tasks).map((t) =>
      taskRow(ctx, withLinks(state.data, t), { now, labels: state.data.labels }),
    ),
  );
  return h(
    'details',
    { class: 'pln-section pln-overdue', open: tasks.length <= OVERDUE_OPEN ? '' : null },
    h('summary', { text: `Overdue (${tasks.length})` }),
    list,
  );
}
function needsNode(ctx, chips) {
  if (!chips.length) return null;
  return h(
    'div',
    { class: 'pln-needs', 'data-testid': 'pln-needs' },
    h('span', { class: 'muted', text: 'Needs you' }),
    chips.slice(0, NEEDS_SHOWN).map(ctx.chip),
    chips.length > NEEDS_SHOWN &&
      h('button', {
        type: 'button',
        class: 'btn quiet',
        text: `+${chips.length - NEEDS_SHOWN} in Inbox`,
        onclick: () => ctx.sdk.nav.go('/app/inbox'),
      }),
  );
}

function draw(ctx, state) {
  const data = state.data;
  const bare = data?.configured === false;
  state.status(state.error || statusText(data), !!state.error || !!data?.stale, bare);
  if (!data)
    return clear(state.list, h('p', { class: 'pln-empty', text: state.error || 'Loading…' }));
  const targets = ctx.targets();
  const chosen = state.group.value;
  clear(
    state.group,
    [{ id: '', name: 'All groups' }, ...targets].map((t) =>
      h('option', { value: t.id, text: t.name }),
    ),
  );
  state.group.value = chosen;
  state.group.hidden = bare || !targets.length;
  if (data.configured === false)
    return clear(
      state.list,
      h('p', { class: 'pln-empty', 'data-testid': 'pln-hint', text: data.hint }),
    );
  const shown = visible(ctx, state);
  const days = buildAgenda({ ...shown, from: state.from, to: state.to, now: Date.now() / 1000 });
  const empty = !days.some((d) => d.items.some((i) => i.type !== 'now'));
  const hints = data.missing.map((kind) =>
    h('p', {
      class: 'pln-empty',
      'data-testid': 'pln-hint',
      text: ctx.status.sources[kind]?.hint || data.hint,
    }),
  );
  clear(
    state.list,
    needsNode(ctx, data.needs_you),
    hints,
    overdueNode(ctx, state, shown.overdue),
    days.map((day) => dayNode(ctx, state, day)),
    empty && h('p', { class: 'pln-empty', text: 'Nothing is planned for these days.' }),
  );
}

/** Mount the Agenda tab into `root`. -> {refresh, destroy, create} */
export function mountAgenda(ctx, root, { status }) {
  const state = { data: null, error: '', seq: 0, status };
  state.group = select('group', [['', 'All groups']], '');
  state.group.hidden = true;
  state.group.addEventListener('change', () => draw(ctx, state));
  state.list = h('div', { class: 'pln-list', 'data-testid': 'pln-agenda' });
  clear(root, h('div', { class: 'pln-filters' }, state.group), state.list);
  draw(ctx, state);
  fetchAgenda(ctx, state);
  const timer = setInterval(() => state.data && draw(ctx, state), 60_000); // the now line moves
  return {
    refresh: () => fetchAgenda(ctx, state),
    destroy: () => clearInterval(timer),
    create: () => eventForm(ctx, { calendars: state.data?.calendars || [] }),
  };
}
