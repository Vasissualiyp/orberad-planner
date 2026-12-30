// Calendar: drag an event to another day or time (Google-like), or pull its lower edge. One
// delegated pointer controller; the rules are in movelogic.js.
// The browser's own drag is off for these chips (no `draggable`: its few-pixel threshold started it
// on every real hand's jitter). The start comes from the pure gesture classifier
// (lib/gesture.createGesture, slop 8 px): a mouse lifts the chip on the first real movement, a
// finger after HOLD_MS (a quicker move is a scroll). Over the grid the release reschedules on a
// 15-minute grid; once the pointer leaves the calendar the event is handed to the shell's drag (a
// message box, an agent card), no synthetic events.
import { createGesture, HOLD_MS, SLOP } from '../lib/gesture.js';
import { dayLen, toS } from '../lib/time.js';
import { h } from '../page/dom.js';
import {
  endMinuteAt,
  label,
  movedTo,
  resizedTo,
  sameEnd,
  sameSlot,
  targetOf,
} from './movelogic.js';
import { percent } from './layout.js';

const MOVABLE = '.pln-cal-ev[data-movable]';

/** Delegated on the calendar body. host: { find(id) -> event|null, onMove(event, moved, via),
 *  onResize(event, moved, via), handoff(event, pointerEvent), idle() }. Returns
 *  {busy(), remove()}: while busy the grid under the pointer must not be drawn again. */
export function install(body, host) {
  const c = { body, host, st: null, swallow: false };
  c.onKey = (e) => {
    if (e.key === 'Escape' && c.st && c.st.lifted) {
      e.preventDefault();
      e.stopPropagation();
      cleanup(c);
    }
  };
  const handlers = [
    ['pointerdown', (e) => down(c, e)],
    ['pointermove', (e) => move(c, e), { passive: false }],
    ['pointerup', (e) => up(c, e)],
    ['pointercancel', (e) => c.st && e.pointerId === c.st.id && cleanup(c)],
    // belt and braces: none of these chips starts a native drag
    ['dragstart', (e) => e.target.closest?.(MOVABLE) && e.preventDefault(), true],
    ['click', (e) => click(c, e), true],
    ['contextmenu', (e) => c.st && e.target.closest?.(MOVABLE) && e.preventDefault()],
  ];
  for (const [name, fn, how] of handlers) body.addEventListener(name, fn, how);
  return {
    busy: () => !!c.st,
    remove() {
      cleanup(c);
      for (const [name, fn, how] of handlers) body.removeEventListener(name, fn, how);
    },
  };
}

function cleanup(c) {
  const st = c.st;
  if (!st) return;
  clearTimeout(st.timer);
  clearInterval(st.scroll);
  st.chip.classList.remove('pln-cal-lifted', 'pln-cal-sizing');
  if (st.height !== undefined) st.chip.style.setProperty('height', st.height);
  try {
    st.chip.releasePointerCapture(st.id);
  } catch {
    // the chip or the pointer is gone
  }
  st.float?.remove();
  st.mark?.remove();
  st.over?.classList.remove('pln-cal-over');
  document.body.classList.remove('pln-cal-moving');
  document.removeEventListener('keydown', c.onKey, true);
  c.st = null;
  c.host.idle();
}

/** The pointer left the calendar (more than 24 px outside its box). */
function out(c, x, y) {
  const r = c.body.getBoundingClientRect();
  return x < r.left - 24 || x > r.right + 24 || y < r.top - 24 || y > r.bottom + 24;
}

function down(c, e) {
  if (e.button > 0 || !e.isPrimary || c.st) return;
  const chip = e.target.closest?.(MOVABLE);
  if (!chip) return;
  const event = c.host.find(chip.dataset.id);
  if (!event) return;
  const touch = e.pointerType === 'touch';
  const resize = !!e.target.closest('.pln-cal-handle');
  const gesture = createGesture({ holdable: touch });
  gesture.down(e.clientX, e.clientY, performance.now(), e.pointerType);
  c.st = {
    chip,
    ev: event,
    gesture,
    resize,
    id: e.pointerId,
    x: e.clientX,
    y: e.clientY,
    x0: e.clientX,
    y0: e.clientY,
    via: touch ? 'touch' : 'drag',
    lifted: false,
    timer: 0,
  };
  if (resize) e.preventDefault();
  else if (touch)
    c.st.timer = setTimeout(() => {
      if (c.st && c.st.gesture.tick(performance.now()) === 'hold') lift(c, e);
    }, HOLD_MS);
}

/** The floating label by the pointer. */
function floating(title) {
  const float = h(
    'div',
    { class: 'pln-cal-float', hidden: true },
    h('b', { text: title }),
    h('small'),
  );
  document.body.append(float);
  return float;
}

function lift(c, source) {
  const st = c.st;
  if (!st || st.lifted) return;
  st.lifted = true;
  try {
    st.chip.setPointerCapture(st.id);
  } catch {
    // the pointer is gone
  }
  st.chip.classList.add(st.resize ? 'pln-cal-sizing' : 'pln-cal-lifted');
  if (st.resize) st.height = st.chip.style.height;
  document.body.classList.add('pln-cal-moving');
  st.float = floating(st.ev.title);
  st.scroll = setInterval(() => {
    if (c.st && c.st.edge) {
      c.body.scrollTop += c.st.edge * 12;
      place(c, source);
    }
  }, 40);
  document.addEventListener('keydown', c.onKey, true);
  if (st.via === 'touch' && navigator.vibrate) navigator.vibrate(12);
  place(c, source);
}

function move(c, e) {
  const st = c.st;
  if (!st || e.pointerId !== st.id) return;
  st.x = e.clientX;
  st.y = e.clientY;
  if (!st.lifted) {
    if (st.resize) {
      if (Math.hypot(st.x - st.x0, st.y - st.y0) < 3) return;
    } else {
      const r = st.gesture.move(st.x, st.y, performance.now());
      if (r === 'cancel') return cleanup(c); // a finger that moves before the hold is scrolling
      if (r !== 'carry') return;
    }
    lift(c, e); // a mouse: the first real movement (past the slop) lifts the chip
  }
  e.preventDefault();
  place(c, e);
}

const edge = (c, y) => {
  const r = c.body.getBoundingClientRect();
  return y < r.top + 36 && y > r.top - 4 ? -1 : y > r.bottom - 36 && y < r.bottom + 4 ? 1 : 0;
};

function place(c, source) {
  const st = c.st;
  st.float.style.setProperty('transform', `translate(${st.x + 12}px, ${st.y + 12}px)`);
  st.float.hidden = false;
  st.edge = edge(c, st.y);
  if (st.resize) return size(st);
  const t = targetOf(document.elementFromPoint(st.x, st.y), st.y);
  if (st.over && (!t || st.over !== t.el)) {
    st.over.classList.remove('pln-cal-over');
    st.over = null;
  }
  if (st.mark && (!t || st.mark.parentNode !== t.el)) {
    st.mark.remove();
    st.mark = null;
  }
  st.target = t && { day: t.day, minute: t.minute };
  if (!t) return leave(c, source);
  const moved = movedTo(st.ev, t.day, st.ev.all_day ? null : t.minute);
  st.moved = moved;
  st.float.querySelector('small').textContent = label(moved);
  if (t.minute != null && !st.ev.all_day) return dropMark(st, t, moved);
  t.el.classList.add('pln-cal-over');
  st.over = t.el;
}

/** Outside the columns: no drop; outside the calendar the shell takes the event over. */
function leave(c, source) {
  const st = c.st;
  st.moved = null;
  st.float.querySelector('small').textContent = '';
  if (!out(c, st.x, st.y)) return;
  const event = st.ev;
  cleanup(c);
  c.host.handoff(event, source);
}

/** A block where it would land. */
function dropMark(st, t, moved) {
  if (!st.mark) {
    st.mark = h('div', { class: 'pln-cal-drop' });
    t.el.append(st.mark);
  }
  const len = dayLen(t.day);
  st.mark.style.setProperty('top', percent((t.minute * 60) / len));
  st.mark.style.setProperty(
    'height',
    percent(Math.max(0.022, (toS(moved.end) - toS(moved.start)) / len)),
  );
}

/** The lower edge follows the pointer, in the column the event is in. */
function size(st) {
  const col = st.chip.closest('.pln-cal-col');
  if (!col) return;
  const r = col.getBoundingClientRect();
  const day = col.dataset.day;
  const moved = resizedTo(st.ev, day, endMinuteAt(st.y, r.top, r.height));
  st.moved = moved;
  st.target = { day };
  st.float.querySelector('small').textContent = label(moved);
  const top = parseFloat(st.chip.style.top) / 100;
  const end = (toS(moved.end) - toS(col.dataset.from)) / dayLen(day);
  st.chip.style.setProperty('height', percent(Math.max(0.01, end - top)));
}

function up(c, e) {
  const st = c.st;
  if (!st || e.pointerId !== st.id) return;
  const far = Math.hypot(st.x - st.x0, st.y - st.y0) > (st.resize ? 3 : SLOP);
  const changed =
    st.lifted &&
    st.moved &&
    st.target &&
    far &&
    !(st.resize ? sameEnd(st.ev, st.moved) : sameSlot(st.ev, st.moved));
  const resize = st.resize;
  cleanup(c);
  // a lift that did not move is a click: the sheet opens
  if (changed || resize) swallowClick(c);
  if (changed) (resize ? c.host.onResize : c.host.onMove)(st.ev, st.moved, st.via);
}
function swallowClick(c) {
  c.swallow = true;
  setTimeout(() => (c.swallow = false), 50);
}
function click(c, e) {
  if (!c.swallow) return;
  c.swallow = false;
  e.preventDefault();
  e.stopPropagation();
}
