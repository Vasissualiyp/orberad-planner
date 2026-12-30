// What the views of pinned items need of the registered item kinds (point planner.item_kinds).

const glyphOf = (kind) => (kind.glyph && kind.glyph.length <= 2 ? kind.glyph : '•');
const FIRST = ['event', 'task']; // the order badges and counts list kinds in

/** Map kind -> {kind, label, glyph, canStart, open}, events and tasks first. */
export function kindMap(ctx) {
  const all = [...ctx.kinds()].sort((a, b) => {
    const at = (k) => (FIRST.includes(k.kind) ? FIRST.indexOf(k.kind) : FIRST.length);
    return at(a) - at(b);
  });
  return new Map(all.map((k) => [k.kind, { ...k, glyph: glyphOf(k) }]));
}
export const glyphs = (kinds) => new Map([...kinds].map(([id, k]) => [id, k.glyph]));
export const labels = (kinds) => new Map([...kinds].map(([id, k]) => [id, k.label]));
