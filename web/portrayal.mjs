// Chart portrayal: which MapLibre layers draw the ENC features, and which
// symbol each feature gets. Shapes follow U.S. Chart No. 1 (public domain).
// They are drawn here from our own paths; no IHO symbol files are used, and
// this is not S-52 or S-101 portrayal. See docs/chart-symbols.md.
import {drawSymbol, symbolFor} from './symbols.mjs';

export const detailZoom = {M_COVR: 12, DEPCNT: 11, SOUNDG: 14, BOYLAT: 11, BOYSAW: 11, BOYSPP: 11, BCNLAT: 11, LIGHTS: 11, WRECKS: 12, UWTROC: 12, OBSTRN: 12};

export const colors = {
  noData: '#d5d9da', land: '#f0dfae', coast: '#5d5138', drying: '#b7cda0',
  // Shallowest recorded depth of each area, in metres. Fixed bands, not a vessel setting.
  depths: [[0, '#8fc4e2'], [1.8, '#a9d3ea'], [5.4, '#cbe5f2'], [18.2, '#f4f9fb']],
  contour: '#7f9fb0', shoal: '#8fc4e2', hazard: '#2b3439', label: '#2b3439', landLabel: '#5a4a26',
};

const mapFonts = ['Helvetica Neue', 'Arial', 'sans-serif'];
const attribute = name => ['to-string', ['get', name]];
const symbolId = (layer, ...names) => ['concat', `aid:${layer}`, ...names.flatMap(name => ['|', attribute(name)])];
const depthTint = ['case', ['!', ['has', 'DRVAL1']], colors.noData,
  ['step', ['to-number', ['get', 'DRVAL1']], colors.drying, ...colors.depths.flat()]];
const isPoint = ['==', ['geometry-type'], 'Point'];
const isArea = ['==', ['geometry-type'], 'Polygon'];

// "Semiahmoo Bay Buoy 3" -> "3". Longer last words are names, not designations.
const designation = ['let', 'words', ['split', attribute('OBJNAM'), ' '],
  ['let', 'last', ['at', ['-', ['length', ['var', 'words']], 1], ['var', 'words']],
    ['case', ['<=', ['length', ['var', 'last']], 3], ['var', 'last'], '']]];

const colourLetters = {'1': 'W', '3': 'R', '4': 'G', '6': 'Y'};
const colourCases = Object.entries(colourLetters).flatMap(([code, letter]) => [
  [[code, JSON.stringify([code])], letter],
  ...Object.entries(colourLetters).filter(([other]) => other !== code)
    .map(([other, second]) => [[`${code},${other}`, JSON.stringify([code, other])], letter + second]),
]);
const characters = {'1': 'F', '2': 'Fl', '3': 'LFl', '4': 'Q', '5': 'VQ', '6': 'UQ', '7': 'Iso', '8': 'Oc', '12': 'Mo', '28': 'Al'};
const withUnit = (name, unit) => ['case', ['has', name], ['concat', ' ', attribute(name), unit], ''];
// Chart notation such as "Fl(2) R 6s 5m 4M". An unlisted character gets no label, rather than a guess.
const lightLabel = ['let', 'character', ['match', attribute('LITCHR'), ...Object.entries(characters).flat(), ''],
  ['case', ['==', ['var', 'character'], ''], '', ['concat', ['var', 'character'],
    ['match', attribute('SIGGRP'), ['', '()', '(1)'], '', attribute('SIGGRP')], ' ',
    ['match', attribute('COLOUR'), ...colourCases.flat(), ''],
    withUnit('SIGPER', 's'), withUnit('HEIGHT', 'm'), withUnit('VALNMR', 'M')]]];

const label = (id, source, minzoom, layout, paint) => ({id, type: 'symbol', minzoom, source: 'enc', 'source-layer': source,
  layout: {'text-font': mapFonts, 'text-size': 11, 'text-padding': 3, ...layout},
  paint: {'text-color': colors.label, 'text-halo-color': 'rgba(255,255,255,0.9)', 'text-halo-width': 1.4, ...paint}});
const landName = (id, filter, minzoom, layout) => ({...label(id, 'LNDARE', minzoom,
  {'text-field': attribute('OBJNAM'), 'text-font': ['Georgia', 'serif'], 'text-max-width': 7, ...layout},
  {'text-color': colors.landLabel, 'text-halo-color': 'rgba(250,243,222,0.9)'}), filter});
const marker = (source, image, layout) => ({id: source, type: 'symbol', minzoom: detailZoom[source], source: 'enc', 'source-layer': source,
  filter: isPoint, layout: {'icon-image': image, 'icon-allow-overlap': true, 'icon-padding': 0,
    'icon-size': ['interpolate', ['linear'], ['zoom'], 11, 0.7, 15, 1], ...layout}});
// Depth figures join a hazard only where soundings show too.
const hazard = (source, category) => [
  {id: `${source}-area`, type: 'fill', minzoom: detailZoom[source], source: 'enc', 'source-layer': source,
    filter: isArea, paint: {'fill-color': colors.shoal, 'fill-opacity': 0.5}},
  {id: `${source}-extent`, type: 'line', minzoom: detailZoom[source], source: 'enc', 'source-layer': source,
    filter: ['!', isPoint], layout: {'line-cap': 'round'},
    paint: {'line-color': colors.hazard, 'line-width': 1.6, 'line-dasharray': [0.1, 2]}},
  marker(source, ['step', ['zoom'], symbolId(source, category, 'WATLEV'), detailZoom.SOUNDG, symbolId(source, category, 'WATLEV', 'VALSOU')]),
];
const line = (source, color, width, extra = {}) => ({id: source, type: 'line', minzoom: detailZoom[source] || 0, source: 'enc', 'source-layer': source,
  layout: {'line-join': 'round'}, paint: {'line-color': color, 'line-width': width, ...extra}});
const fill = (source, color) => ({id: source, type: 'fill', source: 'enc', 'source-layer': source, filter: isArea, paint: {'fill-color': color}});
const mark = (source, shape = 'BOYSHP') => [
  marker(source, symbolId(source, shape, 'COLOUR', 'COLPAT'), {'icon-anchor': 'bottom', 'icon-offset': [0, 5]}),
  label(`${source}-label`, source, 13, {'text-field': designation, 'text-anchor': 'left', 'text-offset': [0.95, -0.9]}),
];

/** Layers for the ENC source, bottom to top. `overlays` go above the depth
 * areas and contours, and below the coastline, soundings and aids. */
export function chartLayers(counts, overlays = []) {
  const layers = [
    fill('DEPARE', depthTint),
    fill('DRGARE', depthTint),
    {...line('DRGARE', colors.contour, 1.2, {'line-dasharray': [4, 3]}), id: 'DRGARE-extent', minzoom: 11},
    fill('LNDARE', colors.land),
    line('DEPCNT', colors.contour, ['case', ['in', attribute('VALDCO'), ['literal', ['5.4', '18.2']]], 1.2, 0.7]),
    label('DEPCNT-label', 'DEPCNT', 13, {'text-field': ['step', ['to-number', ['get', 'VALDCO']], '', 0.1, attribute('VALDCO')],
      'symbol-placement': 'line', 'symbol-spacing': 350, 'text-size': 10},
    {'text-color': '#527689'}),
    ...overlays,
    line('COALNE', colors.coast, ['interpolate', ['linear'], ['zoom'], 8, 0.6, 14, 1.5]),
    line('M_COVR', '#98a3a6', 1, {'line-dasharray': [6, 4]}),
    // Islets that NOAA records as a point or a line have no area to fill.
    {id: 'LNDARE-extent', type: 'line', minzoom: 11, source: 'enc', 'source-layer': 'LNDARE', filter: ['==', ['geometry-type'], 'LineString'],
      paint: {'line-color': colors.coast, 'line-width': 2.5}},
    {id: 'LNDARE-islet', type: 'circle', minzoom: 11, source: 'enc', 'source-layer': 'LNDARE', filter: isPoint,
      paint: {'circle-color': colors.land, 'circle-radius': 3, 'circle-stroke-color': colors.coast, 'circle-stroke-width': 1.2}},
    {id: 'SOUNDG', type: 'symbol', minzoom: detailZoom.SOUNDG, source: 'enc', 'source-layer': 'SOUNDG', filter: isPoint,
      layout: {'icon-image': ['concat', 'depth:', attribute('depth_m')], 'icon-allow-overlap': false, 'icon-padding': 3,
        // Where soundings compete for room, keep the shallowest.
        'symbol-sort-key': ['to-number', ['get', 'depth_m']]}},
    // Islet names wait for a closer zoom and give way to the larger islands.
    landName('LNDARE-islet-label', isPoint, 13, {'text-size': 11, 'text-anchor': 'top', 'text-offset': [0, 0.4]}),
    landName('LNDARE-label', isArea, 10, {'text-size': 13, 'text-padding': 50}),
    ...hazard('OBSTRN', 'CATOBS'),
    ...hazard('UWTROC', 'NATSUR'),
    ...hazard('WRECKS', 'CATWRK'),
    label('LIGHTS-label', 'LIGHTS', 14, {'text-field': lightLabel, 'text-anchor': 'left', 'text-offset': [2.4, 1.1], 'text-size': 10}),
    // A flare must not hide the soundings or names beside it.
    marker('LIGHTS', symbolId('LIGHTS', 'COLOUR'), {'icon-ignore-placement': true}),
    ...mark('BCNLAT', 'BCNSHP'),
    ...mark('BOYSPP'), ...mark('BOYSAW'), ...mark('BOYLAT'),
  ];
  return layers.filter(layer => layer.source !== 'enc' || counts[layer['source-layer']]);
}

export function installImages(map) {
  const addImage = id => {
    if (map.hasImage(id)) return;
    const symbol = symbolFor(id);
    if (symbol) map.addImage(id, drawSymbol(symbol, 2), {pixelRatio: 2});
  };
  // Resolve images before MapLibre returns a tile worker's image dependencies.
  // styleimagemissing is a notification after that response is assembled.
  map.setMissingStyleImageResolver(addImage);
}

const legend = [
  ['Aids to navigation', [
    ['aid:BOYLAT|2|4|', 'Can buoy'], ['aid:BOYLAT|1|3|', 'Nun buoy'], ['aid:BOYLAT|4|3|', 'Pillar buoy'],
    ['aid:BOYLAT|4|3,4,3|1', 'Preferred channel'], ['aid:BOYSPP|3|6|', 'Special purpose'], ['aid:BOYSPP|4||', 'Color not recorded'],
    ['aid:BCNLAT|1|4|', 'Green daybeacon'], ['aid:BCNLAT|1|3|', 'Red daybeacon'],
    ['aid:LIGHTS|1', 'White or yellow light'], ['aid:LIGHTS|3', 'Red light'], ['aid:LIGHTS|4', 'Green light']]],
  ['Hazards', [
    ['aid:UWTROC||3|', 'Rock, always under water'], ['aid:UWTROC||4|', 'Rock, covers and uncovers'], ['aid:UWTROC||5|', 'Rock, awash'],
    ['aid:WRECKS|2|3|', 'Dangerous wreck'], ['aid:WRECKS|1|3|', 'Other wreck'], ['aid:WRECKS|5|2|', 'Wreck, partly visible'],
    ['aid:OBSTRN||3|2.1', 'Obstruction and its depth'], ['aid:OBSTRN|1|3|', 'Obstruction, depth unknown']]],
  ['Depths in metres', [['depth:4.5', 'Sounding, 4.5 m'], ['depth:-0.9', 'Dries, 0.9 m above datum']]],
];

const depthLegend = [[colors.drying, 'Dries'], ...colors.depths.map(([from, color], i) =>
  [color, colors.depths[i + 1] ? `${from}–${colors.depths[i + 1][0]} m` : `${from} m and deeper`]),
[colors.land, 'Land'], [colors.noData, 'No depth recorded']];

/** `extra` holds more sections, each a title and its [mark element, text] rows. */
export function renderLegend(container, extra = []) {
  const section = (title, rows) => {
    const heading = document.createElement('h3'), items = document.createElement('ul');
    heading.textContent = title;
    for (const [mark, text] of rows) {
      mark.setAttribute('aria-hidden', 'true');
      const item = document.createElement('li');
      item.append(mark, text);
      items.append(item);
    }
    container.append(heading, items);
  };
  for (const [title, entries] of legend) section(title, entries.map(([id, text]) => {
    const image = drawSymbol(symbolFor(id), 2), canvas = document.createElement('canvas');
    canvas.width = image.width; canvas.height = image.height;
    canvas.style.width = `${image.width / 2}px`;
    // Lights leave room on every side for a flare; the list doesn't need all of it.
    if (image.height > 90) canvas.style.margin = '-8px 0';
    canvas.getContext('2d').putImageData(image, 0, 0);
    return [canvas, text];
  }));
  for (const [title, rows] of extra) if (rows.length) section(title, rows);
  section('Shallowest depth in the area', depthLegend.map(([color, text]) => {
    const swatch = document.createElement('span');
    swatch.className = 'swatch'; swatch.style.background = color;
    return [swatch, text];
  }));
}
