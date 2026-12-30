// The month: six weeks, three events a day and "+N more".
import { DOW, eventsByDay, monthGrid, weekday } from '../lib/time.js';
import { h } from '../page/dom.js';
import { chip } from './chip.js';

const SHOWN = 3;

function cell(v, day, list, today) {
  const toDay = () => v.openDay(day);
  return h(
    'div',
    {
      class:
        'pln-cal-cell' +
        (day === today ? ' pln-today' : '') +
        (day.slice(0, 7) !== v.key.slice(0, 7) ? ' pln-out' : ''),
      dataset: { day },
      onclick: (e) => {
        if (v.phone()) return toDay(); // the chips are too small for a finger
        if (e.target === e.currentTarget && v.canAdd())
          v.newEvent(day, { slot: { start: '09:00', end: '10:00' } });
      },
    },
    h('button', {
      type: 'button',
      class: 'pln-cal-dn',
      'aria-label': `open ${day}`,
      text: String(+day.slice(8)),
      onclick: toDay,
    }),
    list.slice(0, SHOWN).map((s) => chip(v, s, 'pln-cal-inmonth')),
    list.length > SHOWN &&
      h('button', {
        type: 'button',
        class: 'pln-cal-more',
        text: `+${list.length - SHOWN} more`,
        onclick: toDay,
      }),
  );
}

export function monthView(v, events, today) {
  const grid = monthGrid(v.key, v.weekStart()),
    keys = grid.flat(),
    by = eventsByDay(events, keys);
  return h(
    'div',
    { class: 'pln-cal-month', 'data-testid': 'pln-cal-month-grid' },
    grid[0].map((k) => h('div', { class: 'pln-cal-dow', text: DOW[weekday(k)] })),
    keys.map((k) => cell(v, k, by.get(k) || [], today)),
  );
}
