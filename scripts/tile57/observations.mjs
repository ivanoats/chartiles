import {isDeepStrictEqual} from 'node:util';
import {distance, fixture, positions, tileAt} from '../shilshole-observations.mjs';

function degrees(point, x, y, extent) {
  const n = 2 ** fixture.zoom;
  const lon = (x + point.x / extent) * 360 / n - 180;
  const lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + point.y / extent) / n))) * 180 / Math.PI;
  return [lon, lat];
}

function* parts(geometry, properties, line, x, y, extent) {
  const coordinates = geometry.coordinates.map(part =>
    part.map(point => degrees(point, x, y, extent)));
  if (line) {
    yield {geometry: {type: 'MultiLineString', coordinates}, properties};
  } else {
    for (const xy of coordinates.flat()) yield {geometry: {type: 'Point', coordinates: xy}, properties};
  }
}

function* tileFeatures(layers, x, y, probe) {
  const line = probe.layer === 'DEPCNT';
  for (const layer of layers) {
    if (layer.name !== (line ? 'lines' : 'point_symbols')) continue;
    for (const {geometry, properties: p} of layer.getFeatures()) {
      if (p.cell !== fixture.input.cell || p.class !== probe.layer) continue;
      const properties = {...JSON.parse(p.s57), class: p.class};
      yield* parts(geometry, properties, line, x, y, layer.extent);
    }
  }
}

function normalize(key, value) {
  if (value == null) return null;
  if (['COLOUR', 'LNAM_REFS'].includes(key)) return String(value).split(',');
  if (['SIGPER', 'LITCHR', 'VALDCO', 'VALSOU'].includes(key)) {
    if (typeof value === 'number') return value;
    if (typeof value === 'string' && value.trim() && Number.isFinite(Number(value))) return Number(value);
    throw new Error('Invalid measurement for ' + key);
  }
  return value;
}

// Single-cell source export. The MLT reader also filters by cell before matching.
function candidates(features, probe) {
  const near = [];
  for (const {geometry, properties: p} of features) {
    if (p.class !== probe.layer || (p.LNAM != null && p.LNAM !== probe.lnam)) continue;
    // Multiple endpoints or crossings of one feature are one candidate.
    const [xy] = positions(geometry, probe)
      .sort((a, b) => distance(a, probe.xy) - distance(b, probe.xy));
    if (xy && distance(xy, probe.xy) <= fixture.toleranceMeters) near.push({xy, p});
  }
  return near;
}

function match(features, probe, fromTile) {
  const near = candidates(features, probe);
  if (!near.length) return {status: 'missing'};
  // tile57 emits two symbol components for each entrance buoy.
  const pair = fromTile && probe.layer === 'BOYLAT' && near.length === 2
    && isDeepStrictEqual(near[0], near[1]);
  if (near.length > 1 && !pair) return {status: 'ambiguous'};
  const {xy, p} = near[0];
  const attributes = {};
  for (const key of Object.keys(probe.attributes)) attributes[key] = normalize(key, p[key]);
  if (probe.layer === 'BOYLAT' && p.LNAM_REFS == null) {
    const availableMatch = Object.entries(probe.attributes).every(([key, expected]) =>
      key === 'LNAM_REFS' || isDeepStrictEqual(attributes[key], expected));
    if (availableMatch) return {status: 'unsupported'};
  }
  return {xy, attributes};
}

function inspect(picks, probe) {
  const matches = picks.filter(p => p.probe === probe.id && p.cell === fixture.input.cell
    && p.class === probe.layer
    && (p.attributes?.LNAM == null || p.attributes.LNAM === probe.lnam));
  if (!matches.length) return {status: 'missing'};
  if (matches.length > 1) return {status: 'ambiguous'};
  const {report, attributes} = matches[0];
  if (probe.layer === 'LIGHTS') {
    // A matching title alone cannot establish the explicit buoy relationship.
    if (report.title === probe.inspection.notation) return {status: 'unsupported'};
    return {notation: report.title};
  }
  if (attributes.VALSOU != null) return {depthMeters: normalize('VALSOU', attributes.VALSOU)};
  return report.rows.some(row => row.value === 'depth unknown')
    ? {depthMeters: null} : {status: 'missing'};
}

export async function observeTile57(source, picks, readTile) {
  const {id, input, bounds, zoom} = fixture;
  const result = {id, input, bounds, zoom, source: {}, tile: {}, inspection: {}};
  for (const probe of fixture.probes) {
    const [x, y] = probe.tile ?? tileAt(probe.xy);
    const layers = await readTile(x, y);
    result.source[probe.id] = match(source, probe, false);
    result.tile[probe.id] = match(tileFeatures(layers, x, y, probe), probe, true);
    if (probe.inspection) result.inspection[probe.id] = inspect(picks, probe);
  }
  return result;
}
