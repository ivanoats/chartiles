import assert from 'node:assert/strict';
import test from 'node:test';
import {describe} from '../web/bc-trial-text.mjs';

test('depth areas read as ranges and open ends claim no limit', () => {
  assert.equal(describe({kind: 'depth-area', shallow_m: 2, deep_m: 5}).title, '2–5 m');
  assert.equal(describe({kind: 'depth-area', shallow_m: 200}).title, 'Deeper than 200 m');
  assert.equal(describe({kind: 'depth-area', deep_m: 0}).title, 'Dries or above datum');
  assert.match(describe({kind: 'depth-area', shallow_m: 0, deep_m: 2}).note, /not a sounding/);
});

test('marks show their name, light and source, and say they are unverified', () => {
  const card = describe({kind: 'buoy', name: 'U64', light: 'Fl.R.4s\nBell', 'seamark:name': 'U64', 'seamark:type': 'buoy_lateral', 'seamark:light:colour': 'red'});
  assert.equal(card.title, 'U64');
  assert.equal(card.summary, 'Buoy · Fl.R.4s Bell');
  assert.match(card.note, /OpenStreetMap.*unverified/);
  assert.deepEqual(card.rows, [['light colour', 'red']]);
  assert.equal(describe({kind: 'wreck'}).title, 'Wreck');
});
