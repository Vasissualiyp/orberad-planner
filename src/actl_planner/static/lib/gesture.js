// The gesture classifier of the calendar's move and resize: is this a click, a hold, a drag or a
// scroll? No DOM here: node-testable.
export const HOLD_MS = 450, // a finger holds this long before it lifts an event
  SLOP = 8,
  TOUCH_SLOP = 10;

/** `down(x, y, t, pointerType) -> 'undecided'`; `move(x, y, t) -> 'undecided'|'carry'|'cancel'`
 *  (carry: moved > slop before holdMs, mouse/pen, or at any time when not `holdable`; cancel: touch
 *  moved > touchSlop, a scroll); `tick(t) -> 'hold'|null` (once, when t - t0 >= holdMs and still
 *  within slop, only when `holdable`); `up(t) -> 'click'|'hold-click'|'end'`. */
export function createGesture({
  holdMs = HOLD_MS,
  slop = SLOP,
  touchSlop = TOUCH_SLOP,
  holdable = false,
} = {}) {
  let x0 = 0,
    y0 = 0,
    t0 = 0,
    touch = false,
    st = 'undecided', // undecided | hold | carry | cancel
    moved = false;
  const far = (x, y) => Math.hypot(x - x0, y - y0) > (touch ? touchSlop : slop);
  return {
    down(x, y, t, type) {
      x0 = x;
      y0 = y;
      t0 = t;
      touch = type === 'touch';
      st = 'undecided';
      moved = false;
      return 'undecided';
    },
    move(x, y, t) {
      if (st === 'carry' || st === 'cancel') return st;
      if (!far(x, y)) return 'undecided';
      moved = true;
      if (st === 'hold') return 'undecided'; // a held chip is the holder's; a lifted chip never becomes a carry
      if (touch) return (st = 'cancel');
      if (holdable && t - t0 >= holdMs) {
        st = 'hold'; // the tick did not run yet: the hold wins
        return 'undecided';
      }
      return (st = 'carry');
    },
    tick(t) {
      if (holdable && st === 'undecided' && !moved && t - t0 >= holdMs) {
        st = 'hold';
        return 'hold';
      }
      return null;
    },
    up() {
      return st === 'carry' || st === 'cancel' || (st === 'hold' && moved)
        ? 'end'
        : st === 'hold'
          ? 'hold-click'
          : 'click';
    },
  };
}
