// The fields of the forms.
import { h } from './dom.js';

export const field = (label, control, cls = '') =>
  h('label', { class: 'field ' + cls }, h('span', { text: label }), control);
export const input = (type, name, extra = {}) => {
  const el = h('input', { type, name, 'aria-label': name, ...extra });
  return el;
};
export function select(name, options, value) {
  const el = h(
    'select',
    { name, 'aria-label': name },
    options.map(([v, text]) => h('option', { value: v, text })),
  );
  el.value = value ?? '';
  return el;
}
export const check = (name, label, on) => {
  const box = h('input', { type: 'checkbox', name, checked: on });
  return { box, el: h('label', { class: 'pln-check' }, box, h('span', { text: label })) };
};
export const errorLine = () => h('p', { class: 'pln-err', role: 'alert', hidden: true });
export function showError(el, why) {
  el.textContent = why || '';
  el.hidden = !why;
}
