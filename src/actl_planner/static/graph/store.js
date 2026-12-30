// What is pinned where (GET items) and which kinds are shown, shared by the graph, the group
// sections and the items sheet. It loads only while something listens.
import { debounce, load, save } from '../page/dom.js';

const HIDDEN = 'graphkinds'; // kinds switched off on this device

/** -> {data(), version(), subscribe(fn) -> off, hidden(), toggle(kind), reload()} */
export function createStore(ctx) {
  const listeners = new Set();
  const state = { data: null, version: 0, seq: 0 };
  let off = null;
  const tell = () => {
    state.version++;
    for (const fn of [...listeners]) fn();
  };
  const reload = async () => {
    if (ctx.sdk.state.get().session.role !== 'owner') return;
    const my = ++state.seq;
    const answer = await ctx.client.items().catch(() => null);
    if (!answer || my !== state.seq) return; // a failure keeps what is shown
    state.data = answer;
    tell();
  };
  const later = debounce(reload, 300);
  return {
    data: () => state.data,
    version: () => state.version,
    reload,
    subscribe(fn) {
      listeners.add(fn);
      if (!off) {
        off = ctx.sdk.events.on('x.planner.changed', later);
        reload();
      }
      return () => {
        listeners.delete(fn);
        if (listeners.size) return;
        off?.();
        off = null;
        later.cancel();
      };
    },
    hidden: () => new Set(load(HIDDEN, [])),
    toggle(kind) {
      const hidden = new Set(load(HIDDEN, []));
      if (!hidden.delete(kind)) hidden.add(kind);
      save(HIDDEN, [...hidden]);
      tell();
    },
  };
}
