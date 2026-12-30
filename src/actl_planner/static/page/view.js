// The Planner page: the tabs, the status line and the keys.
import { TABS } from '../lib/time.js';
import { keyAction } from '../lib/keys.js';
import { errText } from '../lib/api.js';
import { clear, debounce, h, load, save } from './dom.js';
import { mountAgenda } from './agenda.js';
import { mountTasks } from './tasks.js';
import { mountCalendar } from '../cal/view.js';

const BUILT_IN = {
  agenda: { title: 'Agenda', mount: mountAgenda, add: 'New event', source: 'calendar' },
  calendar: { title: 'Calendar', mount: mountCalendar, add: 'New event', source: 'calendar' },
  tasks: { title: 'Tasks', mount: mountTasks, add: 'New task', source: 'tasks' },
};
/** The page that is shown now, for the key commands; null while there is none. */
export let shown = null;

function tabList(ctx) {
  const extra = ctx
    .kinds()
    .filter((k) => k.tab)
    .map((k) => k.tab)
    .sort((a, b) => (a.order || 0) - (b.order || 0));
  return [...TABS.map((id) => ({ id, ...BUILT_IN[id] })), ...extra];
}

async function mountTab(ctx, page, tab) {
  const my = ++page.seq;
  page.tab?.destroy?.();
  page.tab = null;
  page.id = tab.id;
  const body = h('div', { class: 'pln-body', dataset: { tab: tab.id } });
  clear(page.holder, body);
  page.addLabel = tab.add || '';
  page.addSource = tab.source || '';
  page.add.textContent = tab.add || '';
  page.status('', false);
  try {
    if (tab.mount) page.tab = tab.mount(ctx, body, { status: page.status });
    else {
      const factory = await tab.load(); // another plugin's tab: a ViewFactory, as core's
      if (my !== page.seq) return;
      const view = factory(body, {}, { sdk: ctx.sdk, id: tab.id, status: page.status });
      page.tab = { ...view, refresh: () => view.update?.({}), key: view.keys };
    }
  } catch (error) {
    console.warn(`planner tab ${tab.id} failed`, error);
    clear(body, h('p', { class: 'pln-empty', text: errText(error) }));
  }
}

function header(ctx, page, tabs) {
  const seg = h(
    'div',
    { class: 'seg pln-tabs', role: 'radiogroup', 'aria-label': 'view' },
    tabs.map((t) =>
      h(
        'label',
        {},
        h('input', {
          type: 'radio',
          name: 'pln-tab',
          value: t.id,
          'data-testid': 'pln-tab-' + t.id,
          onchange: () => page.show(t.id),
        }),
        h('span', { text: t.title }),
      ),
    ),
  );
  page.stamp = h('span', { class: 'pln-stamp', 'data-testid': 'pln-stamp', role: 'status' });
  /** `bare`: no source is connected, so there is nothing to add to. */
  // offered only where the source takes new ones; another plugin's tab decides for itself
  page.showAdd = () => {
    const refused = page.addSource && !ctx.offers(page.addSource, 'add');
    page.add.hidden = !!(page.bare || !page.addLabel || refused);
  };
  page.status = (text, stale, bare = false) => {
    page.bare = bare;
    page.showAdd();
    page.stamp.textContent = text;
    page.stamp.classList.toggle('pln-stale', !!stale);
  };
  page.add = h('button', {
    type: 'button',
    class: 'btn primary pln-add',
    'data-testid': 'pln-new',
    onclick: () => create(page),
  });
  const again = h('button', {
    type: 'button',
    class: 'btn icon-btn quiet',
    'aria-label': 'load again',
    'data-testid': 'pln-refresh',
    text: '⟳',
    onclick: () => page.tab?.refresh?.(),
  });
  return h(
    'header',
    { class: 'pln-head' },
    h('h1', { text: 'Planner' }),
    seg,
    h('div', { class: 'pln-head-side' }, page.stamp, again, page.add),
  );
}

const create = (page) => (page.add.hidden ? undefined : page.tab?.create?.());

// ---- keys --------------------------------------------------------------------------------------
const rows = (page) =>
  [...page.holder.querySelectorAll('[data-row]')].filter((el) => el.getClientRects().length);
function selected(page) {
  const focused = document.activeElement?.closest?.('[data-row]');
  if (focused && page.holder.contains(focused)) return focused;
  return page.holder.querySelector('[data-row].pln-sel');
}
function step(page, n) {
  const all = rows(page);
  if (!all.length) return;
  const at = all.indexOf(selected(page));
  const next =
    all[at < 0 ? (n > 0 ? 0 : all.length - 1) : Math.max(0, Math.min(all.length - 1, at + n))];
  page.holder.querySelectorAll('.pln-sel').forEach((el) => el.classList.remove('pln-sel'));
  next.classList.add('pln-sel');
  (next.querySelector('.pln-main') || next).focus();
  next.scrollIntoView({ block: 'nearest' });
}
function act(ctx, page, action) {
  const item = selected(page)?.plnItem;
  switch (action.type) {
    case 'tab': {
      const at = page.tabs.findIndex((t) => t.id === page.id);
      return page.show(page.tabs[(at + action.n + page.tabs.length) % page.tabs.length].id);
    }
    case 'row':
      return step(page, action.n);
    case 'new':
      return create(page);
    case 'undo':
      return ctx.sdk.services.get('core.undo', '>=1,<2')?.runLast();
    case 'open':
    case 'edit':
    case 'start':
    case 'insert':
    case 'done':
      return item?.[action.type]?.();
    default:
      return page.tab?.key?.(action);
  }
}

/** The ViewFactory of the page. */
export const createPlanner = (ctx) => (el) => {
  const page = { seq: 0, tab: null, id: '', tabs: tabList(ctx) };
  page.holder = h('div', { class: 'pln-holder' });
  const root = h(
    'div',
    { class: 'pln', 'data-testid': 'pln' },
    header(ctx, page, page.tabs),
    page.holder,
  );
  page.show = (id) => {
    const tab = page.tabs.find((t) => t.id === id) || page.tabs[0];
    for (const radio of root.querySelectorAll('[name="pln-tab"]'))
      radio.checked = radio.value === tab.id;
    if (tab.id === page.id) return;
    save('view', tab.id);
    mountTab(ctx, page, tab);
  };
  page.run = (key) => {
    const action = keyAction(key, { tab: page.id });
    if (action) act(ctx, page, action);
  };
  page.el = root;
  el.append(root);
  // a write here and the server's own frame for it come close together: one reload
  const reload = debounce(() => page.tab?.refresh?.(), 300);
  const off = ctx.sdk.events.on('x.planner.changed', reload);
  ctx
    .loadStatus(true)
    .then(() => page.showAdd())
    .catch(() => {});
  page.show(load('view', 'agenda'));
  shown = page;
  return {
    update() {},
    focus: () => root.querySelector('[name="pln-tab"]:checked')?.focus(),
    destroy() {
      page.seq++;
      page.tab?.destroy?.();
      reload.cancel();
      off();
      root.remove();
      if (shown === page) shown = null;
    },
  };
};
