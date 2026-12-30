// The planner's routes and the shape of their answers, in one place.
const BASE = '/api/x/planner/';
const enc = encodeURIComponent;

export function createClient(sdk) {
  const get = (path, query) => sdk.api.get(BASE + path, query);
  // the server knows two proofs of a person: a drag or a finger counts as a click
  const post = (path, body, via = 'click') =>
    sdk.api.post(BASE + path, body, { via: via === 'key' ? 'key' : 'click' });
  return {
    status: () => get('status'),
    agenda: ({ from, to, tz }) => get('agenda', { from, to, tz }),
    calendar: ({ from, to }) => get('calendar', { from, to }),
    event: (id) => get(`events/${enc(id)}`),
    addEvent: (body, via) => post('events', body, via),
    editEvent: (id, body, via) => post(`events/${enc(id)}/edit`, body, via),
    deleteEvent: (id, body, via) => post(`events/${enc(id)}/delete`, body, via),
    sync: (via) => post('calendar/sync', {}, via),
    setCalendar: (id, body, via) => post(`calendars/${enc(id)}`, body, via),
    tasks: (query) => get('tasks', query),
    task: (id, query) => get(`tasks/${enc(id)}`, query),
    addTask: (body, via) => post('tasks', body, via),
    editTask: (id, body, via) => post(`tasks/${enc(id)}/edit`, body, via),
    doneTask: (id, body, via) => post(`tasks/${enc(id)}/done`, body, via),
    commentTask: (id, body, via) => post(`tasks/${enc(id)}/comment`, body, via),
    plan: async (item, over, via) =>
      (await post('start', { ...over, item, dry_run: true }, via)).plan,
    start: (item, over, via) => post('start', { ...over, item }, via),
    links: (refs) => get('links', { agents: refs.join(',') }),
    link: (body, via) => post('links', body, via),
    items: () => get('items'),
    changeItems: (target, body, via) => post(`items/${enc(target)}`, body, via),
    resolve: (tokens) => get('resolve', { refs: tokens.join(',') }),
    /** Core's directory completion and start choices, for the start sheet. */
    choices: (query) => sdk.api.get('/api/new/choices', query),
    complete: (host, path) => sdk.api.get('/api/new/complete', { host, path }),
    models: (kind, host) => sdk.api.get('/api/models', { kind, host }),
  };
}

export const zone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

/** The sentence for a failed read. */
export function errText(error) {
  if (error?.code === 'viewer') return 'Not available on this device.';
  if (error?.code === 'upstream' || error?.code === 'unavailable')
    return 'Your assistant did not answer. Try again.';
  return error?.message || 'Something went wrong.';
}

/** The link between an agent and the item it was started for: "task/bridge/t101". */
export function parseRef(value) {
  const found = /^(task|event)\/[a-z][a-z0-9-]*\/([A-Za-z0-9_.-]{1,64})$/.exec(String(value || ''));
  return found ? { kind: found[1], id: found[2] } : null;
}
