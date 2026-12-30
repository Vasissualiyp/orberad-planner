// What the planner adds to the shell: the page, the Today panel and section, the keys and the two
// item kinds of its own.
import { COMMANDS } from '../lib/keys.js';
import { h } from './dom.js';
import { openEvent, openTask } from './sheets.js';
import { shown } from './view.js';

const ICON = { url: new URL('../calendar.svg', import.meta.url).href };

const KINDS = [
  { kind: 'task', label: 'Task', glyph: '☐', token: '@task:', open: openTask },
  { kind: 'event', label: 'Event', glyph: '▭', token: '@event:', open: openEvent },
];

export function registerPage(ctx) {
  const { sdk } = ctx;
  sdk.points.define('planner.item_kinds', { key: 'kind' });
  for (const kind of KINDS)
    sdk.points.contribute('planner.item_kinds', {
      ...kind,
      canStart: true,
      open: (id) => kind.open(ctx, id),
    });
  sdk.points.contribute('core.pages', {
    id: 'planner',
    title: 'Planner',
    icon: ICON,
    key: 'g p',
    route: '/app/x/planner',
    section: 'main',
    order: 60,
    ownHeader: true, // the planner draws its own title beside its tabs
    gate: (session) => session.role === 'owner',
    load: () => import('./view.js').then((m) => m.createPlanner(ctx)),
  });
  sdk.points.contribute('core.panels', {
    type: 'planner.today',
    title: 'Today',
    icon: ICON,
    multiple: false,
    defaultState: {},
    load: () =>
      import('./today.js').then((m) => (el) => ({
        ...m.mountToday(ctx, el),
        focus: () => el.querySelector('button')?.focus(),
      })),
  });
  sdk.points.contribute('core.rail_sections', {
    id: 'planner.today',
    title: 'Today',
    order: 50,
    mount(el) {
      // the section stays hidden (empty) for a device that may not read the planner
      if (ctx.sdk.state.get().session.role !== 'owner') return { update() {}, destroy() {} };
      const holder = h('div');
      el.append(holder);
      let view = null;
      let gone = false;
      import('./today.js').then((m) => !gone && (view = m.mountToday(ctx, holder)));
      return {
        update() {},
        destroy() {
          gone = true;
          view?.destroy();
          holder.remove();
        },
      };
    },
  });
  registerKeys(ctx);
}

function registerKeys(ctx) {
  for (const [id, key, label] of COMMANDS)
    ctx.sdk.points.contribute('core.commands', {
      id: `planner.${id}`,
      label,
      keys: [key],
      scope: 'page:planner',
      group: 'Planner',
      when: () => !!shown?.el.isConnected,
      run: () => shown?.run(key),
    });
}
