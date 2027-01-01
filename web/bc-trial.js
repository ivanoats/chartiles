// Trial viewer for the BC layer. It is separate from main.js, which reads only NOAA charts.
import * as maplibregl from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import {PMTiles, Protocol} from 'pmtiles';
import 'maplibre-gl/dist/maplibre-gl.css';
import './style.css';
import './bc-trial.css';
import {describe, markKey} from './bc-trial-text.mjs';

// The single-file preview supplies these; served pages fetch them.
const embedded = globalThis.chartilesTrial;
maplibregl.setWorkerUrl(embedded?.workerUrl || workerUrl);
const protocol = new Protocol();
maplibregl.addProtocol('pmtiles', protocol.tile);
const $ = id => document.querySelector(id);

const DEPTH_COLORS = [[0, '#9fcfe3'], [2, '#b3daea'], [5, '#c8e5f0'], [10, '#daeef5'], [20, '#e8f5f9'], [50, '#f2f9fb'], [100, '#f8fcfd'], [200, '#fdfefe']];
const DRIES = '#c3d3a4';
const LAND = '#e9dfc2';

async function start() {
  const root = new URL('./bc-trial-data/', location.href);
  const manifest = embedded?.manifest || await (async () => {
    const response = await fetch(new URL('manifest.json', root));
    if (!response.ok) throw new Error('No trial data. Run pipeline/build_bc.py first; see docs/bc-trial.md.');
    return response.json();
  })();
  const sources = {};
  for (const [name, item] of Object.entries(manifest.archives)) {
    let url = new URL(item.pmtiles_url, root).href;
    if (embedded) {
      url = name;
      protocol.add(new PMTiles(embedded.source(name)));
    }
    sources[name] = {type: 'vector', url: `pmtiles://${url}`, attribution: item.attribution};
  }
  const shallow = ['coalesce', ['get', 'shallow_m'], -1];
  const layers = [
    {id: 'background', type: 'background', paint: {'background-color': '#d9dddd'}},
    {id: 'depth_areas', type: 'fill', source: 'depths', 'source-layer': 'depth_areas', paint: {'fill-antialias': false,
      'fill-color': ['step', shallow, DRIES, ...DEPTH_COLORS.flat()]}},
    {id: 'depth_contours', type: 'line', source: 'depths', 'source-layer': 'depth_contours', minzoom: 10, paint: {
      'line-color': '#5f8a9b', 'line-width': ['match', ['get', 'depth_m'], [5, 10], 1.2, 0.6]}},
    {id: 'land', type: 'fill', source: 'marks', 'source-layer': 'land', paint: {'fill-color': LAND}},
    {id: 'docks', type: 'line', source: 'marks', 'source-layer': 'docks', minzoom: 13, paint: {'line-color': '#6b6455', 'line-width': 1.5}},
    {id: 'coastline', type: 'line', source: 'marks', 'source-layer': 'coastline', paint: {'line-color': '#635e4d', 'line-width': 1}},
    {id: 'marks', type: 'symbol', source: 'marks', 'source-layer': 'marks', minzoom: 9, layout: {
      'icon-image': ['concat', 'mark:', ['get', 'kind'], ':', ['coalesce', ['get', 'color'], '']], 'icon-allow-overlap': true}},
  ];
  const bounds = [manifest.bounds.slice(0, 2), manifest.bounds.slice(2)];
  const map = new maplibregl.Map({container: 'map', bounds, fitBoundsOptions: {padding: 20}, minZoom: 8, maxZoom: 17, hash: !embedded,
    style: {version: 8, sources, layers}});
  map.setMissingStyleImageResolver(id => {
    const [prefix, kind, color] = id.split(':');
    if (prefix === 'mark' && markKey[kind] && !map.hasImage(id)) map.addImage(id, symbolImage(markKey[kind].symbol, inkFor(kind, color)), {pixelRatio: 2});
  });
  map.addControl(new maplibregl.NavigationControl());
  map.addControl(new maplibregl.ScaleControl({unit: 'nautical'}), 'top-left');
  map.on('error', event => { $('#status').textContent = `Map error: ${event.error.message}`; });
  map.getCanvas().style.cursor = 'crosshair';
  const inspect = point => {
    const near = [[point.x - 8, point.y - 8], [point.x + 8, point.y + 8]];
    const marks = map.queryRenderedFeatures(near, {layers: ['marks']});
    const land = map.queryRenderedFeatures(point, {layers: ['land']});
    const water = land.length ? [] : map.queryRenderedFeatures(point, {layers: ['depth_areas']}).slice(0, 1);
    const unique = [...new Map([...marks, ...water].map(f => [f.properties.osm_id ?? 'water', f.properties])).values()];
    $('#details').replaceChildren(...(unique.length ? unique.map(card) : [land.length ? 'Land' : 'Nothing here. Blank areas do not mean clear water.']));
  };
  map.on('click', event => inspect(event.point));
  // Arrow keys move the map, so this reads it without a mouse.
  $('#inspect-centre').addEventListener('click', () => inspect(map.project(map.getCenter())));
  map.once('load', () => { $('#inspect-centre').disabled = false; });
  describePage(manifest, map);
  window.chartilesTrialMap = map;
}

function inkFor(kind, color = '') {
  if (['rock', 'wreck', 'obstruction'].includes(kind)) return '#8e2345';
  if (kind === 'light') return '#865298';
  if (color.startsWith('red')) return '#c0262d';
  if (color.startsWith('green')) return '#177245';
  if (color.startsWith('yellow')) return '#a17a00';
  return '#364b44';
}

function symbolImage(text, ink) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 48;
  const context = canvas.getContext('2d');
  Object.assign(context, {font: 'bold 36px sans-serif', textAlign: 'center', textBaseline: 'middle', lineWidth: 6, strokeStyle: '#fff', fillStyle: ink});
  context.strokeText(text, 24, 24);
  context.fillText(text, 24, 24);
  return context.getImageData(0, 0, 48, 48);
}

function card(properties) {
  const {title, summary, note, rows} = describe(properties);
  const article = document.createElement('article');
  const add = (tag, text, parent = article) => { const el = document.createElement(tag); el.textContent = text; parent.append(el); return el; };
  add('h3', title);
  if (summary) add('p', summary);
  add('p', note);
  if (rows.length) {
    const list = add('dl', '');
    for (const [name, value] of rows) { add('dt', name, list); add('dd', value, list); }
  }
  return article;
}

function describePage(manifest, map) {
  const item = (list, mark, text) => { const li = document.createElement('li'); li.append(mark, text); $(list).append(li); };
  const swatch = color => { const span = document.createElement('span'); span.className = 'swatch'; span.style.background = color; return span; };
  item('#depth-key', swatch(DRIES), 'Dries');
  DEPTH_COLORS.forEach(([from, color], i) => item('#depth-key', swatch(color), DEPTH_COLORS[i + 1] ? `${from}–${DEPTH_COLORS[i + 1][0]} m` : `Over ${from} m`));
  const counts = manifest.archives.marks.counts;
  for (const [kind, {symbol, name}] of Object.entries(markKey)) {
    const span = document.createElement('span');
    span.className = 'symbol'; span.textContent = symbol; span.style.color = inkFor(kind);
    item('#mark-key', span, `${name} (${counts[kind] || 0})`);
  }
  $('#gaps').textContent = counts.rock ? manifest.limitations[1] + '.'
    : 'OpenStreetMap has no rocks mapped on the Canadian side of this area. These waters have many, so treat every blank area as unknown.';
  for (const [text, url] of Object.values(manifest.archives).flatMap(a => a.credits)) {
    const line = document.createElement('li'), link = document.createElement('a');
    link.href = url; link.textContent = text;
    line.append(link); $('#sources').append(line);
  }
  const shown = {'Depth colours': ['depth_areas'], 'Depth contours': ['depth_contours'], 'Buoys, lights and hazards': ['marks'], Docks: ['docks']};
  for (const [name, ids] of Object.entries(shown)) {
    const label = document.createElement('label'), input = document.createElement('input');
    input.type = 'checkbox'; input.checked = true;
    input.addEventListener('change', () => ids.forEach(id => map.setLayoutProperty(id, 'visibility', input.checked ? 'visible' : 'none')));
    label.append(input, ` ${name}`); $('#layers').append(label);
  }
  const size = Object.values(manifest.archives).reduce((sum, a) => sum + a.bytes, 0) / 1048576;
  $('#status').textContent = `Built ${manifest.built_at.slice(0, 10)} · ${size.toFixed(1)} MiB · marks from ${manifest.archives.marks.release.split('from ').pop()}`;
}

start().catch(error => { $('#status').textContent = error.message; });
