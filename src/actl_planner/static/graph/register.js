// The planner's items in the graph and on the Groups page.
import { createStore } from './store.js';
import { registerLayer } from './layer.js';
import { registerSection } from './section.js';

export function registerGraph(ctx) {
  const store = createStore(ctx);
  registerSection(ctx, store);
  registerLayer(ctx, store);
}
