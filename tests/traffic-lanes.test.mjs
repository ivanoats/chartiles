import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {validateStyleMin} from '@maplibre/maplibre-gl-style-spec';
import {laneLegend, trafficLaneLayers} from '../web/traffic-lanes.mjs';
import {cardOrder, describeFeature} from '../web/feature-cards.mjs';

const names = ['TSSLPT', 'TSEZNE', 'TSSBND', 'PRCARE', 'TWRTPT', 'RCTLPT'];
const counts = Object.fromEntries(names.map(name => [name, 1]));

test('a release without lane data adds no layers', () => {
  assert.deepEqual(trafficLaneLayers({DEPARE: 5, TSSLPT: 0}), []);
});
test('the lane layers form a valid style and draw every lane layer', () => {
  const layers = trafficLaneLayers(counts);
  const style = {version: 8, sources: {enc: {type: 'vector', url: 'pmtiles://x'}}, layers};
  assert.deepEqual(validateStyleMin(style), []);
  assert.deepEqual(new Set(layers.map(layer => layer['source-layer'])), new Set(names));
});
test('the legend explains every lane layer the map draws, and only those', () => {
  assert.deepEqual(new Set(laneLegend(counts).map(([id]) => id)), new Set(names));
  assert.deepEqual(laneLegend({TSSLPT: 3, PRCARE: 0}).map(([id]) => id), ['TSSLPT']);
});
test('the border releases carry every lane layer the map draws', () => {
  for (const name of ['cape-flattery-to-border', 'puget-sound-to-border']) {
    const config = JSON.parse(readFileSync(new URL(`../pipeline/${name}.json`, import.meta.url)));
    for (const layer of names) assert.ok(config.layers.includes(layer), `${name}: ${layer}`);
  }
});
test('a lane card gives the charted direction and keeps north, zero, apart from missing', () => {
  const card = describeFeature({source_layer: 'TSSLPT', ORIENT: 330, INFORM: 'Northbound Puget Sound Traffic Lane'});
  assert.equal(card.title, 'Traffic lane');
  assert.ok(card.rows.some(([k, v]) => k === 'Direction of traffic' && v === '330° true'));
  assert.ok(card.rows.some(([k, v]) => k === 'NOAA note' && v.startsWith('Northbound')));
  assert.match(card.note, /not live traffic/);
  assert.ok(describeFeature({source_layer: 'TWRTPT', ORIENT: 0}).rows.some(([k, v]) => k === 'Route direction' && v === '0° true'));
  assert.ok(!describeFeature({source_layer: 'TSEZNE'}).rows.some(([k]) => /direction/i.test(k)));
});
test('cards put a lane boundary line before the areas around it', () => {
  const clicked = ['TSSLPT', 'PRCARE', 'TSSBND', 'LIGHTS'].map(source_layer => ({source_layer}));
  assert.deepEqual(cardOrder(clicked).map(feature => feature.source_layer), ['TSSBND', 'LIGHTS', 'TSSLPT', 'PRCARE']);
});
