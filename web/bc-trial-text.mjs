// What the trial page says about a feature. Kept apart from the map so it can be tested.
export const markKey = {
  buoy: {symbol: '◇', name: 'Buoy'}, beacon: {symbol: '△', name: 'Beacon'}, light: {symbol: '✦', name: 'Light'},
  rock: {symbol: '+', name: 'Rock'}, wreck: {symbol: '×', name: 'Wreck'}, obstruction: {symbol: '□', name: 'Obstruction'},
};

export function describe(properties) {
  if (properties.kind === 'depth-area') return depth(properties);
  const name = markKey[properties.kind]?.name || 'Feature';
  const rows = Object.entries(properties)
    .filter(([key]) => key.startsWith('seamark:') && key !== 'seamark:name' && key !== 'seamark:type')
    .map(([key, value]) => [key.slice(8).replace(/[:_]/g, ' '), String(value)]).sort(([a], [b]) => a.localeCompare(b));
  return {title: properties.name || name,
    summary: [properties.name && name, properties.light?.replaceAll('\n', ' ')].filter(Boolean).join(' · '),
    note: 'From OpenStreetMap. Position and details are unverified.', rows};
}

function depth({shallow_m: shallow, deep_m: deep}) {
  let title = `${shallow}–${deep} m`;
  if (shallow === undefined) title = 'Dries or above datum';
  else if (deep === undefined) title = `Deeper than ${shallow} m`;
  return {title, summary: 'Relative to chart datum, from a 10 m survey grid', note: 'A range for the area, not a sounding. The grid can miss rocks and shoals.', rows: []};
}
