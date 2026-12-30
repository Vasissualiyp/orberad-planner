// The items pinned to one group or project as a list: a section of the Groups page and the sheet
// behind "+N" on the graph. Done and past ones are folded.
import { clear, h } from '../page/dom.js';
import { countsLine, isLive, order, whenText } from './layerlogic.js';
import { kindMap, labels } from './kinds.js';
import { dragPinned, itemMenu } from './menu.js';

let store = null;

const rowsOf = (data, target) => data?.targets[target]?.top || [];

function rowEl(ctx, row, target, kinds, now) {
  const title = row.title || `${row.kind} ${row.id}`;
  const when = [whenText(row, now), row.series ? 'series' : ''].filter(Boolean).join(' · ');
  const open = () => ctx.openItem(row.kind, row.id);
  const main = h(
    'button',
    {
      type: 'button',
      class: 'pln-main',
      onclick: (event) => (event.shiftKey ? ctx.insert(row.kind, row.id) : open()),
    },
    h('span', { class: 'pln-name', text: title }),
    when &&
      h('span', { class: 'pln-meta' + (row.state === 'overdue' ? ' pln-over' : ''), text: when }),
  );
  main.addEventListener('pointerdown', (event) => {
    if (event.pointerType !== 'touch' && !event.button) dragPinned(ctx, event, row, target);
  });
  return h(
    'li',
    {
      class: 'pln-row' + (isLive(row) ? '' : ' pln-is-done'),
      dataset: { row: `${row.kind}:${row.id}`, testid: 'pln-item-row' },
    },
    h('span', { class: 'pln-glyph', 'aria-hidden': 'true', text: kinds.get(row.kind)?.glyph }),
    main,
    row.agents?.length > 0 && h('div', { class: 'pln-agents' }, row.agents.map(ctx.chip)),
    h('button', {
      type: 'button',
      class: 'btn icon-btn quiet pln-more',
      'aria-label': `actions: ${title}`,
      text: '⋯',
      onclick: (event) =>
        ctx.sdk.ui.menu(event.currentTarget, itemMenu(ctx, row, target), { title }),
    }),
  );
}

/** The nodes of the list; [] when nothing is pinned there. */
function listNodes(ctx, target, fold) {
  const kinds = kindMap(ctx);
  const rows = rowsOf(store.data(), target).filter((r) => kinds.has(r.kind));
  if (!rows.length) return [];
  const now = Date.now();
  const ul = (list) =>
    h(
      'ul',
      { class: 'pln-rows' },
      list.map((r) => rowEl(ctx, r, target, kinds, now)),
    );
  const live = order(rows.filter(isLive), now);
  const past = rows.filter((r) => !isLive(r));
  return [
    h('p', { class: 'muted pln-count', text: countsLine(live, labels(kinds)) }),
    ul(live),
    past.length > 0 &&
      h(
        'details',
        {
          class: 'pln-fold-past',
          'data-testid': 'pln-past',
          open: fold.open ? '' : null,
          ontoggle: (event) => (fold.open = event.currentTarget.open),
        },
        h('summary', { text: `Past and done (${past.length})` }),
        ul(past),
      ),
  ];
}

/** Fill `el` with the list and keep it current. -> {update(target), destroy()} */
function mountList(ctx, el, target, empty) {
  const fold = { open: false };
  let at = target;
  const draw = () => {
    const nodes = at ? listNodes(ctx, at, fold) : [];
    clear(el, nodes.length ? nodes : empty && h('p', { class: 'muted', text: empty }));
  };
  const off = store.subscribe(draw);
  draw();
  return {
    update(next) {
      if (next === at) return;
      at = next;
      draw();
    },
    destroy: off,
  };
}

export function itemsSheet(ctx, target) {
  const body = h('div', { class: 'pln-item', 'data-testid': 'pln-items-sheet' });
  let list = null;
  const sheet = ctx.sdk.ui.sheet(`Items in ${ctx.targetName(target)}`, body, {
    wide: true,
    onClose: () => list?.destroy(),
  });
  list = mountList(ctx, body, target, 'Nothing is pinned here.');
  return sheet;
}

const targetOf = ({ group, project }) => project?.id || (group.id === '__none' ? '' : group.id);

export function registerSection(ctx, shared) {
  store = shared;
  ctx.sdk.points.contribute('core.group_sections', {
    id: 'planner.items',
    title: 'Items',
    order: 50,
    mount(el, groupCtx) {
      if (ctx.sdk.state.get().session.role !== 'owner') return { update() {}, destroy() {} };
      const holder = h('div', { class: 'pln-section-items' });
      el.append(holder);
      // an element that is left empty hides the section and its title
      const view = mountList(ctx, holder, targetOf(groupCtx), '');
      const tidy = () => (holder.childNodes.length ? el.append(holder) : holder.remove());
      const off = shared.subscribe(tidy);
      tidy();
      return {
        update: (next) => view.update(targetOf(next)),
        destroy() {
          off();
          view.destroy();
          holder.remove();
        },
      };
    },
  });
}
