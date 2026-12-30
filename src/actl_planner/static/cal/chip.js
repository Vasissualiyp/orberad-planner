// One event of the grid: the calendar's colour and letter, the time, the title.
import { clock } from '../lib/time.js';
import { h, safeColour } from '../page/dom.js';
import { openEvent } from '../page/sheets.js';

export function chip(v, s, cls = '') {
  const { ctx } = v;
  const event = s.e;
  const calendar = v.calendars.get(event.cal) || { colour: '', letter: '?' };
  const agents = v.data.agents[`event:${event.id}`] || [];
  const movable = v.movable(event);
  const title = event.title || '(no title)';
  const el = h(
    'button',
    {
      type: 'button',
      class: `pln-cal-ev ${cls}${event.status === 'cancelled' ? ' pln-cancelled' : ''}`,
      style: { '--c': safeColour(calendar.colour) || 'var(--accent)' },
      title: event.location ? `${title} · ${event.location}` : title,
      dataset: { row: `event:${event.id}`, id: event.id, testid: 'pln-cal-event' },
      'aria-label': `${title}, ${calendar.name || event.cal}`,
    },
    h('b', { text: calendar.letter }),
    !s.allDay && h('small', { text: clock(s.a) }),
    h('span', { class: 'pln-cal-title', text: title }),
    agents.length > 0 &&
      h('i', { class: 'dot', dataset: { word: agents[0].state }, title: ctx.agentName(agents[0]) }),
  );
  if (movable) el.dataset.movable = '';
  else ctx.drag(el, 'event', event.id, title, event.series); // a movable chip is the move controller's
  const open = () => openEvent(ctx, event.id);
  el.addEventListener('click', (e) => {
    v.select(event.id);
    if (e.shiftKey) ctx.insert('event', event.id);
    else open();
  });
  el.plnItem = {
    kind: 'event',
    id: event.id,
    open,
    edit: open,
    insert: () => ctx.insert('event', event.id),
    start: async () =>
      (await import('../page/start.js')).startSheet(ctx, {
        kind: 'event',
        id: event.id,
        seriesId: event.series,
        title: event.title,
      }),
  };
  return el;
}
