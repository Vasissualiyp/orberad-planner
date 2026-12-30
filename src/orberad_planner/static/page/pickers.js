// Pickers: an agent, a group or project, a task or event. Each resolves to the choice or null.
import { addDays, dayKey, dayStart, span, dayLabel, clock } from '../lib/time.js';
import { clear, debounce, h } from './dom.js';
import { stateWord } from '../lib/words.js';

/** A sheet with a list of choices. -> {sheet, done(value)} */
function choose(ctx, title, content) {
  let resolve = null;
  const result = new Promise((r) => (resolve = r));
  let sheet = null;
  let open = true;
  const done = (value) => {
    if (!open) return;
    open = false;
    sheet.close();
    resolve(value);
  };
  sheet = ctx.sdk.ui.sheet(title, content, { onClose: () => done(null) });
  return { result, done };
}
const row = (label, small, onclick, extra = {}) =>
  h(
    'button',
    { type: 'button', class: 'pln-pick', onclick, ...extra },
    h('span', { text: label }),
    h('small', { class: 'muted', text: small }),
  );

const RANK = { needs_permission: 0, waiting_input: 1, error: 2, done: 3, working: 4 };
export function liveCards(sdk) {
  return Object.values(sdk.state.get().fleet?.cards || {})
    .filter((c) => c.main && !c.dismissed && c.state !== 'dead')
    .sort((a, b) => (RANK[a.state] ?? 9) - (RANK[b.state] ?? 9) || a.sid.localeCompare(b.sid));
}

export function pickAgent(ctx, title = 'Attach to agent') {
  const list = h('div', { class: 'pln-picks', 'data-testid': 'pln-agent-pick' });
  const { result, done } = choose(ctx, title, list);
  const cards = liveCards(ctx.sdk);
  clear(
    list,
    cards.map((c) =>
      row(c.name || c.title || c.sid, `${c.sid} · ${c.kind} · ${stateWord(c)}`, () => done(c.ref), {
        dataset: { agent: c.ref },
      }),
    ),
    !cards.length && h('p', { class: 'muted', text: 'No agents are running.' }),
  );
  return result;
}

export function pickTarget(ctx, { title = 'Add to group', except = '' } = {}) {
  const list = h('div', { class: 'pln-picks', 'data-testid': 'pln-target-pick' });
  const { result, done } = choose(ctx, title, list);
  const found = ctx.targets().filter((t) => t.id !== except);
  clear(
    list,
    found.map((t) => row(t.name, t.type, () => done(t.id), { dataset: { target: t.id } })),
    !found.length && h('p', { class: 'muted', text: 'There are no groups yet.' }),
  );
  return result;
}

/** A task or an event of this week, found by words. -> {kind, id} | null */
export function pickItem(ctx) {
  const input = h('input', { type: 'search', placeholder: 'Search', 'aria-label': 'search' });
  input.dataset.autofocus = '';
  const list = h('div', { class: 'pln-picks' });
  const box = h('div', { 'data-testid': 'pln-item-pick' }, input, list);
  const { result, done } = choose(ctx, 'Task or event', box);
  let events = [];
  let seq = 0;
  const show = async () => {
    const q = input.value.trim();
    const my = ++seq;
    const found = await ctx.client.tasks({ q, limit: 50 }).catch(() => null);
    if (my !== seq) return;
    const tasks = found?.tasks || [];
    const match = events.filter((e) => e.title.toLowerCase().includes(q.toLowerCase()));
    clear(
      list,
      tasks.map((t) =>
        row(t.title || '(no title)', `task ${t.id}`, () => done({ kind: 'task', id: t.id })),
      ),
      match.map((e) => {
        const s = span(e);
        const when = s.allDay
          ? dayLabel(s.days?.[0] || dayKey(s.a))
          : `${dayLabel(dayKey(s.a))} ${clock(s.a)}`;
        return row(e.title || '(no title)', `event, ${when}`, () =>
          done({ kind: 'event', id: e.id }),
        );
      }),
      !tasks.length && !match.length && h('p', { class: 'muted', text: 'Nothing matches.' }),
    );
  };
  input.addEventListener('input', debounce(show, 250));
  const today = dayKey(Date.now() / 1000);
  ctx.client
    .calendar({
      from: new Date(dayStart(today) * 1000).toISOString(),
      to: new Date(dayStart(addDays(today, 7)) * 1000).toISOString(),
    })
    .then((answer) => (events = answer.events || []))
    .catch(() => {})
    .then(show);
  return result;
}
