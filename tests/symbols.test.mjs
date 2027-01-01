import assert from 'node:assert/strict';
import test from 'node:test';
import {createExpression, validateStyleMin} from '@maplibre/maplibre-gl-style-spec';
import {chartLayers, colors} from '../web/portrayal.mjs';
import {depthFigures, symbolFor} from '../web/symbols.mjs';

const names = ['M_COVR', 'LNDARE', 'COALNE', 'DEPARE', 'DRGARE', 'DEPCNT', 'SOUNDG', 'BOYLAT', 'BOYSAW', 'BOYSPP', 'BCNLAT', 'LIGHTS', 'WRECKS', 'UWTROC', 'OBSTRN'];
const counts = Object.fromEntries(names.map(name => [name, 1]));
const layers = chartLayers(counts);
const byId = id => layers.find(layer => layer.id === id);
const evaluate = (expression, properties, {zoom = 15, type = 'Point'} = {}) => {
  const {result, value} = createExpression(expression, 'layers[0].test');
  assert.equal(result, 'success', JSON.stringify(value));
  const answer = value.evaluate({zoom}, {type, properties});
  return answer?.toString();
};
const fills = symbol => symbol.shapes.flatMap(shape => shape.fill || []);

test('the chart style is valid and skips layers the archive does not have', () => {
  assert.deepEqual(validateStyleMin({version: 8, sources: {enc: {type: 'vector', url: 'pmtiles://x'}}, layers}), []);
  assert.deepEqual(chartLayers({...counts, WRECKS: 0}).filter(layer => layer['source-layer'] === 'WRECKS'), []);
});

test('overlays sit above depths and contours, below coastline, soundings and aids', () => {
  const order = chartLayers(counts, [{id: 'lanes', type: 'fill', source: 'other'}]).map(layer => layer.id);
  const lanes = order.indexOf('lanes');
  for (const id of ['DEPARE', 'DRGARE', 'LNDARE', 'DEPCNT']) assert.ok(order.indexOf(id) < lanes, id);
  for (const id of ['COALNE', 'SOUNDG', 'UWTROC', 'LIGHTS', 'BOYLAT']) assert.ok(order.indexOf(id) > lanes, id);
});

test('hazards and aids always draw, and crowded soundings keep the shallowest', () => {
  for (const id of ['WRECKS', 'UWTROC', 'OBSTRN', 'BOYLAT', 'BOYSPP', 'BCNLAT', 'LIGHTS']) {
    assert.equal(byId(id).layout['icon-allow-overlap'], true, id);
  }
  const key = byId('SOUNDG').layout['symbol-sort-key'];
  assert.ok(Number(evaluate(key, {depth_m: 1.2})) < Number(evaluate(key, {depth_m: 20})));
});

test('depth colors use the shallowest recorded depth and never guess', () => {
  const color = properties => evaluate(['to-color', byId('DEPARE').paint['fill-color']], properties, {type: 'Polygon'});
  const expected = value => evaluate(['to-color', value], {});
  assert.equal(color({DRVAL1: 0, DRVAL2: 18.2}), expected(colors.depths[0][1]));
  assert.equal(color({DRVAL1: -2.7, DRVAL2: 0}), expected(colors.drying));
  assert.equal(color({DRVAL1: 54.8}), expected(colors.depths.at(-1)[1]));
  assert.equal(color({DRVAL2: 54.8}), expected(colors.noData));
});

test('depth figures cut toward the shallow side', () => {
  assert.deepEqual(depthFigures(4.57), {whole: '4', decimal: '5', dries: false});
  assert.deepEqual(depthFigures('23.7'), {whole: '23', decimal: '7', dries: false});
  assert.deepEqual(depthFigures(45.9), {whole: '45', decimal: '', dries: false});
  assert.deepEqual(depthFigures(-0.91), {whole: '1', decimal: '', dries: true});
  // A higher drying height is shallower water.
  assert.deepEqual(depthFigures(-4.57), {whole: '4', decimal: '6', dries: true});
  for (const missing of [undefined, null, '', 'deep']) assert.equal(depthFigures(missing), null);
});

test('buoy and beacon symbols show recorded color and shape only', () => {
  const id = evaluate(byId('BOYLAT').layout['icon-image'], {BOYSHP: 1, COLOUR: '["3"]'});
  assert.equal(id, 'aid:BOYLAT|1|["3"]|');
  const red = fills(symbolFor(id)), green = fills(symbolFor('aid:BOYLAT|2|["4"]|'));
  assert.notDeepEqual(red, green);
  const body = symbol => symbol.shapes[1];
  assert.equal(body(symbolFor('aid:BOYLAT|4|["3","4","3"]|["1"]')).fill.length, 3);
  assert.notEqual(body(symbolFor('aid:BCNLAT|1|["3"]|')).d, body(symbolFor('aid:BCNLAT|1|["4"]|')).d);
  const unknown = fills(symbolFor('aid:BOYSPP|||'));
  assert.ok(!unknown.some(color => red.includes(color) && color !== '#ffffff'));
});

test('hazard symbols follow water level, category and depth', () => {
  const rock = {WATLEV: 4, VALSOU: -0.9};
  const image = byId('UWTROC').layout['icon-image'];
  assert.equal(symbolFor(evaluate(image, rock, {zoom: 13})).figures, undefined);
  assert.equal(symbolFor(evaluate(image, rock, {zoom: 15})).figures.dries, true);
  const shape = id => JSON.stringify(symbolFor(id).shapes);
  assert.equal(new Set(['3', '4', '5'].map(level => shape(`aid:UWTROC||${level}|`))).size, 3);
  // Only an obstruction that water can cover has a dotted outline.
  const dash = id => symbolFor(id).shapes[0].dash.length;
  for (const depth of ['', '-2.1']) {
    for (const level of ['1', '2', '7']) assert.equal(dash(`aid:OBSTRN||${level}|${depth}`), 0, level);
    for (const level of ['3', '4', '5', '']) assert.ok(dash(`aid:OBSTRN||${level}|${depth}`) > 0, level);
  }
  // A hazard with nothing recorded gets the dangerous symbol.
  assert.equal(shape('aid:UWTROC|||'), shape('aid:UWTROC||3|'));
  assert.equal(shape('aid:WRECKS|||'), shape('aid:WRECKS|2|3|'));
  assert.notEqual(shape('aid:WRECKS|1|3|'), shape('aid:WRECKS|2|3|'));
});

test('light and aid labels use chart notation and leave out what is not recorded', () => {
  const light = byId('LIGHTS-label').layout['text-field'];
  assert.equal(evaluate(light, {LITCHR: 2, SIGGRP: '(2)', COLOUR: '["3"]', SIGPER: 6, HEIGHT: 4.6, VALNMR: 5}), 'Fl(2) R 6s 4.6m 5M');
  assert.equal(evaluate(light, {LITCHR: 1, SIGGRP: '()', COLOUR: '["1","4"]'}), 'F WG');
  assert.equal(evaluate(light, {LITCHR: 99, COLOUR: '["3"]'}), '');
  const aid = byId('BOYLAT-label').layout['text-field'];
  assert.equal(evaluate(aid, {OBJNAM: 'Semiahmoo Bay Buoy 3'}), '3');
  assert.equal(evaluate(aid, {OBJNAM: 'Three Tree Point Yacht Club Racing Buoy North'}), '');
  assert.equal(evaluate(aid, {}), '');
});

test('unknown image ids draw nothing', () => {
  for (const id of ['', 'depth:', 'depth:x', 'aid:', 'aid:constructor|1', 'other']) assert.equal(symbolFor(id), null, id);
});
