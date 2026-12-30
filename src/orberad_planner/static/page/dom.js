// A small element builder and what else the views share. Text only ever becomes text nodes.
const PREFIX = 'orberad.planner.';
const SVG = 'http://www.w3.org/2000/svg';

const usable = (kid) => kid !== null && kid !== undefined && kid !== false && kid !== '';

/** `h(tag, attrs, ...kids)`: class, text, dataset, style (CSS properties), on<event>, boolean
 *  properties (checked, disabled, hidden, selected); anything else is an attribute. */
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs || {})) setOne(el, name, value);
  el.append(...kids.flat(2).filter(usable));
  return el;
}
function setOne(el, name, value) {
  if (value === undefined || value === null) return;
  if (name === 'class') el.className = value;
  else if (name === 'text') el.textContent = String(value);
  else if (name === 'dataset') Object.assign(el.dataset, value);
  else if (name === 'style') for (const [k, v] of Object.entries(value)) el.style.setProperty(k, v);
  else if (typeof value === 'function') el.addEventListener(name.slice(2), value);
  else if (['checked', 'disabled', 'hidden', 'selected'].includes(name)) el[name] = !!value;
  else if (name === 'value') el.value = value;
  else el.setAttribute(name, String(value));
}
export function svg(tag, attrs = {}) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}
/** Replace the children of `el`. */
export const clear = (el, ...kids) => el.replaceChildren(...kids.flat(2).filter(usable));
export function debounce(fn, ms) {
  let timer = 0;
  const out = (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
  out.cancel = () => clearTimeout(timer);
  return out;
}
export const isPhone = () => matchMedia('(max-width: 719px)').matches;
/** A choice kept on this device (localStorage orberad.planner.*). */
export function load(key, fallback) {
  try {
    const found = JSON.parse(localStorage.getItem(PREFIX + key));
    return found ?? fallback;
  } catch {
    return fallback;
  }
}
export function save(key, value) {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value));
  } catch {
    // storage is off or full: the choice lasts as long as the page
  }
}
/** A `#rrggbb` of a source, else nothing: it goes into a style property. */
export const safeColour = (c) => (/^#[0-9a-fA-F]{6}$/.test(c || '') ? c : '');
/** An "Open" button for an http(s) address of a source; null for anything else. */
export function openLink(url, label = 'Open') {
  if (!/^https?:\/\//i.test(url || '')) return null;
  return h('a', {
    class: 'btn',
    href: url,
    target: '_blank',
    rel: 'noopener noreferrer',
    text: label,
  });
}
