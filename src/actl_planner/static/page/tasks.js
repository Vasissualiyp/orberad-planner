// Tasks: the filter bar and the list, grouped by the source's project.
import { errText } from '../lib/api.js';
import { DUE_FILTERS, filterTasks, groupByProject } from '../lib/tasks.js';
import { statusText } from '../lib/time.js';
import { clear, debounce, h, load, safeColour, save } from './dom.js';
import { select } from './fields.js';
import { taskRow } from './rows.js';
import { taskForm } from './forms.js';

const DUE_WORDS = {
  any: 'Any date',
  overdue: 'Overdue',
  today: 'Today',
  '7d': '7 days',
  none: 'No date',
};
const LIMIT = 300;

function bar(state) {
  const q = h('input', {
    type: 'search',
    class: 'pln-q',
    placeholder: 'Search tasks',
    'aria-label': 'search tasks',
    value: state.f.q || '',
  });
  const box = (name, label) =>
    h(
      'label',
      { class: 'pln-check' },
      h('input', { type: 'checkbox', name, checked: !!state.f[name] }),
      h('span', { text: label }),
    );
  const els = {
    q,
    project: select('project', [], ''),
    label: select('label', [], ''),
    due: select(
      'due',
      DUE_FILTERS.map((v) => [v, DUE_WORDS[v]]),
      state.f.due || 'any',
    ),
    group: select('group', [], ''),
    linked: box('linked', 'Linked to agents'),
    done: box('done', 'Done'),
  };
  const rest = h(
    'div',
    { class: 'pln-filters-rest' },
    els.project,
    els.label,
    els.due,
    els.group,
    els.linked,
    els.done,
  );
  const fold = h('button', {
    type: 'button',
    class: 'btn pln-fold',
    'data-testid': 'pln-filters',
    'aria-expanded': 'false',
    text: 'Filters',
    onclick: () => {
      const open = rest.classList.toggle('pln-open');
      fold.setAttribute('aria-expanded', String(open));
    },
  });
  return { els, el: h('div', { class: 'pln-filters' }, q, fold, rest) };
}
function options(sel, first, rows, value) {
  clear(
    sel,
    [['', first], ...rows].map(([v, text]) => h('option', { value: v, text })),
  );
  sel.value = rows.some(([v]) => v === value) ? value : '';
}
function fillSelects(ctx, state) {
  const { els } = state.bar;
  options(
    els.project,
    'All projects',
    (state.data?.projects || []).filter((p) => !p.archived).map((p) => [p.id, p.title]),
    state.f.project,
  );
  options(
    els.label,
    'All labels',
    (state.data?.labels || []).map((l) => [l.id, l.title]),
    state.f.label,
  );
  options(
    els.group,
    'All groups',
    ctx.targets().map((t) => [t.id, t.name]),
    state.f.group,
  );
}

const query = (f, cursor) => ({
  q: f.q || '',
  project: f.project || '',
  label: f.label || '',
  due: f.due && f.due !== 'any' ? f.due : '',
  group: f.group || '',
  linked: f.linked ? 1 : '',
  done: f.done ? 1 : '',
  limit: LIMIT,
  cursor: cursor || '',
});
async function fetchTasks(ctx, state, { more = false } = {}) {
  const my = ++state.seq;
  try {
    const answer = await ctx.client.tasks(query(state.f, more ? state.data?.next : ''));
    if (my !== state.seq) return;
    if (more) answer.tasks = [...state.data.tasks, ...answer.tasks];
    state.data = answer;
    state.error = '';
  } catch (error) {
    if (my !== state.seq) return;
    state.error = errText(error);
  }
  draw(ctx, state);
}

function emptyText(state) {
  const f = state.f;
  const filtered = f.q || f.project || f.label || f.group || f.linked || (f.due && f.due !== 'any');
  return filtered ? 'No task matches these filters.' : 'No tasks. Well done.';
}
function draw(ctx, state) {
  const data = state.data;
  const bare = data?.configured === false;
  state.status(state.error || statusText(data), !!state.error || !!data?.stale, bare);
  state.bar.el.hidden = bare;
  if (!data)
    return clear(state.list, h('p', { class: 'pln-empty', text: state.error || 'Loading…' }));
  if (data.configured === false)
    return clear(
      state.list,
      h('p', { class: 'pln-empty', 'data-testid': 'pln-hint', text: data.hint }),
    );
  fillSelects(ctx, state);
  const now = Date.now() / 1000;
  const list = filterTasks(data.tasks, { q: state.f.q, done: state.f.done }, now);
  const groups = groupByProject(list, data.projects);
  const opts = { now, labels: data.labels, projects: data.projects };
  clear(
    state.list,
    !list.length && h('p', { class: 'pln-empty', text: emptyText(state) }),
    groups.map((g) =>
      h(
        'section',
        { class: 'pln-section' },
        h(
          'h2',
          {},
          h('i', { class: 'pln-sw', style: { '--c': safeColour(g.colour) || 'var(--muted)' } }),
          g.title,
          h('span', { class: 'muted', text: String(g.tasks.length) }),
        ),
        h(
          'ul',
          { class: 'pln-rows' },
          g.tasks.map((t) => taskRow(ctx, t, opts)),
        ),
      ),
    ),
    data.next &&
      h('button', {
        type: 'button',
        class: 'btn pln-wide-btn',
        text: 'More',
        onclick: () => fetchTasks(ctx, state, { more: true }),
      }),
  );
}

/** Mount the Tasks tab into `root`. -> {refresh, destroy, create} */
export function mountTasks(ctx, root, { status }) {
  const state = { f: load('taskfilter', {}), data: null, error: '', seq: 0, status };
  state.bar = bar(state);
  state.list = h('div', { class: 'pln-list', 'data-testid': 'pln-tasks' });
  const again = debounce(() => fetchTasks(ctx, state), 250);
  const read = (event) => {
    const { els } = state.bar;
    const checked = (el) => el.querySelector('input').checked;
    state.f = {
      q: els.q.value,
      project: els.project.value,
      label: els.label.value,
      due: els.due.value,
      group: els.group.value,
      linked: checked(els.linked),
      done: checked(els.done),
    };
    save('taskfilter', { ...state.f, q: '' });
    draw(ctx, state);
    if (event.type === 'input' && event.target === els.q) again();
    else fetchTasks(ctx, state);
  };
  state.bar.els.q.addEventListener('input', read);
  state.bar.el.addEventListener('change', (e) => e.target !== state.bar.els.q && read(e));
  clear(root, state.bar.el, state.list);
  draw(ctx, state);
  fetchTasks(ctx, state);
  return {
    refresh: () => fetchTasks(ctx, state),
    destroy: () => again.cancel(),
    create: () => taskForm(ctx, { projects: state.data?.projects, labels: state.data?.labels }),
  };
}
