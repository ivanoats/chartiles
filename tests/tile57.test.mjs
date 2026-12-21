import assert from 'node:assert/strict';
import {evaluate} from '../scripts/verify-shilshole.mjs';
import {checkInputs} from '../scripts/tile57/run.mjs';
import test from 'node:test';
import {fixture, tileAt} from '../scripts/shilshole-observations.mjs';
import {observeTile57} from '../scripts/tile57/observations.mjs';

const buoy = fixture.probes.find(p => p.id === 'buoy1');
const wreck = fixture.probes.find(p => p.id === 'wreck');
const cell = fixture.input.cell;
const point = (probe, attrs) => ({geometry: {type: 'Point', coordinates: probe.xy},
  properties: {class: probe.layer, ...attrs}});

test('wrong input stops before any SDK command', () => {
  const files = [];
  assert.throws(() => checkInputs(name => {
    files.push(name);
    return Buffer.from('wrong edition');
  }), /Wrong NOAA ZIP/);
  assert.deepEqual(files, ['build/US5SEAGK.zip']);
});

test('source preserves a recorded zero and rejects a different identity', async () => {
  const feature = point(wreck, {VALSOU: '0'});
  const source = [feature, point(wreck, {LNAM: 'other'}), point(buoy, {}), point(buoy, {})];
  const result = await observeTile57(source, [], () => []);
  assert.equal(result.source.wreck.attributes.VALSOU, 0);
  assert.equal(result.source.buoy1.status, 'ambiguous');
  assert.equal(result.source.buoy2.status, 'missing');
  assert.equal(result.tile.wreck.status, 'missing');
});

test('collapse only identical buoy symbols within tolerance and in the right cell', async () => {
  const n = 2 ** fixture.zoom;
  const [x, y] = tileAt(buoy.xy);
  const [lon, lat] = buoy.xy;
  const pt = {x: (lon + 180) * n / 360 - x,
    y: (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) * n / 2 - y};
  const symbol = (attrs, name = cell) => ({geometry: {coordinates: [[pt]]},
    properties: {cell: name, class: 'BOYLAT', s57: JSON.stringify(attrs)}});
  const features = [symbol({COLOUR: '4'}), symbol({COLOUR: '4'}), symbol({}, 'other')];
  const read = (u, v) => u === x && v === y
    ? [{name: 'point_symbols', extent: 1, getFeatures: () => features}] : [];
  const {tile} = await observeTile57([], [], read);
  assert.equal(tile.buoy1.status, 'unsupported');
  assert.equal(tile.buoy2.status, 'missing');
  features[1] = symbol({COLOUR: '3'});
  assert.equal((await observeTile57([], [], read)).tile.buoy1.status, 'ambiguous');

  // Missing references must not mask a known colour mismatch at either stage.
  features[0] = symbol({COLOUR: '3'});
  const wrong = await observeTile57([point(buoy, {COLOUR: '3'})], [], read);
  const report = evaluate({...wrong, tools: {tile57: 'test'}, outputSha256: '0'.repeat(64)});
  assert.deepEqual(report.findings.filter(f => f.probe === buoy.id).map(f => [f.stage, f.status]),
    [['source', 'fail'], ['tile', 'fail']]);
});

test('native inspection needs an explicit unknown depth and cannot infer a buoy from a light', async () => {
  const picks = [
    {cell, probe: 'green', class: 'LIGHTS', report: {title: 'Fl G 2.5s'}},
    {cell, probe: 'wreck', class: 'WRECKS', attributes: {}, report: {rows: [{value: 'depth unknown'}]}}
  ];
  const inspect = async () => (await observeTile57([], picks, () => [])).inspection;
  assert.deepEqual(await inspect(), {green: {status: 'unsupported'}, red: {status: 'missing'},
    wreck: {depthMeters: null}});
  picks[1].attributes.VALSOU = '0';
  assert.deepEqual((await inspect()).wreck, {depthMeters: 0});
  picks.push(picks[0]);
  assert.equal((await inspect()).green.status, 'ambiguous');
});

test('a query label cannot override the picked wreck identity', async () => {
  const pick = {cell, probe: 'wreck', class: 'WRECKS', attributes: {LNAM: 'other'},
    report: {rows: [{value: 'depth unknown'}]}};
  const inspect = async picks => (await observeTile57([], picks, () => [])).inspection.wreck;
  assert.deepEqual(await inspect([pick]), {status: 'missing'});
  assert.deepEqual(await inspect([pick, {...pick, attributes: {LNAM: wreck.lnam}}]), {depthMeters: null});
});

test('nearby endpoints compete only across distinct contour features', async () => {
  const probe = fixture.probes.find(p => p.id === 'end1');
  const [lon, lat] = probe.xy;
  const contour = {
    geometry: {type: 'LineString', coordinates: [[lon + 0.000002, lat], probe.xy]},
    properties: {class: 'DEPCNT', VALDCO: '91.4'}
  };
  const observe = async features => (await observeTile57(features, [], () => [])).source.end1;
  assert.deepEqual(await observe([contour]), {xy: probe.xy, attributes: {VALDCO: 91.4}});
  assert.deepEqual(await observe([contour, structuredClone(contour)]), {status: 'ambiguous'});
});
