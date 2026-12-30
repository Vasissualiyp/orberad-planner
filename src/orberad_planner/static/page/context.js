// What every view of the planner gets: the client, names, and the shared acts (open, insert,
// drag). One per page load.
import { createClient } from '../lib/api.js';
import { token } from '../lib/tokens.js';
import { h, isPhone } from './dom.js';
import { stateWord } from '../lib/words.js';

let shared = null;
/** The message boxes of open chats that the composer action has seen (agent/register.js). */
export const boxes = new Set();
let waiting = null; // a token for the chat that is about to open

export function makeCtx(sdk) {
  if (shared?.sdk === sdk) return shared;
  const ctx = { sdk, client: createClient(sdk), status: null };
  ctx.phone = isPhone;
  /** The status answer, asked once; `fresh` asks again. */
  ctx.loadStatus = async (fresh = false) => {
    if (fresh || !ctx.status) ctx.status = await ctx.client.status();
    return ctx.status;
  };
  ctx.offers = (kind, verb) => !!ctx.status?.sources?.[kind]?.verbs.includes(verb);
  /** Something was written here: every view of the planner loads again. */
  ctx.changed = () => sdk.events.emit('x.planner.changed', {});
  ctx.toast = (text, opts) => sdk.ui.toast(text, opts);
  ctx.insert = (kind, id) => insert(ctx, kind, id);
  ctx.insertInChat = (ref, kind, id) => insertInChat(ctx, ref, token(kind, id));
  ctx.openAgent = (ref) => sdk.nav.go(sdk.nav.agent(ref));
  ctx.kinds = () => sdk.points.items('planner.item_kinds');
  ctx.openItem = (kind, id) => sdk.points.get('planner.item_kinds', kind)?.open(id, sdk);
  ctx.drag = (el, kind, id, title, seriesId) => dragSource(sdk, el, { kind, id, title, seriesId });
  ctx.chip = (agent) => agentChip(ctx, agent);
  ctx.agentName = (agent) => agentName(sdk, agent);
  ctx.targetName = (id) => targetName(sdk, id);
  ctx.targets = () => targets(sdk);
  shared = ctx;
  return ctx;
}

/** Desktop drag source; a finger uses the buttons (Insert, Attach). */
function dragSource(sdk, el, { kind, id, title, seriesId }) {
  if (!sdk.points.get('core.drag_kinds', kind)) return;
  el.addEventListener('pointerdown', (event) => {
    if (event.pointerType === 'touch' || event.button > 0) return;
    const label = String(title || token(kind, id)).slice(0, 80);
    sdk.dnd.start(kind, { id: String(id), label, ...(seriesId ? { seriesId } : {}) }, event);
  });
}

const seen = (box) => box.el.isConnected && box.el.getClientRects().length > 0;
/** Put the token into the message box that is seen, else onto the clipboard. */
async function insert(ctx, kind, id) {
  const text = token(kind, id);
  const box = [...boxes].filter(seen).pop();
  if (box) {
    box.chat.insert(text + ' ', { focus: !isPhone() });
    return;
  }
  if (await ctx.sdk.ui.copy(text)) ctx.toast(`Copied ${text}`);
  else ctx.toast(`Could not copy. The reference is ${text}`, { tone: 'warn' });
}
function insertInChat(ctx, ref, text) {
  const box = [...boxes].filter((b) => b.ref === ref && seen(b)).pop();
  if (box) return box.chat.insert(text + ' ');
  waiting = { ref, text, at: Date.now() };
  ctx.openAgent(ref);
}
/** A message box just appeared: give it the token that was waiting for its chat. */
export function boxMounted(box) {
  boxes.add(box);
  if (!waiting || waiting.ref !== box.ref || Date.now() - waiting.at > 10_000) return;
  const { text } = waiting;
  waiting = null;
  // the box is in the page only after every slot was mounted
  setTimeout(() => box.chat.insert(text + ' ', { focus: false }), 0);
}

/** The route's chip has only the name an agent was given; the fleet list has a title for the rest. */
function agentName(sdk, agent) {
  if (agent.name) return agent.name;
  const cards = Object.values(fleet(sdk).cards || {});
  return cards.find((c) => c.ref === agent.ref)?.title || agent.sid;
}

/** A linked agent: state dot and name. It carries data-ref, so an item can be dropped on it. */
function agentChip(ctx, agent) {
  return h(
    'button',
    {
      type: 'button',
      class: 'pln-agent',
      title: `${ctx.agentName(agent)}: ${stateWord(agent)}`,
      dataset: { ref: agent.ref, word: agent.state },
      onclick: (event) => {
        event.stopPropagation();
        ctx.openAgent(agent.ref);
      },
    },
    h('i', { class: 'dot' }),
    h('span', { text: ctx.agentName(agent) }),
  );
}

const fleet = (sdk) => sdk.state.get().fleet || {};
/** Live groups and projects, as places an item can be pinned to. */
function targets(sdk) {
  const groups = (fleet(sdk).groups || []).filter((g) => g.id !== '__none');
  const names = new Map(groups.map((g) => [g.id, g.name]));
  return [
    ...groups.map((g) => ({ id: g.id, name: g.name, type: 'group' })),
    ...(fleet(sdk).projects || []).map((p) => ({
      id: p.id,
      name: `${names.get(p.group) || p.group} / ${p.name}`,
      type: 'project',
    })),
  ];
}
function targetName(sdk, id) {
  return targets(sdk).find((t) => t.id === id)?.name || id;
}
