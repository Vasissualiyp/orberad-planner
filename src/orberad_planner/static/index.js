// The planner in the browser: the page, and what it adds to the agents.
import { registerAgentBits } from './agent/register.js';
import { registerGraph } from './graph/register.js';
import { makeCtx } from './page/context.js';
import { registerPage } from './page/register.js';

export function register(sdk) {
  const ctx = makeCtx(sdk);
  registerPage(ctx);
  registerAgentBits(ctx);
  registerGraph(ctx);
}
