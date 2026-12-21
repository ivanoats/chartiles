import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {fixture, loadInputs, observe} from '../scripts/shilshole-observations.mjs';
import {evaluate} from '../scripts/verify-shilshole.mjs';

const inputs = loadInputs();
const baseline = await observe(inputs);

// Change decoded data before observation so these tests exercise the adapter too.
async function altered(change) {
  return evaluate(await observe({...inputs, async readTile(x, y) {
    return change(structuredClone(await inputs.readTile(x, y)), x, y);
  }}));
}

test('pinned source, archive and inspection agree without claiming visual review', () => {
  const result = evaluate(baseline);
  assert.deepEqual(result.findings, []);
  assert.equal(result.passed, 29);
  assert.equal(result.matrix.LIGHTS.inspection, 'pass');
  assert.equal(result.matrix.WRECKS.humanReview, 'pending');
  assert.equal(result.matrix.DEPCNT.portrayal, 'untested');
  const ends = fixture.probes.filter(p => p.id.startsWith('end'));
  assert.equal(ends.length, 6);
  assert.equal(new Set(ends.map(p => p.lnam)).size, 5);
});

test('an empty east tile loses a crossing, not one of the six source endpoints', async () => {
  const result = await altered((records, x, y) => x === 10477 && y === 22874 ? [] : records);
  assert.equal(result.status, 'fail');
  const [finding] = result.findings;
  assert.equal(result.findings.length, 1);
  assert.equal(finding.stage, 'tile');
  assert.equal(finding.probe, 'east');
  assert.equal(finding.lnam, '0226EA1522131923');
  assert.deepEqual(finding.tile, [10477, 22874]);
  assert.equal(finding.expected.attributes.VALDCO, 91.4);
  assert.equal(finding.observed.status, 'missing');
});

test('a buffer copy confined to the other side cannot satisfy a crossing', async () => {
  const result = await altered((records, x, y) => {
    if (x === 10477 && y === 22874) {
      const line = records.find(f => f.properties.LNAM === '0226EA1522131923');
      const [lon, lat] = fixture.probes.find(p => p.id === 'east').xy;
      line.geometry = {type:'LineString', coordinates:[[lon - 0.00001, lat], [lon, lat]]};
    }
    return records;
  });
  assert.equal(result.findings[0].observed.status, 'missing geometry');
});

test('zero replacing an unknown wreck depth fails the tile and inspection', async () => {
  const result = await altered(records => {
    for (const f of records) if (f.properties.LNAM === '0226EA5A5C0C1923') f.properties.VALSOU = 0;
    return records;
  });
  assert.deepEqual(result.findings.map(c => [c.stage, c.probe]), [['tile','wreck'], ['inspection','wreck']]);
  const [tile, card] = result.findings;
  assert.equal(tile.expected.attributes.VALSOU, null);
  assert.equal(tile.observed.attributes.VALSOU, 0);
  assert.equal(card.observed.depthMeters, 0);
  assert.equal(result.matrix.WRECKS.geometry, 'pass');
});

test('a colocated buoy without a reference cannot supply light identity', async () => {
  const result = await altered(records => {
    for (const f of records) if (f.sourceLayer === 'BOYLAT') delete f.properties.LNAM_REFS;
    return records;
  });
  assert.equal(result.matrix.BOYLAT.attributes, 'fail');
  assert.equal(result.matrix.LIGHTS.inspection, 'fail');
});

test('source failures, incomplete observations and incomparable inputs stay distinct', () => {
  const changed = structuredClone(baseline);
  changed.source.wreck.xy[0] += 0.0001;
  assert.equal(evaluate(changed).findings[0].stage, 'source');
  delete changed.tile.red;
  assert.equal(evaluate(changed).matrix.LIGHTS.geometry, 'fail');
  for (const input of [{update:2}, {edition:2}, {sha256:'0'.repeat(64)}, {cell:'OTHER'}]) {
    const result = evaluate({...changed, input:{...changed.input, ...input}});
    assert.equal(result.status, 'incomparable');
    assert.equal(result.findings, undefined);
  }
  assert.equal(evaluate({...baseline, outputSha256:''}).status, 'incomparable');
  assert.equal(evaluate({...baseline, zoom:14}).status, 'incomparable');
  assert.equal(evaluate({...baseline, bounds:[]}).status, 'incomparable');
});

test('CLI distinguishes an absent engine from an explicitly partial comparison', () => {
  const run = (...args) => JSON.parse(execFileSync(process.execPath, ['scripts/verify-shilshole.mjs', ...args]));
  const control = run('--observations');
  assert.equal(control.tile57.status, 'untested');
  assert.deepEqual(control.observations, baseline);
  const compare = sample => JSON.parse(execFileSync(process.execPath,
    ['scripts/verify-shilshole.mjs', '--tile57'], {input: JSON.stringify(sample)}));
  const sample = {...control.observations, tools:{synthetic:'1'}};
  assert.equal(compare(sample).tile57.status, 'pass');
  sample.tile.green = {status:'unsupported'};
  sample.tile.red = {status:'ambiguous'};
  assert.throws(() => compare(sample), error => {
    const result = JSON.parse(error.stdout).tile57;
    assert.equal(result.status, 'partial');
    assert.deepEqual(result.findings.map(c => c.status), ['unsupported','ambiguous']);
    return error.status === 1;
  });
});

test('rejects a different source revision or altered fixture bytes before decoding', () => {
  for (const target of ['manifest.json', 'shilshole-depth.json', '.pmtiles']) {
    const loaded = loadInputs(name => {
      const data = readFileSync(new URL('./fixtures/' + name, import.meta.url));
      if (!name.endsWith(target)) return data;
      if (target !== 'manifest.json') return data.subarray(1);
      const manifest = JSON.parse(data);
      manifest.sources.find(s => s.name === fixture.input.cell).updn = '2';
      return JSON.stringify(manifest);
    });
    assert.equal(evaluate(loaded).status, 'incomparable');
  }
});

for (const shift of [0, 0.00001, 0.001]) {
  test('duplicate wreck identity is ambiguous even with longitude offset ' + shift, async () => {
    const result = await altered(records => {
      const wreck = records.find(f => f.properties.LNAM === '0226EA5A5C0C1923');
      if (!wreck) return records;
      const duplicate = structuredClone(wreck);
      duplicate.geometry.coordinates[0] += shift;
      if (shift) duplicate.properties.VALSOU = 0;
      return [...records, duplicate];
    });
    assert.equal(result.status, 'partial');
    assert.equal(result.matrix.WRECKS.geometry, 'ambiguous');
    assert.equal(result.matrix.WRECKS.inspection, 'ambiguous');
  });
}

test('rejects a crossing probe away from the vertical tile edge', async t => {
  const probe = fixture.probes.find(p => p.id === 'east');
  const original = probe.xy;
  t.after(() => { probe.xy = original; });
  probe.xy = [original[0] + 0.0001, original[1]];
  await assert.rejects(observe(inputs), /vertical edge/);
});
