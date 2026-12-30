// The writes a person makes: run them, say what happened, offer Undo.
import {
  UNDO_MS,
  deleteBody,
  doneBody,
  doneText,
  failText,
  scopeText,
  scopeTitle,
  undoBody,
} from '../lib/writes.js';
import { h } from './dom.js';

/** Run one write. A locked object is tried once more; a refusal is shown and the views reload.
 *  -> the answer, or null. */
export async function write(ctx, send, { again = true } = {}) {
  try {
    const answer = await send();
    ctx.changed();
    return answer;
  } catch (error) {
    const wait = error?.extra?.retry_after;
    ctx.toast(failText(error), { tone: error?.status === 409 ? 'warn' : 'error' });
    if (error?.status === 409 && wait && again) {
      await new Promise((done) => setTimeout(done, wait * 1000));
      return write(ctx, send, { again: false });
    }
    ctx.changed();
    return null;
  }
}

/** A toast with Undo; the same Undo is the shell's undo key. It runs once, however asked.
 *  `label` is text (the shell names it when an undo fails); `shown` may be a node for the toast. */
export function offerUndo(ctx, label, run, shown = label) {
  const undo = ctx.sdk.services.get('core.undo', '>=1,<2');
  let used = false;
  const once = async () => {
    if (used) return;
    used = true;
    await run();
  };
  const take = undo?.push({ label, run: once });
  ctx.toast(shown, {
    timeout: UNDO_MS,
    action: { label: 'Undo', run: () => (take ? take() : once()) },
  });
}

/** The checkbox: tick or untick now, offer Undo. */
export async function toggleDone(ctx, task, done, via = 'click') {
  const res = await write(ctx, () => ctx.client.doneTask(task.id, doneBody(task, done), via));
  if (!res) return null;
  const back = undoBody(res);
  if (back)
    offerUndo(ctx, doneText(task, done), () =>
      write(ctx, () => ctx.client.doneTask(task.id, back, 'click')),
    );
  else ctx.toast(doneText(task, done));
  return res;
}

/** "This event or all events?" for a repeating event: 'one' | 'all' | null (cancelled). */
export function askScope(ctx, verb, event) {
  return new Promise((resolve) => {
    let done = false;
    let sheet = null;
    const answer = (value) => {
      if (done) return;
      done = true;
      sheet.close();
      resolve(value);
    };
    const button = (scope, text, cls) =>
      h('button', {
        class: 'btn ' + cls,
        type: 'button',
        'data-testid': 'pln-scope-' + scope,
        text,
        onclick: () => answer(scope === 'cancel' ? null : scope),
      });
    const danger = verb === 'delete' ? 'danger' : '';
    sheet = ctx.sdk.ui.sheet(
      scopeTitle(verb),
      h(
        'div',
        { class: 'pln-item', 'data-testid': 'pln-scope' },
        h('p', { text: scopeText(verb, event.title || '(no title)') }),
        h(
          'div',
          { class: 'pln-actions' },
          button('cancel', 'Cancel', 'quiet'),
          button('all', 'All events', danger),
          button('one', 'This event', danger || 'primary'),
        ),
      ),
      { onClose: () => answer(null) },
    );
  });
}

/** Delete after a question; there is no undo here. -> whether it is gone. */
export async function deleteEvent(ctx, event) {
  let scope = null;
  if (event.recurring) {
    scope = await askScope(ctx, 'delete', event);
    if (!scope) return false;
  } else {
    const yes = await ctx.sdk.ui.confirm({
      title: 'Delete this event?',
      body: `“${event.title}” is removed from the calendar.`,
      confirmLabel: 'Delete',
      danger: true,
    });
    if (!yes) return false;
  }
  const res = await write(ctx, () =>
    ctx.client.deleteEvent(event.id, deleteBody(event, { scope }), 'click'),
  );
  if (res) ctx.toast(`Deleted ${event.title}${scope === 'all' ? ' (all events)' : ''}`);
  return !!res;
}

/** Link or unlink an item and an agent. Nothing is sent to the agent. */
export async function attach(ctx, item, ref, { remove = false } = {}) {
  const body = { agent: ref, [remove ? 'rm' : 'add']: [{ kind: item.kind, id: item.id }] };
  if (item.series && !remove) body.add[0].series = true; // the id is the series' own
  const res = await write(ctx, () => ctx.client.link(body, 'click'));
  if (!res) return false;
  const name = `@${item.kind}:${item.id}`;
  if (remove) ctx.toast(`Detached ${name}`);
  else
    ctx.toast(`Attached ${name}`, {
      action: {
        label: 'Insert in its chat too',
        run: () => ctx.insertInChat(ref, item.kind, item.id),
      },
    });
  return true;
}
