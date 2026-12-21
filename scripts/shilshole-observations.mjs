import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {isDeepStrictEqual} from 'node:util';
import {VectorTile} from '@mapbox/vector-tile';
import {PbfReader} from 'pbf';
import {PMTiles} from 'pmtiles';
import {describeFeature, list} from '../web/feature-cards.mjs';

const read = name => readFileSync(new URL('../tests/fixtures/' + name, import.meta.url));
const digest = data => createHash('sha256').update(data).digest('hex');
export const fixture = JSON.parse(read('shilshole-case.json'));

// Local metres per degree around Shilshole. Only used for small offsets.
export function distance([x, y], [lon, lat]) {
  return Math.hypot((x - lon) * 75100, (y - lat) * 111200);
}

export function loadInputs(readFixture = read) {
  const {chartiles, input, bounds, zoom} = fixture;
  const manifest = JSON.parse(readFixture('browser-charts/manifest.json'));
  const cell = manifest.sources.find(s => s.name === input.cell);
  if (cell?.sha256 !== input.sha256 || cell.edtn !== String(input.edition)
      || cell.updn !== String(input.update) || manifest.sha256 !== chartiles.outputSha256
      || !isDeepStrictEqual(manifest.bounds, bounds) || manifest.maxzoom !== zoom) {
    return {incomparable: 'browser archive manifest'};
  }
  const extracts = {};
  for (const [name, hash] of Object.entries(chartiles.extracts)) {
    const bytes = readFixture(name);
    if (digest(bytes) !== hash) return {incomparable: name};
    extracts[name] = JSON.parse(bytes);
  }
  const bytes = readFixture('browser-charts/' + manifest.sha256 + '.pmtiles');
  if (digest(bytes) !== manifest.sha256) return {incomparable: 'PMTiles digest'};
  const archive = new PMTiles({
    getKey: () => manifest.sha256,
    getBytes: async (offset, length) => ({
      data: Uint8Array.from(bytes.subarray(offset, offset + length)).buffer
    })
  });
  const source = [...extracts['shilshole-features.json'], ...extracts['shilshole-hazards.json'],
    ...extracts['shilshole-depth.json'].DEPCNT];
  const tiles = new Map();
  async function readTile(x, y) {
    const key = x + '/' + y;
    if (!tiles.has(key)) {
      const data = await archive.getZxy(zoom, x, y);
      const layers = data ? new VectorTile(new PbfReader(data.data)).layers : {};
      const features = [];
      for (const name of new Set(fixture.probes.map(p => p.layer))) {
        const layer = layers[name];
        for (let i = 0; i < (layer?.length ?? 0); i++) {
          features.push({...layer.feature(i).toGeoJSON(x, y, zoom), sourceLayer: name});
        }
      }
      tiles.set(key, features);
    }
    return tiles.get(key);
  }
  return {source, readTile};
}

export function tileAt([lon, lat]) {
  const n = 2 ** fixture.zoom;
  return [Math.floor((lon + 180) / 360 * n),
    Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * n)];
}

// Intersect the actual edge, not the outer limit of the encoder's buffer.
// A segment must extend into this tile's interior to count on this side.
function crossings(line, probe) {
  const [edge] = probe.xy;
  const boundary = (edge + 180) / 360 * 2 ** fixture.zoom;
  const [xTile, yTile] = probe.tile;
  if (!Number.isInteger(boundary) || ![boundary - 1, boundary].includes(xTile)
      || tileAt(probe.xy)[1] !== yTile) {
    throw new Error(probe.id + ' must lie on a vertical edge of the specified tile');
  }
  const side = xTile === boundary ? 1 : -1;
  const points = [];
  for (let i = 1; i < line.length; i++) {
    const [x, y] = line[i - 1], [u, v] = line[i];
    const a = (x - edge) * side, b = (u - edge) * side;
    if (Math.min(a, b) <= 0 && Math.max(a, b) > 0) {
      points.push([edge, y + (v - y) * (edge - x) / (u - x)]);
    }
  }
  return points;
}

export function positions(geometry, probe) {
  const {type, coordinates} = geometry;
  if (probe.layer !== 'DEPCNT') return type === 'Point' ? [coordinates] : [];
  if (!['LineString', 'MultiLineString'].includes(type)) return [];
  const lines = type === 'LineString' ? [coordinates] : coordinates;
  return lines.flatMap(line => probe.tile ? crossings(line, probe) : [line[0], line.at(-1)]);
}

function observation(features, probe) {
  const matches = features.filter(({properties: p, sourceLayer}) =>
    p.source_cell === fixture.input.cell && p.source_layer === probe.layer
    && (sourceLayer ?? p.source_layer) === probe.layer && p.LNAM === probe.lnam
    && p.feature_key === [p.source_cell, p.source_layer, p.LNAM].join(':'));
  if (!matches.length) return {status: 'missing'};
  if (probe.layer !== 'DEPCNT' && matches.length > 1) return {status: 'ambiguous'};
  const candidates = matches.flatMap(feature => positions(feature.geometry, probe)
    .map(xy => ({xy, feature, offset: distance(xy, probe.xy)})));
  candidates.sort((a, b) => a.offset - b.offset);
  if (!candidates.length) return {status: 'missing geometry'};
  const close = candidates.filter(c => c.offset <= fixture.toleranceMeters);
  if (new Set(close.map(c => c.feature)).size > 1) return {status: 'ambiguous'};
  const {xy, feature} = candidates[0];
  const attributes = {};
  for (const key of Object.keys(probe.attributes)) {
    const value = feature.properties[key];
    attributes[key] = ['COLOUR', 'LNAM_REFS'].includes(key) ? list(value) : value ?? null;
  }
  return {xy, attributes, feature};
}

function inspect(feature, features) {
  const card = describeFeature(feature, features);
  if (card.kind === 'WRECKS') {
    if (card.summary === 'Depth not recorded') return {depthMeters: null};
    const depth = /^(-?\d+(?:\.\d+)?) m charted depth$/.exec(card.summary);
    return depth ? {depthMeters: Number(depth[1])} : {unrecognized: card.summary};
  }
  const rows = Object.fromEntries(card.rows);
  const match = /^Shilshole Bay Entrance Lighted Buoy ([12])$/.exec(card.title);
  return {buoy: match && rows['Buoy association'] === 'Explicit ENC reference' ? Number(match[1]) : null,
    notation: rows['Chart notation'] ?? null};
}

export async function observe({source, readTile}) {
  const {id, input, chartiles, zoom, bounds} = fixture;
  const result = {id, input, zoom, bounds, tools: {...chartiles.tools, node: process.version},
    outputSha256: chartiles.outputSha256, source: {}, tile: {}, inspection: {}};
  for (const probe of fixture.probes) {
    const features = await readTile(...(probe.tile ?? tileAt(probe.xy)));
    for (const [stage, records] of [['source', source], ['tile', features]]) {
      const {feature, ...value} = observation(records, probe);
      result[stage][probe.id] = value;
      if (stage === 'tile' && probe.inspection) {
        result.inspection[probe.id] = feature ? inspect(feature, features) : value;
      }
    }
  }
  return result;
}
