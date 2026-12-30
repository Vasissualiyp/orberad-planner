// The keys of the planner: one table, read by the page's commands.
export const TAB_STEP = { '[': -1, ']': 1 };
export const CAL_KEYS = { d: 'day', w: 'week', m: 'month' };

/** Every command of the planner: [id suffix, key, label]. */
export const COMMANDS = [
  ['prev-tab', '[', 'Previous tab'],
  ['next-tab', ']', 'Next tab'],
  ['down', 'j', 'Next row or event'],
  ['up', 'k', 'Previous row or event'],
  ['open', 'Enter', 'Open'],
  ['new', 'n', 'New task or event'],
  ['edit', 'e', 'Edit'],
  ['start', 's', 'Start an agent'],
  ['insert', 'i', 'Insert in a chat'],
  ['done', 'x', 'Done or not done'],
  ['day', 'd', 'Day view'],
  ['week', 'w', 'Week view'],
  ['month', 'm', 'Month view'],
  ['back', 'h', 'Previous period'],
  ['forward', 'l', 'Next period'],
  ['today', '.', 'Today'],
  ['undo', 'u', 'Undo the last change'],
];

/** Pure key -> action. ctx: { tab }. Returns { type, ... } or null. */
export function keyAction(key, ctx = {}) {
  if (key in TAB_STEP) return { type: 'tab', n: TAB_STEP[key] };
  const all = {
    j: { type: 'row', n: 1 },
    k: { type: 'row', n: -1 },
    Enter: { type: 'open' },
    n: { type: 'new' },
    e: { type: 'edit' },
    s: { type: 'start' },
    i: { type: 'insert' },
    u: { type: 'undo' },
    Escape: { type: 'close' },
  };
  if (all[key]) return all[key];
  if (ctx.tab === 'tasks' && key === 'x') return { type: 'done' };
  if (ctx.tab === 'calendar') {
    if (CAL_KEYS[key]) return { type: 'calview', view: CAL_KEYS[key] };
    if (key === 'h') return { type: 'step', n: -1 };
    if (key === 'l') return { type: 'step', n: 1 };
    if (key === '.') return { type: 'today' };
  }
  return null;
}
