// Pinned items on the graph: pills on arcs under each group's circle and each project's rhombus,
// drawn in a layer of its own. The graph's layout is read and never changed.
import { svg } from '../page/dom.js';
import { itemsSheet } from './section.js';
import { glyphs, kindMap } from './kinds.js';
import { dragPinned, itemMenu } from './menu.js';
import * as L from './layerlogic.js';

export const LAYER = 'planner.items';
const NODE_R = 14; // about the radius of an agent's dot

/** The live rows of one target, without the kinds that are switched off. */
function shownRows(data, target, hidden, kinds) {
  const rows = data.targets[target]?.top || [];
  return rows.filter((r) => kinds.has(r.kind) && !hidden.has(r.kind) && L.isLive(r));
}

/** What is drawn: one job per group circle and project rhombus that has something to show. A
 *  folded group shows its projects' items too, as they are not drawn then. */
function plan(ui, model, lod, k) {
  const { data, hidden, kinds } = ui;
  const drawn = model.projects;
  const jobs = [];
  for (const circle of model.circles.values()) {
    if (circle.ungrouped || circle.temp) continue;
    const rows = [...shownRows(data, circle.id, hidden, kinds)];
    if (circle.folded)
      for (const p of ui.projects())
        if (p.group === circle.id && !drawn.has(p.id))
          rows.push(...shownRows(data, p.id, hidden, kinds));
    if (rows.length)
      jobs.push({ id: circle.id, type: 'group', rows, r: circle.r, lod, cap: L.CAP });
  }
  for (const project of drawn.values()) {
    const rows = shownRows(data, project.id, hidden, kinds);
    const far = project.folded ? 'badge' : lod;
    if (rows.length)
      jobs.push({
        id: project.id,
        type: 'project',
        rows,
        r: project.rad + 16 / k,
        lod: far,
        cap: L.CAP_PROJECT,
      });
  }
  return jobs;
}

function planWithin(ui, model, k) {
  const opts = (job) => ({ glyphs: glyphs(ui.kinds), lod: job.lod, cap: job.cap, now: Date.now() });
  const make = (lod) => plan(ui, model, lod, k).map((j) => ({ ...j, ...L.pills(j.rows, opts(j)) }));
  const jobs = make(L.lodOf(k));
  const count = jobs.reduce((n, j) => n + j.pills.length, 0);
  return count > L.GLOBAL_CAP && L.lodOf(k) !== 'badge' ? make('badge') : jobs;
}

function open(ctx, job, pill) {
  if (pill.type !== 'item') return itemsSheet(ctx, job.id);
  return ctx.openItem(pill.row.kind, pill.row.id);
}

/** The mouse and keys of one pill; a finger goes through the layer's hit and tap. */
function listen(inst, el, job, pill) {
  const { ctx } = inst;
  let touch = false;
  el.addEventListener('pointerdown', (event) => {
    touch = event.pointerType === 'touch';
    inst.held = false;
    if (touch || event.button > 0) return; // the graph pans, and taps through the layer
    event.stopPropagation();
    if (pill.type === 'item') dragPinned(ctx, event, pill.row, job.id);
  });
  el.addEventListener('click', (event) => {
    event.stopPropagation();
    if (touch) return;
    if (event.shiftKey && pill.type === 'item') return ctx.insert(pill.row.kind, pill.row.id);
    open(ctx, job, pill);
  });
  el.addEventListener('contextmenu', (event) => {
    event.preventDefault();
    event.stopPropagation();
    inst.held = true; // a long press: the release is no tap
    if (pill.type !== 'item') return itemsSheet(ctx, job.id);
    ctx.sdk.ui.menu({ x: event.clientX, y: event.clientY }, itemMenu(ctx, pill.row, job.id), {
      title: pill.row.title || pill.text,
    });
  });
  el.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    event.stopPropagation();
    open(ctx, job, pill);
  });
}

function pillEl(inst, job, pill, at, k, groupName) {
  const row = pill.row;
  const glyph = row ? inst.kinds.get(row.kind)?.glyph : '';
  const tip = row
    ? L.tipText(row, glyph, groupName, Date.now())
    : `${L.countsLine(job.rows, new Map([...inst.kinds].map(([id, v]) => [id, v.label])))} in ${groupName}`;
  const classes = ['pln-gi', row ? `pln-k-${row.kind}` : `pln-gi-${pill.type}`];
  if (pill.od) classes.push('pln-od');
  const el = svg('g', {
    class: classes.join(' '),
    transform: `translate(${at.x.toFixed(1)} ${at.y.toFixed(1)}) scale(${(1 / k).toFixed(4)})`,
    role: 'button',
    tabindex: '0',
    'aria-label': tip.replace(/\n/g, ', '),
    'data-item': row ? `${row.kind}:${row.id}` : pill.type,
    'data-testid': 'pln-pill',
    [job.type === 'group' ? 'data-group' : 'data-project']: job.id,
  });
  const text = svg('text', { class: 'pln-gi-t', y: 0.5 });
  text.textContent = pill.text;
  const title = svg('title');
  title.textContent = tip;
  el.append(
    svg('rect', {
      class: 'pln-gi-bg',
      x: -pill.w / 2,
      y: -L.PILL_H / 2,
      width: pill.w,
      height: L.PILL_H,
      rx: L.PILL_H / 2,
    }),
    text,
    title,
  );
  listen(inst, el, job, pill);
  return el;
}

/** The arc under a rhombus lies among the agents: above it, when that covers fewer of them. */
function clearSide(model, project, boxes, k) {
  const covered = (list) =>
    [...model.nodes.values()].filter((node) =>
      list.some(
        (box) =>
          Math.abs(node.x - project.x - box.x) < box.pill.w / 2 / k + NODE_R &&
          Math.abs(node.y - project.y - box.y) < L.PILL_H / 2 / k + NODE_R,
      ),
    ).length;
  const above = boxes.map((box) => ({ ...box, y: -box.y }));
  return covered(above) < covered(boxes) ? above : boxes;
}

/** Draw everything again: only when the data, the toggles, the zoom step or a radius changed. */
function rebuild(inst, model, k) {
  const names = new Map(
    [...model.circles.values(), ...model.projects.values()].map((c) => [c.id, c.name]),
  );
  for (const layer of inst.layers.values()) layer.g.remove();
  inst.layers.clear();
  for (const job of planWithin(inst, model, k)) {
    const g = svg('g', { class: 'pln-gitems', 'data-for': job.id });
    const places = L.arc(
      job.r,
      k,
      job.pills.map((p) => p.w),
    );
    let boxes = job.pills.map((pill, i) => ({ pill, ...places[i] }));
    const project = job.type === 'project' && model.projects.get(job.id);
    if (project) boxes = clearSide(model, project, boxes, k);
    for (const box of boxes) g.append(pillEl(inst, job, box.pill, box, k, names.get(job.id)));
    inst.g.append(g);
    inst.layers.set(job.id, { g, job, boxes, k });
  }
}

function frame(inst, ctx) {
  const data = inst.store.data();
  if (!data) return;
  const { model } = ctx;
  const k = L.kStep(ctx.camera.k);
  const shape = [
    ...[...model.circles.values()].map(
      (c) => `${c.id}:${Math.round(c.r)}:${c.folded ? 1 : 0}:${c.name}`,
    ),
    ...[...model.projects.values()].map(
      (p) => `${p.id}:${Math.round(p.rad)}:${p.folded ? 1 : 0}:${p.name}`,
    ),
  ].join(';');
  const key = `${inst.store.version()}|${k}|${shape}`;
  if (key !== inst.key) {
    inst.key = key;
    Object.assign(inst, { data, hidden: inst.store.hidden(), kinds: kindMap(inst.ctx) });
    rebuild(inst, model, k);
  }
  for (const [id, layer] of inst.layers) {
    const at = model.circles.get(id) || model.projects.get(id);
    if (!at) continue;
    layer.g.setAttribute('transform', `translate(${at.x} ${at.y})`);
    layer.g.classList.toggle('pln-dim', !!at.dim);
    layer.at = at;
  }
}

/** The pill at a point of the world, if any. */
function pillAt(inst, x, y) {
  for (const layer of inst.layers.values()) {
    if (!layer.at) continue;
    for (const box of layer.boxes) {
      const dx = Math.abs(x - layer.at.x - box.x);
      const dy = Math.abs(y - layer.at.y - box.y);
      if (dx <= box.pill.w / 2 / layer.k && dy <= L.PILL_H / 2 / layer.k)
        return {
          kind: 'planner-item',
          id: `${layer.job.id}/${box.pill.key}`,
          job: layer.job,
          pill: box.pill,
        };
    }
  }
  return null;
}

export function registerLayer(ctx, store) {
  const mounted = new Map(); // the layer's own <g> -> what is drawn there
  const projects = () => ctx.sdk.state.get().fleet?.projects || [];
  ctx.sdk.points.contribute('core.graph_layers', {
    id: LAYER,
    z: 55, // over the agents' names, under the selection
    mount(graph) {
      const inst = { ctx, g: graph.g, store, layers: new Map(), key: '', projects };
      inst.off = store.subscribe(() => graph.paint());
      mounted.set(graph.g, inst);
    },
    frame(graph) {
      const inst = mounted.get(graph.g);
      if (inst) frame(inst, graph);
    },
    destroy(graph) {
      const inst = mounted.get(graph.g);
      inst?.off();
      graph.g.replaceChildren();
      mounted.delete(graph.g);
    },
    hit(graph, x, y, { purpose }) {
      const inst = mounted.get(graph.g);
      return purpose === 'press' && inst ? pillAt(inst, x, y) : null;
    },
    tap(graph, found) {
      const inst = mounted.get(graph.g);
      if (inst && !inst.held) open(inst.ctx, found.job, found.pill);
    },
  });
  ctx.sdk.points.contribute('core.graph_controls', {
    id: 'planner.items',
    label: 'Items on the graph',
    icon: '☑',
    order: 80,
    hidden: () => ctx.sdk.state.get().session.role !== 'owner',
    run(event) {
      const hidden = store.hidden();
      const items = [...kindMap(ctx).values()].map((kind) => ({
        label: `${hidden.has(kind.kind) ? '☐' : '☑'} ${kind.label}s`,
        run: () => store.toggle(kind.kind),
      }));
      ctx.sdk.ui.menu(event.currentTarget || event.target, items, { title: 'Items on the graph' });
    },
  });
}
