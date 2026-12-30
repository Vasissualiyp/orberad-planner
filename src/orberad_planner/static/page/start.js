// The start sheet: what a new agent for an item would be, the choices, the fixed prompt, and the
// agents already on it. Nothing starts before the button.
import { errText } from '../lib/api.js';
import { failText } from '../lib/writes.js';
import { clear, debounce, h, isPhone } from './dom.js';
import { check, errorLine, field, input, select, showError } from './fields.js';
import { write } from './actions.js';
import { stateWord } from '../lib/words.js';

const AGENT = ['kind', 'host', 'cwd', 'model'];

function controls() {
  return {
    kind: select('kind', [], ''),
    host: select('machine', [], ''),
    cwd: input('text', 'directory', { list: 'pln-dirs', autocapitalize: 'off', spellcheck: false }),
    model: select('model', [], ''),
    name: input('text', 'name', { maxlength: 80 }),
    group: select('group', [], ''),
    note: input('text', 'note', { maxlength: 300 }),
    end: check('on_end', 'Post a summary on the task when the agent finishes', false),
    dirs: h('datalist', { id: 'pln-dirs' }),
  };
}
const value = (name, c) =>
  name === 'on_end' ? (c.end.box.checked ? 'comment' : 'none') : c[name].value;
/** Only what the person set: the rest is prefilled again by the server. */
function overrides(state) {
  const out = {};
  for (const name of state.touched) {
    const v = value(name, state.c);
    if (v) out[name] = v;
  }
  return out;
}
function fill(sel, rows, chosen) {
  if (chosen && !rows.some(([v]) => v === chosen)) rows = [...rows, [chosen, chosen]];
  clear(
    sel,
    rows.map(([v, text]) => h('option', { value: v, text })),
  );
  sel.value = chosen || '';
}

async function choices(ctx, state, plan) {
  const [options, models] = await Promise.all([
    ctx.client.choices({ host: plan.host, kind: plan.kind }).catch(() => null),
    ctx.client.models(plan.kind, plan.host).catch(() => null),
  ]);
  const c = state.c;
  fill(
    c.kind,
    (options?.kinds || []).map((k) => [k.id || k.name, k.label || k.id || k.name]),
    plan.kind,
  );
  fill(
    c.host,
    (options?.hosts || []).map((x) => [x.name, x.label || x.name]),
    plan.host,
  );
  fill(
    c.model,
    [
      ['', 'Default'],
      ...(models?.models || []).filter((m) => !m.denied).map((m) => [m.id, m.label || m.id]),
    ],
    plan.model,
  );
  fill(
    c.group,
    [
      ['', 'Automatic'],
      ...ctx
        .targets()
        .filter((t) => t.type === 'group')
        .map((t) => [t.id, t.name]),
    ],
    plan.group,
  );
  clear(
    c.dirs,
    (options?.recent || []).map((r) => h('option', { value: r.path })),
  );
}
/** Core's completion for the directory, as it is typed. */
const completer = (ctx, state) =>
  debounce(async () => {
    const { c } = state;
    const found = await ctx.client.complete(c.host.value, c.cwd.value).catch(() => null);
    const listing = found?.listing || found;
    if (!listing?.entries) return;
    clear(
      c.dirs,
      listing.entries.slice(0, 50).map((entry) => {
        const name = typeof entry === 'string' ? entry : entry.name;
        const base = String(listing.dir || '').replace(/\/$/, '');
        return h('option', { value: name.includes('/') ? name : `${base}/${name}` });
      }),
    );
  }, 200);

function workingRows(ctx, state, plan) {
  return plan.working.map((a) =>
    h(
      'div',
      { class: 'pln-working', 'data-testid': 'pln-working' },
      h('span', { text: `Already being worked on by ${ctx.agentName(a)} (${stateWord(a)})` }),
      h('button', {
        type: 'button',
        class: 'btn',
        text: 'Open',
        onclick: () => {
          state.sheet.close();
          ctx.openAgent(a.ref);
        },
      }),
    ),
  );
}
function labelled(state, plan) {
  const c = state.c;
  const tag = (name, text) =>
    plan.guessed.includes(name) && !state.touched.has(name) ? `${text} (guessed)` : text;
  return h(
    'div',
    { class: 'pln-fields' },
    field(tag('kind', 'Kind'), c.kind),
    field(tag('host', 'Machine'), c.host),
    field(tag('cwd', 'Directory'), c.cwd, 'pln-wide'),
    field(tag('model', 'Model'), c.model),
    field(tag('group', 'Group'), c.group),
    field('Name (optional)', c.name),
    field('Note (optional)', c.note),
  );
}

async function refresh(ctx, state) {
  const my = ++state.seq;
  state.button.disabled = true;
  let plan;
  try {
    plan = await ctx.client.plan(state.item, overrides(state), 'click');
  } catch (error) {
    if (my === state.seq) showError(state.why, errText(error));
    return;
  }
  if (my !== state.seq) return;
  showError(state.why, '');
  await choices(ctx, state, plan);
  if (my !== state.seq) return;
  const c = state.c;
  if (!state.touched.has('cwd')) c.cwd.value = plan.cwd;
  if (!state.touched.has('on_end')) c.end.box.checked = plan.on_end === 'comment';
  const active = state.body.contains(document.activeElement) ? document.activeElement : null;
  clear(
    state.body,
    h('p', { class: 'pln-title', text: plan.title || '(no title)' }),
    workingRows(ctx, state, plan),
    labelled(state, plan),
    c.dirs,
    state.item.kind === 'task' && c.end.el,
    h('p', { class: 'muted', text: 'First message. The title is not in it:' }),
    h('pre', { class: 'pln-prompt', 'data-testid': 'pln-prompt', text: plan.prompt }),
  );
  active?.focus();
  state.button.textContent = plan.working.length ? 'Start another' : 'Start';
  state.button.disabled = false;
}

async function launch(ctx, state) {
  state.button.disabled = true;
  showError(state.why, '');
  const over = overrides(state);
  const res = await write(ctx, () => ctx.client.start(state.item, over, 'click'), { again: false });
  state.button.disabled = false;
  if (!res) return;
  state.sheet.close();
  if (res.group_error)
    ctx.toast(res.group_error.text || failText(res.group_error), { tone: 'warn' });
  if (res.link_error) ctx.toast(res.link_error.text, { tone: 'warn' });
  ctx.toast('Agent started', {
    action: { label: 'Open', run: () => ctx.openAgent(res.card.ref) },
  });
  if (!isPhone()) ctx.openAgent(res.card.ref);
}

export function startSheet(ctx, item) {
  // the server takes the reference alone; `series` only where the id is the series' own
  const ref = { kind: item.kind, id: item.id, ...(item.series === true ? { series: true } : {}) };
  const state = { item: ref, c: controls(), touched: new Set(), seq: 0 };
  state.body = h('div', {}, h('p', { class: 'muted', text: 'Loading…' }));
  state.why = errorLine();
  state.button = h('button', {
    type: 'button',
    class: 'btn primary',
    'data-testid': 'pln-start',
    text: 'Start',
    disabled: true,
    onclick: () => launch(ctx, state),
  });
  const box = h(
    'div',
    { class: 'pln-form', 'data-testid': 'pln-start-sheet' },
    state.body,
    state.why,
    h('div', { class: 'pln-actions' }, state.button),
  );
  const again = debounce(() => refresh(ctx, state), 300);
  const complete = completer(ctx, state);
  const names = new Map(AGENT.concat('name', 'group', 'note').map((n) => [state.c[n], n]));
  names.set(state.c.end.box, 'on_end');
  box.addEventListener('input', (event) => {
    const name = names.get(event.target);
    if (!name) return;
    state.touched.add(name);
    if (name === 'cwd') complete();
    if (name === 'kind') state.touched.delete('model');
  });
  box.addEventListener('change', (event) => {
    if (names.has(event.target)) again();
  });
  state.sheet = ctx.sdk.ui.sheet('Start agent', box, {
    wide: true,
    onClose: () => {
      again.cancel();
      complete.cancel();
    },
  });
  refresh(ctx, state);
}
