import {readFileSync} from 'node:fs';
import {isDeepStrictEqual, parseArgs} from 'node:util';
import {distance, fixture, loadInputs, observe} from './shilshole-observations.mjs';

function compare(probe, stage, actual) {
  const inspection = stage === 'inspection';
  const expected = inspection ? probe.inspection : {xy: probe.xy, attributes: probe.attributes};
  const context = {stage, probe: probe.id, cell: fixture.input.cell, layer: probe.layer,
    lnam: probe.lnam, xy: probe.xy, tile: probe.tile};
  if (['unsupported', 'ambiguous', 'untested'].includes(actual?.status)) {
    return {...context, status: actual.status};
  }
  const xy = actual?.xy;
  const geometry = Array.isArray(xy) && xy.length === 2 && xy.every(Number.isFinite)
    && distance(xy, probe.xy) <= fixture.toleranceMeters;
  const attributes = isDeepStrictEqual(expected.attributes, actual?.attributes);
  const pass = inspection ? isDeepStrictEqual(expected, actual) : geometry && attributes;
  return {...context, status: pass ? 'pass' : 'fail', expected, observed: actual ?? null,
    ...(!inspection && {geometry, attributes})};
}

function summarize(values) {
  if (!values.length) return 'untested';
  if (values.includes('fail')) return 'fail';
  return values.every(v => v === values[0]) ? values[0] : 'partial';
}

function coverage(checks, layer) {
  const subset = checks.filter(c => c.layer === layer);
  const stage = name => subset.filter(c => c.stage === name);
  const field = key => summarize(stage('tile').map(c =>
    c[key] === undefined ? c.status : c[key] ? 'pass' : 'fail'));
  return {
    extraction: summarize(stage('source').map(c => c.status)),
    attributes: field('attributes'), geometry: field('geometry'),
    inspection: summarize(stage('inspection').map(c => c.status)),
    portrayal: 'untested', humanReview: 'pending'
  };
}

export function evaluate(result) {
  if (result == null) return {status: 'untested'};
  if (result.incomparable) return {status: 'incomparable', reason: result.incomparable};
  for (const key of ['id', 'input', 'zoom', 'bounds']) {
    if (!isDeepStrictEqual(result[key], fixture[key])) {
      return {status: 'incomparable', reason: key, expected: fixture[key], observed: result[key]};
    }
  }
  const {tools, outputSha256} = result;
  if (typeof outputSha256 !== 'string' || !/^[a-f0-9]{64}$/.test(outputSha256) || !tools || typeof tools !== 'object'
      || Array.isArray(tools) || !Object.keys(tools).length
      || !Object.values(tools).every(v => typeof v === 'string' && v.trim())) {
    return {status: 'incomparable', reason: 'missing tool versions or output digest'};
  }
  const checks = [];
  for (const stage of ['source', 'tile', 'inspection']) {
    for (const probe of fixture.probes) {
      if (stage === 'inspection' && !probe.inspection) continue;
      checks.push(compare(probe, stage, result[stage]?.[probe.id]));
    }
  }
  const layers = new Set(checks.map(c => c.layer));
  const matrix = Object.fromEntries([...layers].map(layer => [layer, coverage(checks, layer)]));
  return {status: summarize(checks.map(c => c.status)), tools, outputSha256, matrix,
    passed: checks.filter(c => c.status === 'pass').length, total: checks.length,
    findings: checks.filter(c => c.status !== 'pass')};
}

async function main() {
  const {values} = parseArgs({options: {tile57: {type: 'string'}, observations: {type: 'boolean'}}});
  const inputs = loadInputs();
  const local = inputs.incomparable ? inputs : await observe(inputs);
  const chartiles = evaluate(local);
  const tile57 = values.tile57 === undefined ? {status: 'untested'}
    : evaluate(JSON.parse(readFileSync(values.tile57, 'utf8')));
  const {id, notice, input, bounds, zoom} = fixture;
  const report = {id, notice, input, bounds, zoom, chartiles, tile57};
  if (values.observations) report.observations = local;
  console.log(JSON.stringify(report, null, 2));
  if (chartiles.status !== 'pass' || (values.tile57 !== undefined && tile57.status !== 'pass')) {
    process.exitCode = 1;
  }
}

if (import.meta.main) await main();
