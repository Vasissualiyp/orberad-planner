// What the planner adds to agents: the card badge, the chips of a chat, the button by the message
// box, the agent action, the drag kinds and the drop targets.
import { parseRef } from '../lib/api.js';
import { token } from '../lib/tokens.js';
import { boxes, boxMounted } from '../page/context.js';
import { h } from '../page/dom.js';
import { attach } from '../page/actions.js';
import { addTo, moveTo } from '../graph/drop.js';
import { pickItem } from '../page/pickers.js';
import { renderChips } from './chips.js';

const owner = (ctx) => ctx.sdk.state.get().session.role === 'owner';

/** The item kinds the planner itself brings; other plugins add theirs to planner.item_kinds. */
export const OWN_KINDS = ['task', 'event'];
const GLYPH = { task: '☐', event: '▭' };

function badge(card) {
  const found = parseRef(card.refs?.planner);
  if (!found) return null;
  return {
    glyph: GLYPH[found.kind],
    text: found.id,
    tone: 'info',
    label: `Started for ${found.kind} ${found.id}`,
  };
}

function headerSlot(ctx) {
  return (el, slot) => {
    const box = h('div', { class: 'pln-chat-items', 'data-testid': 'pln-chat-items' });
    let seq = 0;
    const load = async () => {
      if (!owner(ctx)) return;
      const my = ++seq;
      const answer = await ctx.client.links([slot.ref]).catch(() => null);
      if (!answer || my !== seq) return;
      const held = answer.agents[slot.ref] || {};
      const items = Object.entries(held).flatMap(([kind, rows]) =>
        rows.map((row) => ({ ...row, kind })),
      );
      if (!items.length) return box.remove(); // an empty slot takes no room
      if (!box.isConnected) el.append(box);
      renderChips(box, items, {
        onOpen: (item) => ctx.openItem(item.kind, item.id),
        onDetach: (item) => attach(ctx, item, slot.ref, { remove: true }),
      });
    };
    const off = ctx.sdk.events.on('x.planner.changed', load);
    load();
    return {
      update() {},
      destroy() {
        seq++;
        off();
        box.remove();
      },
    };
  };
}

function composerSlot(ctx) {
  return (el, slot) => {
    if (!owner(ctx)) return { update() {}, destroy() {} };
    const mine = { el, ref: slot.ref, chat: slot.chat };
    const button = h('button', {
      type: 'button',
      class: 'btn quiet pln-compose',
      'data-testid': 'pln-compose',
      title: 'Put a task or event into the message',
      text: 'Task or event',
      onclick: async () => {
        const item = await pickItem(ctx);
        if (item) slot.chat.insert(token(item.kind, item.id) + ' ');
      },
    });
    el.append(button);
    boxMounted(mine);
    return {
      update() {},
      destroy() {
        boxes.delete(mine);
        button.remove();
      },
    };
  };
}

export function registerAgentBits(ctx) {
  const { sdk } = ctx;
  sdk.points.contribute('core.badges', { id: 'planner', place: 'card', render: badge });
  sdk.points.contribute('core.chat_slots', {
    id: 'planner.items',
    place: 'header',
    mount: headerSlot(ctx),
  });
  sdk.points.contribute('core.chat_slots', {
    id: 'planner.insert',
    place: 'composer-action',
    mount: composerSlot(ctx),
  });
  sdk.points.contribute('core.agent_actions', {
    id: 'planner.attach',
    label: 'Attach task or event…',
    group: 'plugin',
    surfaces: ['menu'],
    applies: (card) => !!card && owner(ctx),
    run: async (card) => {
      const item = await pickItem(ctx);
      if (item) await attach(ctx, item, card.ref);
    },
  });
  for (const kind of OWN_KINDS)
    sdk.points.contribute('core.drag_kinds', {
      id: kind,
      token: `@${kind}:`,
      preview: (payload) => payload.label || token(kind, payload.id),
    });
  dropTargets(ctx);
}

/** What a drag carries, as an item. */
const dragged = (kind, payload) => ({
  kind,
  id: payload.id,
  title: payload.label,
  ...(payload.seriesId ? { seriesId: payload.seriesId } : {}),
  ...(payload.series ? { series: true } : {}),
});

function dropTargets(ctx) {
  const ours = (kind) => !!ctx.sdk.points.get('planner.item_kinds', kind) && owner(ctx);
  // On an agent only the planner's own kinds: another plugin's kind (a document) dropped there is
  // given through that plugin's own target, which the first target on the element would take.
  const own = (kind) => OWN_KINDS.includes(kind) && ours(kind);
  ctx.sdk.points.contribute('core.drop_targets', {
    id: 'planner.attach',
    accepts: own,
    zone: '[data-ref]',
    drop: (payload, at) => attach(ctx, dragged(at.kind, payload), at.ref),
  });
  ctx.sdk.points.contribute('core.drop_targets', {
    id: 'planner.pin',
    accepts: ours,
    zone: '[data-group], [data-project]',
    drop(payload, at) {
      const item = dragged(at.kind, payload);
      const target = at.project || at.group;
      // a pinned item that is dragged is moved there, with Ctrl or Command copied
      if (!payload.from) return addTo(ctx, item, target);
      const copy = !!(at.event?.ctrlKey || at.event?.metaKey);
      return moveTo(ctx, item, payload.from, target, { copy });
    },
  });
}
