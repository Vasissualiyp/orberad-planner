import assert from 'node:assert/strict';
import { test } from 'node:test';

import { stateWord } from '../../src/orberad_planner/static/lib/words.js';

test('an agent state is shown in words, never as its id', () => {
  assert.equal(
    stateWord({ word: 'needs_permission', state: 'needs_permission' }),
    'Needs permission',
  );
  assert.equal(stateWord({ word: 'background', state: 'working' }), 'Background work');
  assert.equal(stateWord({ state: 'waiting_input' }), 'Waiting for you');
  assert.equal(stateWord({ state: 'dead' }), 'Ended');
  assert.equal(stateWord({ word: 'some_new_state' }), 'Unknown');
  assert.equal(stateWord(undefined), 'Unknown');
});
