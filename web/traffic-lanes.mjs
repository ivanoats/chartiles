// Shipping lanes from NOAA's traffic separation data. Simplified, not S-52 portrayal.
// Change the look here: main.js only places these layers in the chart.
export const laneColor = '#b0489a';

const fills = {TSEZNE: 0.28, PRCARE: 0.1, TSSLPT: 0.06, TWRTPT: 0.06, RCTLPT: 0.03};
// Two-way routes are marked at both ends; the other lanes point the way traffic flows.
const arrows = {TSSLPT: 'lane:one-way', TWRTPT: 'lane:two-way', RCTLPT: 'lane:recommended'};
const marks = {PRCARE: 'lane:caution'};
// Arrows and caution marks would crowd the chart when zoomed out; the tints still show there.
const symbolZoom = 9;

/** MapLibre layers for the lane data a chart release has, in drawing order. */
export function trafficLaneLayers(counts) {
  const has = ([id]) => counts[id] > 0;
  const base = id => ({source: 'enc', 'source-layer': id});
  const areas = Object.entries(fills).filter(has).map(([id, opacity]) => ({id, type: 'fill', ...base(id),
    filter: ['==', ['geometry-type'], 'Polygon'], paint: {'fill-color': laneColor, 'fill-opacity': opacity, 'fill-antialias': false}}));
  const edges = [['TSSBND']].filter(has).map(([id]) => ({id, type: 'line', ...base(id),
    paint: {'line-color': laneColor, 'line-width': 1.25, 'line-dasharray': [6, 3]}}));
  const symbol = ([id, image]) => ({id: `${id}-symbol`, type: 'symbol', minzoom: symbolZoom, ...base(id),
    layout: {'icon-image': image, 'icon-padding': 12,
      ...(arrows[id] ? {'icon-rotate': ['get', 'ORIENT'], 'icon-rotation-alignment': 'map'} : {})}});
  return [...areas, ...edges, ...Object.entries({...arrows, ...marks}).filter(has).map(symbol)];
}

// Paths on a 32 by 48 canvas, pointing north.
const shapes = {
  'lane:one-way': {path: 'M16 3 29 18H21V45H11V18H3Z'},
  'lane:two-way': {path: 'M16 3 29 17H21V31H29L16 45 3 31H11V17H3Z'},
  'lane:recommended': {path: 'M16 3 29 18H21V45H11V18H3Z', dash: [5, 3]},
  'lane:caution': {path: 'M16 9 30 35H2ZM16 18V26M16 29.5V31.5'},
};

function drawShape(ctx, {path, dash = []}) {
  ctx.lineJoin = 'round';
  const outline = new Path2D(path);
  ctx.lineWidth = 5; ctx.strokeStyle = 'rgba(255, 255, 255, 0.7)'; ctx.stroke(outline);
  ctx.setLineDash(dash);
  ctx.lineWidth = 2.5; ctx.strokeStyle = laneColor; ctx.stroke(outline);
}

export function installLaneImages(map) {
  map.once('style.load', () => {
    for (const [id, shape] of Object.entries(shapes)) {
      const canvas = document.createElement('canvas');
      canvas.width = 32; canvas.height = 48;
      const ctx = canvas.getContext('2d');
      drawShape(ctx, shape);
      map.addImage(id, ctx.getImageData(0, 0, canvas.width, canvas.height), {pixelRatio: 2});
    }
  });
}

const legend = {
  TSSLPT: 'One-way traffic lane', TWRTPT: 'Two-way route', RCTLPT: 'Recommended direction of traffic',
  TSEZNE: 'Separation zone', TSSBND: 'Edge of a traffic scheme', PRCARE: 'Precautionary area',
};

/** Legend entries for the lane data a chart release has. */
export const laneLegend = counts => Object.entries(legend).filter(([id]) => counts[id] > 0);

/** The mark for one legend entry, with its tint, at two pixels per CSS pixel. */
export function drawLaneMark(id) {
  const canvas = document.createElement('canvas');
  canvas.width = 72; canvas.height = 52;
  const ctx = canvas.getContext('2d'), shape = shapes[arrows[id] || marks[id]];
  if (fills[id]) {
    ctx.globalAlpha = fills[id]; ctx.fillStyle = laneColor; ctx.fillRect(0, 2, canvas.width, canvas.height - 4);
    ctx.globalAlpha = 1;
  }
  if (shape) { ctx.translate(20, 2); drawShape(ctx, shape); }
  if (id === 'TSSBND') {
    ctx.setLineDash([15, 7.5]); ctx.lineWidth = 2.5; ctx.strokeStyle = laneColor;
    ctx.beginPath(); ctx.moveTo(0, 26); ctx.lineTo(72, 26); ctx.stroke();
  }
  canvas.style.width = '36px';
  return canvas;
}
