// What a person does with an item and a group or project: pin it (with Undo), take it off, move
// or copy it from one to another. A drag, a menu and a sheet all come here.
import { token } from '../lib/tokens.js';
import { h } from '../page/dom.js';
import { askScope, offerUndo, write } from '../page/actions.js';
import { pickTarget } from '../page/pickers.js';

const name = (item) => item.title || token(item.kind, item.id);
const refOf = ({ kind, id, series }) => ({ kind, id: String(id), ...(series ? { series } : {}) });
const change = (ctx, target, body) =>
  write(ctx, () => ctx.client.changeItems(target, body, 'click'));

/** The refs under which the item is pinned to `target`: itself and, for a repeating event, its
 *  series. */
export async function held(ctx, item, target) {
  const answer = await ctx.client.items().catch(() => null);
  const at = (id) => answer?.index?.[`${item.kind}:${id}`]?.includes(target);
  const out = [];
  if (at(item.id)) out.push(refOf(item));
  if (item.seriesId && item.seriesId !== item.id && at(item.seriesId))
    out.push({ kind: item.kind, id: item.seriesId, series: true });
  return out;
}

/** A repeating event: this occurrence or the whole series. -> ref, or null when cancelled */
async function chosenRef(ctx, item) {
  if (!item.seriesId) return refOf(item);
  const scope = await askScope(ctx, 'pin', { title: item.title || '' });
  if (!scope) return null;
  return scope === 'all' ? { kind: item.kind, id: item.seriesId, series: true } : refOf(item);
}

/** A toast that says `text`, offers Undo and, for an item that can, "Start agent with it". */
function done(ctx, text, ref, undo) {
  const starts = ctx.sdk.points.get('planner.item_kinds', ref.kind)?.canStart;
  const start =
    starts &&
    h('button', {
      type: 'button',
      class: 'btn quiet pln-toast-start',
      'data-testid': 'pln-toast-start',
      text: 'Start agent with it',
      onclick: async () => (await import('../page/start.js')).startSheet(ctx, ref),
    });
  offerUndo(ctx, text, undo, h('span', {}, h('span', { text }), start));
}

/** Pin an item to a group or project. The item's source is not changed. */
export async function addTo(ctx, item, target) {
  const ref = await chosenRef(ctx, item);
  if (!ref) return false;
  const res = await change(ctx, target, { op: 'add', items: [ref] });
  if (!res) return false;
  const where = ctx.targetName(target);
  if (!res.changed) ctx.toast(`${name(item)} is already in ${where}`);
  else
    done(ctx, `Added ${name(item)} to ${where}`, ref, () =>
      change(ctx, target, { op: 'rm', items: [ref] }),
    );
  return true;
}

export async function removeFrom(ctx, item, target) {
  const refs = await held(ctx, item, target);
  if (!refs.length) return false;
  const res = await change(ctx, target, { op: 'rm', items: refs });
  if (!res) return false;
  offerUndo(ctx, `Removed ${name(item)} from ${ctx.targetName(target)}`, () =>
    change(ctx, target, { op: 'add', items: refs }),
  );
  return true;
}

/** Move (or copy) what is pinned at `from` to `to`; Undo puts both places back as they were. */
export async function moveTo(ctx, item, from, to, { copy = false } = {}) {
  if (from === to) return false;
  const refs = await held(ctx, item, from);
  if (!refs.length) return false;
  const had = new Set((await held(ctx, item, to)).map((r) => r.id));
  const res = await change(ctx, from, { op: 'move', items: refs, to, copy });
  if (!res) return false;
  const added = refs.filter((r) => !had.has(r.id));
  const undo = async () => {
    if (added.length) await change(ctx, to, { op: 'rm', items: added });
    if (!copy) await change(ctx, from, { op: 'add', items: refs });
  };
  done(ctx, `${copy ? 'Copied' : 'Moved'} ${name(item)} to ${ctx.targetName(to)}`, refs[0], undo);
  return true;
}

/** Ask where, then move or copy: the way a finger does what a drag does. */
export async function pickAndMove(ctx, item, from, { copy = false } = {}) {
  const title = copy ? 'Copy to group' : 'Move to group';
  const to = await pickTarget(ctx, { title, except: from });
  return to ? moveTo(ctx, item, from, to, { copy }) : false;
}
