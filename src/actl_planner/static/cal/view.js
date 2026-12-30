// Calendar: day, week and month as a CSS grid. Colours come from the calendar (its own, else the
// 12-entry palette) and every calendar has a letter: colour is never the only cue.
import { errText } from '../lib/api.js';
import {
  CAL_VIEWS,
  addDays,
  colourFor,
  dayKey,
  dayStart,
  letterFor,
  rangeLabel,
  rangeOf,
  statusText,
  stepKey,
  weekDays,
  weekStartOf,
} from '../lib/time.js';
import { editable, moveBody, moveText, resizeText } from '../lib/writes.js';
import { calendarsSheet } from '../page/calendars.js';
import { clear, h, load, save } from '../page/dom.js';
import { askScope, write } from '../page/actions.js';
import { eventForm, offerEventUndo } from '../page/forms.js';
import { weekGrid } from './grid.js';
import { monthView } from './month.js';
import { install } from './move.js';
import { label } from './movelogic.js';

const narrow = () => matchMedia('(max-width: 599px)').matches;
const views = () => (narrow() ? ['day', 'month'] : CAL_VIEWS);
const iso = (key) => new Date(dayStart(key) * 1000).toISOString().replace('.000Z', 'Z');
const word = (view) => view[0].toUpperCase() + view.slice(1);

/** The state of the tab, and what the grid and the chips ask of it. */
function makeView(ctx, status) {
  const stored = load('calview', narrow() ? 'day' : 'week');
  const v = {
    ctx,
    status,
    view: views().includes(stored) ? stored : views()[0],
    key: dayKey(Date.now() / 1000),
    data: null,
    shown: '', // the view and day that `data` was fetched for
    error: '',
    seq: 0,
    calendars: new Map(),
    selected: '',
    scrolled: '',
    phone: narrow,
  };
  v.weekStart = () => weekStartOf(ctx.status?.settings);
  v.hidden = () => load('hidden', null) ?? ctx.status?.settings.hidden_calendars ?? [];
  v.canAdd = () => ctx.offers('calendar', 'add');
  v.movable = (event) =>
    ctx.offers('calendar', 'edit') && editable(event, v.calendars.get(event.cal));
  v.newEvent = (day, opts) => eventForm(ctx, { day, calendars: v.data?.calendars || [], ...opts });
  v.select = (id) => {
    v.selected = id;
    mark(v);
  };
  v.openDay = (day) => {
    v.key = day;
    setView(v, 'day');
  };
  return v;
}
/** The selected event carries the resize handle on a touch screen. */
function mark(v) {
  for (const el of v.body.querySelectorAll('.pln-cal-ev'))
    el.classList.toggle('pln-sel', el.dataset.id === v.selected);
}

/**
 * Another range or view is drawn at once with the events already known, so that the old grid never
 * stands under the new title; if the answer takes longer, the status line says so.
 */
function showNext(v, my, wanted) {
  v.label.textContent = rangeLabel(v.view, v.key, v.weekStart());
  if (!v.data || v.shown === wanted) return;
  draw(v);
  v.body.setAttribute('aria-busy', 'true');
  const bare = v.data.configured === false;
  setTimeout(
    () => my === v.seq && v.body.hasAttribute('aria-busy') && v.status('Loading…', false, bare),
    250,
  );
}

async function fetchRange(v) {
  const my = ++v.seq;
  const wanted = `${v.view}/${v.key}`;
  showNext(v, my, wanted);
  try {
    await v.ctx.loadStatus();
    const r = rangeOf(v.view, v.key, v.weekStart());
    const data = await v.ctx.client.calendar({ from: iso(r.from), to: iso(r.to) });
    if (my !== v.seq) return;
    v.data = data;
    v.shown = wanted;
    v.error = '';
  } catch (error) {
    if (my !== v.seq) return;
    v.error = errText(error);
    if (v.shown !== wanted) v.data = null; // an empty grid would say "no events"
  }
  v.body.removeAttribute('aria-busy');
  draw(v);
}

const today = () => dayKey(Date.now() / 1000);
function draw(v) {
  // an event is being held: drawing now would pull it from under the pointer
  if (v.pointer?.busy()) return void (v.late = true);
  v.late = false;
  const data = v.data;
  const bare = data?.configured === false;
  v.status(v.error || statusText(data), !!v.error || !!data?.stale, bare);
  v.head.hidden = bare;
  v.label.textContent = rangeLabel(v.view, v.key, v.weekStart());
  for (const b of v.seg.children) b.setAttribute('aria-pressed', String(b.dataset.v === v.view));
  if (!data) return clear(v.body, h('p', { class: 'pln-empty', text: v.error || 'Loading…' }));
  if (data.configured === false)
    return clear(
      v.body,
      h('p', { class: 'pln-empty', 'data-testid': 'pln-hint', text: data.hint }),
    );
  v.calendars = new Map(
    data.calendars.map((c, i) => [c.id, { ...c, colour: colourFor(c, i), letter: letterFor(c) }]),
  );
  const hidden = v.hidden();
  const events = data.events.filter((e) => !hidden.includes(e.cal));
  const keys = v.view === 'day' ? [v.key] : weekDays(v.key, v.weekStart());
  const top = v.body.scrollTop;
  clear(
    v.body,
    data.truncated && h('p', { class: 'pln-note', text: 'Showing the first 500' }),
    v.view === 'month' ? monthView(v, events, today()) : weekGrid(v, keys, events, today()),
  );
  scroll(v, top);
  mark(v);
}
/** Open a time grid a little above the current time, once per view; later draws keep the place. */
function scroll(v, before) {
  const grid = v.body.querySelector('.pln-cal-scroll');
  if (!grid) return (v.scrolled = '');
  if (v.scrolled === v.view) return (v.body.scrollTop = before);
  if (!v.body.clientHeight) return;
  v.scrolled = v.view;
  const now = (Date.now() / 1000 - dayStart(today())) / 86400;
  v.body.scrollTop = Math.max(0, now * grid.offsetHeight - v.body.clientHeight / 3);
}

function setView(v, view) {
  if (!views().includes(view)) return;
  v.view = view;
  save('calview', view);
  fetchRange(v);
}
function step(v, n) {
  v.key = n ? stepKey(v.view, v.key, n) : today();
  fetchRange(v);
}

/** A drop or a pulled edge: show it at once, ask about a series, write, offer Undo. */
async function reschedule(v, event, moved, via, words) {
  const before = { ...event };
  Object.assign(event, { start: moved.start, end: moved.end });
  draw(v); // the chip is where it was dropped at once; a refusal puts it back (refresh)
  let scope = null;
  if (before.recurring) {
    scope = await askScope(v.ctx, 'move', before);
    if (!scope) {
      // back at once: until the refetch answers it must not sit where it was not moved to
      Object.assign(event, { start: before.start, end: before.end });
      draw(v);
      return fetchRange(v);
    }
  }
  const res = await write(v.ctx, () =>
    v.ctx.client.editEvent(before.id, moveBody(before, moved, { scope }), via),
  );
  if (res) offerEventUndo(v.ctx, res, words);
}

function filterMenu(v, at) {
  const hidden = v.hidden();
  const items = [...v.calendars.values()].map((c) => ({
    label: `${hidden.includes(c.id) ? '☐' : '☑'} ${c.letter} ${c.name}`,
    run: () => {
      save('hidden', hidden.includes(c.id) ? hidden.filter((x) => x !== c.id) : [...hidden, c.id]);
      draw(v);
    },
  }));
  if (!items.length) return;
  items.push({
    label: 'Names and colours…',
    run: () => calendarsSheet(v.ctx, [...v.calendars.values()]),
  });
  v.ctx.sdk.ui.menu(at, items, { title: 'Calendars' });
}
async function sync(v) {
  if (await write(v.ctx, () => v.ctx.client.sync('click'))) v.ctx.toast('Calendar synced');
}

function toolbar(v) {
  const button = (testid, text, label_, onclick) =>
    h('button', {
      type: 'button',
      class: 'btn',
      'data-testid': testid,
      'aria-label': label_,
      text,
      onclick,
    });
  v.label = h('b', { class: 'pln-cal-label', 'data-testid': 'pln-cal-label' });
  v.seg = h(
    'div',
    { class: 'seg pln-cal-views', role: 'group', 'aria-label': 'calendar view' },
    views().map((name) =>
      h('button', {
        type: 'button',
        class: 'btn',
        dataset: { v: name, testid: 'pln-cal-' + name },
        text: word(name),
        onclick: () => setView(v, name),
      }),
    ),
  );
  return h(
    'div',
    { class: 'pln-cal-head' },
    h(
      'div',
      { class: 'pln-cal-nav' },
      button('pln-cal-prev', '◀', 'Previous', () => step(v, -1)),
      button('pln-cal-today', 'Today', 'Today', () => step(v, 0)),
      button('pln-cal-next', '▶', 'Next', () => step(v, 1)),
    ),
    v.label,
    v.seg,
    button('pln-cal-filter', 'Calendars ▾', 'Calendars', (e) => filterMenu(v, e.currentTarget)),
    h('button', {
      type: 'button',
      class: 'btn',
      'data-testid': 'pln-cal-sync',
      text: 'Sync',
      onclick: () => sync(v),
    }),
  );
}

function controller(v) {
  return install(v.body, {
    find: (id) => v.data?.events.find((e) => e.id === id) || null,
    // after the release and whatever it does, show what came meanwhile
    idle: () => setTimeout(() => v.late && draw(v), 0),
    onMove: (event, moved, via) => reschedule(v, event, moved, via, moveText(label(moved))),
    onResize: (event, moved, via) => reschedule(v, event, moved, via, resizeText(label(moved))),
    // leaving the calendar hands the chip to the shell's drag
    handoff: (event, pointer) =>
      v.ctx.sdk.dnd.start(
        'event',
        { id: event.id, label: event.title || event.id, seriesId: event.series || undefined },
        pointer,
      ),
  });
}

function keyed(v, action) {
  if (action.type === 'calview') setView(v, action.view);
  else if (action.type === 'step') step(v, action.n);
  else if (action.type === 'today') step(v, 0);
}
/** The minute passes: only the now line moves. */
function tick(v) {
  const line = v.body.querySelector('.pln-cal-now');
  if (!line) return;
  const day = today();
  line.style.setProperty(
    'top',
    `${((Date.now() / 1000 - dayStart(day)) / (dayStart(addDays(day, 1)) - dayStart(day))) * 100}%`,
  );
}

/** Mount the Calendar tab into `root`. -> {refresh, destroy, create, key} */
export function mountCalendar(ctx, root, { status }) {
  const v = makeView(ctx, status);
  const head = (v.head = toolbar(v));
  v.body = h('div', { class: 'pln-cal-body', 'data-testid': 'pln-cal-body' });
  clear(root, h('div', { class: 'pln-cal', 'data-testid': 'pln-calendar' }, head, v.body));
  v.pointer = controller(v);
  draw(v);
  fetchRange(v);
  const timer = setInterval(() => tick(v), 60_000);
  return {
    refresh: () => fetchRange(v),
    destroy() {
      v.seq++;
      clearInterval(timer);
      v.pointer.remove();
    },
    create: () => v.newEvent(v.view === 'month' ? today() : v.key, {}),
    key: (action) => keyed(v, action),
  };
}
