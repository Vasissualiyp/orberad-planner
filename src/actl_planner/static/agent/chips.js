// The chips of the items an agent works on.
import { h } from '../page/dom.js';

const GLYPH = { task: '☐', event: '▭' };

/** The text of a chip: the title, else the id, and "(gone)" only when the source said so (an
 *  item that is merely not cached, or a source that is down, is not gone). */
export function chipText(item, glyph = GLYPH[item.kind]) {
  if (item.title) return `${glyph} ${item.title}`;
  return `${glyph} #${item.id}${item.state === 'gone' ? ' (gone)' : ''}`;
}

/** `items` [{kind, id, title, state, primary}] into `el`; a primary one cannot be detached. */
export function renderChips(el, items, { onOpen, onDetach, glyph = (kind) => GLYPH[kind] }) {
  el.replaceChildren(
    ...items.map((item) => {
      const name = chipText(item, glyph(item.kind));
      return h(
        'span',
        { class: 'pln-chipx' },
        h('button', {
          type: 'button',
          class: 'pln-item-chip',
          dataset: { testid: 'pln-chip', item: `${item.kind}:${item.id}` },
          title: `${item.kind} ${item.id}`,
          text: name,
          onclick: () => onOpen(item),
        }),
        !item.primary &&
          h('button', {
            type: 'button',
            class: 'btn icon-btn quiet',
            'aria-label': `Detach ${item.title || item.id}`,
            text: '×',
            onclick: () => onDetach(item),
          }),
      );
    }),
  );
}
