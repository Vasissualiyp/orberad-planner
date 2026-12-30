// Your own name and colour for a calendar, kept by the server and seen on all your devices.
import { h, safeColour } from './dom.js';
import { field } from './fields.js';
import { write } from './actions.js';

const letterChip = (c) =>
  h('b', {
    class: 'pln-letter',
    'aria-hidden': 'true',
    style: { '--c': safeColour(c.colour) },
    text: c.letter,
  });

/** The calendars to choose from; `calendars` as the calendar view holds them. */
export function calendarsSheet(ctx, calendars) {
  const list = h(
    'ul',
    { class: 'pln-rows', 'data-testid': 'pln-cals' },
    calendars.map((c) =>
      h(
        'li',
        { class: 'pln-row' },
        letterChip(c),
        h('span', { class: 'pln-main pln-name', text: c.name }),
        h('button', {
          type: 'button',
          class: 'btn quiet',
          'data-testid': 'pln-cal-rename-' + c.id,
          'aria-label': `name and colour of ${c.name}`,
          text: 'Change',
          onclick: () => renameSheet(ctx, c),
        }),
      ),
    ),
  );
  ctx.sdk.ui.sheet('Names and colours', list);
}

function renameSheet(ctx, calendar) {
  const name = h('input', {
    type: 'text',
    maxlength: '60',
    placeholder: calendar.name,
    value: calendar.own?.name || '',
    'data-testid': 'pln-cal-name',
  });
  const colour = h('input', {
    type: 'color',
    value: safeColour(calendar.colour) || '#4f8cff',
    'data-testid': 'pln-cal-colour',
  });
  let sheet = null;
  const send = async (body) => {
    const done = await write(ctx, () => ctx.client.setCalendar(calendar.id, body, 'click'));
    if (!done) return;
    sheet.close();
    ctx.toast('Calendar updated');
  };
  // a colour that was not touched stays the source's, so that it can change there
  let picked = !!calendar.own?.colour;
  colour.addEventListener('input', () => (picked = true));
  const form = h(
    'form',
    {
      class: 'pln-form',
      onsubmit: (event) => {
        event.preventDefault();
        send({ name: name.value.trim(), colour: picked ? colour.value : '' });
      },
    },
    h('div', { class: 'pln-fields' }, field('Name', name, 'pln-wide'), field('Colour', colour)),
    h(
      'div',
      { class: 'pln-actions' },
      h('button', {
        type: 'button',
        class: 'btn',
        'data-testid': 'pln-cal-reset',
        text: 'Reset',
        onclick: () => send({ name: '', colour: '' }),
      }),
      h('button', {
        type: 'submit',
        class: 'btn primary',
        'data-testid': 'pln-cal-save',
        text: 'Save',
      }),
    ),
  );
  sheet = ctx.sdk.ui.sheet(`Calendar ${calendar.name}`, form);
}
