// The Today panel and the rail section: what is left of today, and how many tasks are due.
import { errText, zone } from '../lib/api.js';
import { eventsOfDay } from '../lib/agenda.js';
import { addDays, clock, dayKey, dayStart } from '../lib/time.js';
import { clear, h } from './dom.js';
import { eventRow } from './rows.js';

const MAX_TIMED = 6;
const PASSED_S = 30 * 60; // an event that ended this long ago leaves the list
const REFRESH_MS = 120_000;
const iso = (t) => new Date(t * 1000).toISOString().replace('.000Z', 'Z');

export function rows(data, now) {
  const today = dayKey(now);
  const list = eventsOfDay(data.events, today);
  return [
    ...list.filter((s) => s.allDay),
    ...list.filter((s) => !s.allDay && s.b >= now - PASSED_S).slice(0, MAX_TIMED),
  ];
}
export const dueLine = (data) => {
  const due = data.due.length,
    late = data.overdue.length;
  if (!due && !late) return 'no tasks due';
  return `⚑ ${due} due today, ${late} overdue`;
};

function body(ctx, data) {
  if (data.configured === false)
    return h('p', { class: 'pln-empty', 'data-testid': 'pln-hint', text: data.hint });
  const now = Date.now() / 1000;
  const list = rows(data, now);
  return [
    h(
      'ul',
      { class: 'pln-rows' },
      list.map((s) => {
        const el = eventRow(
          ctx,
          { event: s.e, a: s.a, b: s.b, allDay: s.allDay },
          { calendars: data.calendars },
        );
        el.classList.toggle('pln-current', !s.allDay && s.a <= now && now < s.b);
        return el;
      }),
    ),
    !list.length && h('p', { class: 'muted', text: `Nothing more today (${clock(now)})` }),
    h('button', {
      type: 'button',
      class: 'btn quiet pln-due',
      'data-testid': 'pln-due',
      text: dueLine(data),
      onclick: () => ctx.sdk.nav.go('/app/x/planner'),
    }),
  ];
}

function railsOfKinds(ctx, host) {
  return ctx
    .kinds()
    .filter((k) => k.rail)
    .sort((a, b) => (a.rail.order || 0) - (b.rail.order || 0))
    .map((k) => {
      const el = h('section', {}, h('h3', { text: k.rail.title }));
      const holder = h('div');
      el.append(holder);
      host.append(el);
      return k.rail.mount(holder, { sdk: ctx.sdk });
    });
}

/** Mount the list into `el`. -> {update(), destroy()} */
export function mountToday(ctx, el) {
  const list = h('div');
  const extra = h('div');
  const root = h('div', { class: 'pln-today-panel', 'data-testid': 'pln-today' }, list, extra);
  el.append(root);
  let seq = 0;
  const load = async () => {
    const my = ++seq;
    try {
      const status = await ctx.loadStatus();
      if (!status) return;
      const today = dayKey(Date.now() / 1000);
      const data = await ctx.client.agenda({
        from: iso(dayStart(today)),
        to: iso(dayStart(addDays(today, 1))),
        tz: zone(),
      });
      if (my === seq) clear(list, body(ctx, data));
    } catch (error) {
      if (my === seq) clear(list, h('p', { class: 'muted', text: errText(error) }));
    }
  };
  const mounted = railsOfKinds(ctx, extra);
  const off = ctx.sdk.events.on('x.planner.changed', load);
  const timer = setInterval(() => document.visibilityState === 'visible' && load(), REFRESH_MS);
  load();
  return {
    update() {},
    destroy() {
      seq++;
      off();
      clearInterval(timer);
      mounted.forEach((m) => m?.destroy?.());
      root.remove();
    },
  };
}
