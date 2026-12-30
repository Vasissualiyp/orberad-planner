// The menu of one pinned item (a pill's context menu, a row of the list) and the drag of it.
import { h } from '../page/dom.js';
import { attach } from '../page/actions.js';
import { pickAgent } from '../page/pickers.js';
import { token } from '../lib/tokens.js';
import { pickAndMove, removeFrom } from './drop.js';

/** The item a row of the list or a pill stands for. */
export const itemOf = (row) => ({
  kind: row.kind,
  id: row.id,
  title: row.title,
  ...(row.series ? { series: true } : {}),
});

export function itemMenu(ctx, row, target) {
  const item = itemOf(row);
  const kind = ctx.sdk.points.get('planner.item_kinds', row.kind);
  const entry = (label, run) => ({ label, run });
  return [
    entry('Open', () => ctx.openItem(row.kind, row.id)),
    kind?.canStart &&
      entry('Start agent', async () => (await import('../page/start.js')).startSheet(ctx, item)),
    entry('Insert', () => ctx.insert(row.kind, row.id)),
    entry('Attach to agent…', async () => {
      const ref = await pickAgent(ctx);
      if (ref) await attach(ctx, item, ref);
    }),
    entry('Move to group…', () => pickAndMove(ctx, item, target)),
    entry('Copy to group…', () => pickAndMove(ctx, item, target, { copy: true })),
    entry(`Remove from ${ctx.targetName(target)}`, () => removeFrom(ctx, item, target)),
  ].filter(Boolean);
}

/** Start the shell's drag of a pinned item; `from` says it is moved (Ctrl: copied), not added. */
export function dragPinned(ctx, event, row, target) {
  if (!ctx.sdk.points.get('core.drag_kinds', row.kind)) return;
  const label = String(row.title || token(row.kind, row.id)).slice(0, 80);
  const payload = { id: row.id, label, from: target, ...(row.series ? { series: true } : {}) };
  ctx.sdk.dnd.start(row.kind, payload, event, {
    ghost: () => h('div', { class: 'pln-drag', text: label }),
  });
}
