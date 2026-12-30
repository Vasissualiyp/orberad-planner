// The words a person reads for the state of an agent. Core's SDK does not offer its own word list
// to plugins, so this is a copy of it; an unknown id is never shown as it is.
const WORDS = {
  working: 'Working',
  needs_permission: 'Needs permission',
  waiting_input: 'Waiting for you',
  done: 'Done',
  idle: 'Idle',
  error: 'Error',
  limited: 'Limited',
  background: 'Background work',
  dead: 'Ended',
};

/** The display word of a card or chip: its `word`, else its `state`; "Unknown" for anything else. */
export const stateWord = (card) => WORDS[card?.word] || WORDS[card?.state] || 'Unknown';
