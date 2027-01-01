// Chart symbols as plain data. symbolFor() is pure, so the choice of symbol can
// be tested without a browser; drawSymbol() paints the result on a canvas.
// Coordinates are CSS pixels with the charted position at 0,0.
import {list, numericValue} from './s57-attributes.mjs';

const ink = '#2b3439';
const shoal = '#a9d3ea';
const drying = '#b7cda0';
const paints = {'1': '#ffffff', '2': '#2b3439', '3': '#d8344a', '4': '#1f9d57', '5': '#2f6fb5', '6': '#f5c928', '7': '#9aa5a9', '8': '#8a5a34', '9': '#e8a317', '11': '#f0802b'};
const unknownPaint = '#c9d0d2';
const flares = {'1': '#f5c928', '3': '#d8344a', '4': '#1f9d57', '6': '#f5c928'};
const flareAngle = {'1': -45, '6': -45, '3': -75, '4': -15};
const otherFlare = '#b0489a';

// Chart No. 1 Q20-Q25: each leans or tapers, so the shape reads without its color.
const buoyShapes = {
  '1': 'M-7,-3C-5,-9 -1,-14 3,-16C5,-12 6,-8 6.5,-3Z',
  '2': 'M-7,-3L-4,-14H8L5,-3Z',
  '3': 'M-6,-3A7,7 0 1 1 6,-3Z',
  '4': 'M-7,-3L-2.5,-7L0,-18H4L4.5,-7L7,-3Z',
  '5': 'M-2,-3L1,-19H4.5L2,-3Z',
  '6': 'M-8,-3V-8Q-8,-12 -4,-12H4Q8,-12 8,-8V-3Z',
};
const unknownBuoy = 'M0,-3L-4.5,-11L0,-19L4.5,-11Z';
const position = {d: 'M-2.5,0A2.5,2.5 0 1 0 2.5,0A2.5,2.5 0 1 0 -2.5,0Z', fill: ['#ffffff'], stroke: ink, width: 1.2};

/** 4.57 -> ["4", "5"]. Cut toward the shallow side, whole metres from 31 m.
 * Shallow means a higher drying height, so -4.57 shows 4.6, never 4.5. */
export function depthFigures(value) {
  const depth = numericValue(value);
  if (depth === null) return null;
  const tenths = Math.floor(depth * 10 + 1e-6);
  const size = Math.abs(tenths);
  const decimal = tenths < 310 ? size % 10 : 0;
  return {whole: String(Math.floor(size / 10)), decimal: decimal ? String(decimal) : '', dries: tenths < 0};
}

const box = (left, top, right, bottom, shapes, figures) => ({left, top, right, bottom, shapes, ...(figures && {figures})});
const paintFor = colours => colours.length ? colours.map(code => paints[code] || unknownPaint) : [unknownPaint];

function buoy([shape, colour, pattern]) {
  const body = {d: buoyShapes[shape] || unknownBuoy, fill: paintFor(list(colour).flatMap(code => code.split(','))), stroke: ink, width: 1.2,
    vertical: list(pattern)[0] === '2', span: buoyShapes[shape] ? [-8, -18, 8, -3] : [-5, -19, 5, -3]};
  return box(-11, -21, 11, 5, [{d: 'M-8.5,0H8.5', stroke: ink, width: 1.2}, body, position]);
}

// Daymarks: square for green, triangle for red, diamond for anything else.
const daymarks = {'3': 'M-7,-7L0,-19L7,-7Z', '4': 'M-5.5,-7V-18H5.5V-7Z'};
const otherDaymark = 'M0,-6L-6.5,-12.5L0,-19L6.5,-12.5Z';

function beacon([, colour, pattern]) {
  const colours = list(colour).flatMap(code => code.split(','));
  const d = daymarks[colours[0]] || otherDaymark;
  return box(-11, -21, 11, 5, [{d: 'M0,0V-7', stroke: ink, width: 1.6},
    {d, fill: paintFor(colours), stroke: ink, width: 1.2, vertical: list(pattern)[0] === '2', span: [-7, -19, 7, -7]}, position]);
}

function light([colour]) {
  const code = list(colour).flatMap(value => value.split(','))[0];
  return box(-26, -26, 26, 26, [
    {d: 'M0,3C-1.2,9 -4.2,14 -4.2,18.5A4.2,4.2 0 0 0 4.2,18.5C4.2,14 1.2,9 0,3Z', rotate: flareAngle[code] ?? -45,
      fill: [flares[code] || otherFlare], stroke: ink, width: 0.9},
    {d: 'M0,-3.4L1,-1.1L3.3,-1L1.5,0.5L2.1,2.8L0,1.5L-2.1,2.8L-1.5,0.5L-3.3,-1L-1,-1.1Z', fill: [ink]},
  ]);
}

const ring = (rx, ry, fill, dash = [0.1, 2.6]) => ({d: `M${-rx},0A${rx},${ry} 0 1 0 ${rx},0A${rx},${ry} 0 1 0 ${-rx},0Z`, fill: [fill], stroke: ink, width: 1.4, dash});
const beside = (value, left) => {
  const figures = depthFigures(value);
  return figures && {...figures, x: left, align: 'left', size: 10};
};

const cross = {d: 'M-4.5,0H4.5M0,-4.5V4.5', stroke: ink, width: 1.5};
// Chart No. 1 K11 and K12. Any other water level gets the dangerous rock, K13.
const rockShapes = {
  '4': [{d: 'M-5,0H5M-2.5,-4.3L2.5,4.3M2.5,-4.3L-2.5,4.3', stroke: ink, width: 1.4}],
  '5': [cross, {d: [[-3, -3], [3, -3], [-3, 3], [3, 3]].map(([x, y]) => `M${x - 0.9},${y}a0.9,0.9 0 1 0 1.8,0a0.9,0.9 0 1 0 -1.8,0Z`).join(''), fill: [ink]}],
};

function rock([, waterLevel, value]) {
  const figures = beside(value, 9);
  const shapes = rockShapes[waterLevel] || [ring(7, 7, shoal), cross];
  return figures ? box(-28, -9, 28, 9, shapes, figures) : box(-9, -9, 9, 9, shapes);
}

function wreck([category, waterLevel, value]) {
  const figures = beside(value, 14);
  const visible = ['4', '5'].includes(category) || ['1', '2'].includes(waterLevel);
  let shapes = [{d: 'M-9,0H9M-5,-3V3M0,-4.5V4.5M5,-3V3', stroke: ink, width: 1.4}];
  if (visible) shapes = [{d: 'M-9,-1L-6,4H6L9,-3L1,-1.5L3.5,-9H2L-1.2,-1.2Z', fill: [ink]}];
  else if (category === '3') shapes = [{d: 'M-5,-2H5M-5,2H5M-1,-5L-3,5M3,-5L1,5', stroke: ink, width: 1.3}];
  else if (category !== '1') shapes.unshift(ring(12, 7.5, shoal));
  return figures ? box(-33, -10, 33, 10, shapes, figures) : box(-14, -10, 14, 10, shapes);
}

function obstruction([category, waterLevel, value]) {
  const figures = depthFigures(value);
  if (category === '7' && !figures) return box(-8, -8, 8, 8, [{d: 'M-5,-2H5M-5,2H5M-1,-5L-3,5M3,-5L1,5', stroke: ink, width: 1.3}]);
  const above = ['1', '2', '7'].includes(waterLevel);
  // Only a hazard that water can cover gets the dotted danger line.
  const dash = above ? [] : undefined;
  let tint = shoal;
  if (above) tint = '#ffffff';
  else if (waterLevel === '4') tint = drying;
  if (figures) return box(-13, -10, 13, 10, [ring(11, 8, tint, dash)], {...figures, x: 0, align: 'center', size: 10});
  return box(-7, -7, 7, 7, [ring(4.5, 4.5, tint, dash || [0.1, 2.2]), {d: 'M-0.9,0a0.9,0.9 0 1 0 1.8,0a0.9,0.9 0 1 0 -1.8,0Z', fill: [ink]}]);
}

function sounding(value) {
  const figures = depthFigures(value);
  if (!figures) return null;
  const shallow = numericValue(value) < 5.4;
  const width = 4 + figures.whole.length * 3.5 + (figures.decimal ? 2.5 : 0);
  return box(-width, -8, width, 8, [], {...figures, x: 0, align: 'center', size: 11.5, color: shallow ? '#15394a' : '#5c7582'});
}

const builders = {BOYLAT: buoy, BOYSAW: buoy, BOYSPP: buoy, BCNLAT: beacon, LIGHTS: light, UWTROC: rock, WRECKS: wreck, OBSTRN: obstruction};

/** Describe the symbol for an image id such as `aid:BOYLAT|1|["3"]|` or `depth:4.5`. */
export function symbolFor(id) {
  if (id.startsWith('depth:')) return sounding(id.slice(6));
  if (!id.startsWith('aid:')) return null;
  const [layer, ...attributes] = id.slice(4).split('|');
  return Object.hasOwn(builders, layer) ? builders[layer](attributes) : null;
}

function drawFigures(ctx, {whole, decimal, dries, x, align, size, color = ink}) {
  const small = size * 0.72, drop = size * 0.28, font = px => `500 ${px}px "Helvetica Neue", Arial, sans-serif`;
  ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
  ctx.font = font(size);
  const wholeWidth = ctx.measureText(whole).width;
  ctx.font = font(small);
  const total = wholeWidth + (decimal ? ctx.measureText(decimal).width : 0);
  const start = align === 'center' ? x - total / 2 : x, baseline = size * 0.34;
  const write = method => {
    ctx.font = font(size); ctx[method](whole, start, baseline);
    if (decimal) { ctx.font = font(small); ctx[method](decimal, start + wholeWidth, baseline + drop); }
  };
  ctx.lineWidth = 2.4; ctx.strokeStyle = 'rgba(255,255,255,0.85)'; write('strokeText');
  ctx.fillStyle = color; write('fillText');
  if (dries) ctx.fillRect(start, baseline + 1.2, wholeWidth, 1);
}

function drawShape(ctx, shape, halo) {
  const path = new Path2D(shape.d);
  ctx.save();
  if (shape.rotate) ctx.rotate(shape.rotate * Math.PI / 180);
  if (halo) {
    ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.lineWidth = (shape.width || 0) + 2;
    ctx.stroke(path);
  } else {
    if (shape.fill?.length > 1) {
      const [left, top, right, bottom] = shape.span, count = shape.fill.length;
      ctx.save(); ctx.clip(path);
      shape.fill.forEach((color, i) => {
        ctx.fillStyle = color;
        if (shape.vertical) ctx.fillRect(left + (right - left) * i / count, top, (right - left) / count, bottom - top);
        else ctx.fillRect(left, top + (bottom - top) * i / count, right - left, (bottom - top) / count);
      });
      ctx.restore();
    } else if (shape.fill) { ctx.fillStyle = shape.fill[0]; ctx.fill(path); }
    if (shape.stroke) {
      ctx.strokeStyle = shape.stroke; ctx.lineWidth = shape.width; ctx.lineCap = 'round';
      if (shape.dash) ctx.setLineDash(shape.dash);
      ctx.stroke(path);
    }
  }
  ctx.restore();
}

export function drawSymbol(symbol, ratio) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.ceil((symbol.right - symbol.left) * ratio);
  canvas.height = Math.ceil((symbol.bottom - symbol.top) * ratio);
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  ctx.scale(ratio, ratio); ctx.translate(-symbol.left, -symbol.top); ctx.lineJoin = 'round';
  for (const halo of [true, false]) for (const shape of symbol.shapes) drawShape(ctx, shape, halo);
  if (symbol.figures) drawFigures(ctx, symbol.figures);
  return ctx.getImageData(0, 0, canvas.width, canvas.height);
}
