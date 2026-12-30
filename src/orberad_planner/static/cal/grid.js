// The day and week grid: the hours, a column a day, the all-day lanes and the now line.
import { dayLabel, dayLen, dayStart, eventsByDay } from '../lib/time.js';
import { hm, slotAt } from '../lib/writes.js';
import { h } from '../page/dom.js';
import { chip } from './chip.js';
import { layoutDay, percent } from './layout.js';

const HOURS = 24;

function timedChip(v, s) {
  const el = chip(v, s, 'pln-cal-timed');
  el.style.setProperty('top', percent(s.top));
  el.style.setProperty('height', percent(s.height));
  el.style.setProperty('left', percent(s.left));
  el.style.setProperty('width', percent(s.width));
  if (s.height < 0.03) el.classList.add('pln-short'); // under three quarters: one line
  if (s.ends && el.dataset.movable !== undefined)
    el.append(
      h('i', { class: 'pln-cal-handle', 'data-testid': 'pln-cal-handle', title: 'Resize' }),
    );
  return el;
}

/** A click on an empty spot of a column: that half hour, one hour long, with a ghost block until
 *  the form closes. */
function newInColumn(v, day, col, y) {
  if (!v.canAdd()) return;
  const r = col.getBoundingClientRect();
  const slot = slotAt(((y - r.top) / r.height) * 1440);
  const secs = (t) => (+t.slice(0, 2) * 60 + +t.slice(3)) * 60;
  const len = dayLen(day),
    a = secs(slot.start),
    b = Math.min(len, secs(slot.end));
  const ghost = h('div', {
    class: 'pln-cal-ghost',
    'aria-hidden': 'true',
    style: { top: percent(a / len), height: percent((b - a) / len) },
  });
  col.append(ghost);
  v.newEvent(day, { slot, onClose: () => ghost.remove() });
}

function column(v, day, spans, today) {
  const col = h('div', {
    class: 'pln-cal-col' + (day === today ? ' pln-today' : ''),
    dataset: { day, from: new Date(dayStart(day) * 1000).toISOString() },
    onclick: (e) => {
      if (e.target === e.currentTarget) newInColumn(v, day, e.currentTarget, e.clientY);
    },
  });
  const timed = spans.filter((s) => !s.allDay);
  col.append(...layoutDay(timed, day).map((s) => timedChip(v, s)));
  if (day === today)
    col.append(
      h('i', {
        class: 'pln-cal-now',
        'aria-hidden': 'true',
        style: { top: percent((Date.now() / 1000 - dayStart(day)) / dayLen(day)) },
      }),
    );
  return col;
}
const lane = (v, day, spans) =>
  h(
    'div',
    {
      class: 'pln-cal-ad',
      dataset: { day },
      onclick: (e) => {
        if (e.target === e.currentTarget && v.canAdd()) v.newEvent(day, { allDay: true });
      },
    },
    spans.filter((s) => s.allDay).map((s) => chip(v, s, 'pln-cal-allday')),
  );

export function weekGrid(v, keys, events, today) {
  const by = eventsByDay(events, keys);
  const hours = h(
    'div',
    { class: 'pln-cal-hours' },
    Array.from({ length: HOURS }, (_, i) =>
      h('span', { style: { top: percent(i / HOURS) }, text: i ? hm(i * 60) : '' }),
    ),
  );
  return h(
    'div',
    { class: 'pln-cal-week', style: { '--n': keys.length }, 'data-testid': 'pln-cal-week' },
    h(
      'div',
      { class: 'pln-cal-top' },
      h('i'),
      keys.map((k) =>
        h('div', { class: 'pln-cal-dh' + (k === today ? ' pln-today' : ''), text: dayLabel(k) }),
      ),
      h('b', { class: 'pln-cal-adl', text: 'all day' }),
      keys.map((k) => lane(v, k, by.get(k))),
    ),
    h(
      'div',
      { class: 'pln-cal-scroll' },
      hours,
      h(
        'div',
        { class: 'pln-cal-cols' },
        keys.map((k) => column(v, k, by.get(k), today)),
      ),
    ),
  );
}
