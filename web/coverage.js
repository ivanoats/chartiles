export async function installCoverage(map, manifest) {
  const panel = document.createElement('div');
  panel.className = 'maplibregl-ctrl maplibregl-ctrl-group coverage-control';
  const toggle = document.createElement('button');
  toggle.type = 'button'; toggle.textContent = 'Coverage'; toggle.title = 'Show coverage footprints and uncovered areas';
  toggle.setAttribute('aria-pressed', 'false'); toggle.disabled = true;
  panel.append(toggle);
  map.addControl({onAdd: () => panel, onRemove: () => panel.remove()}, 'bottom-left');
  const note = document.querySelector('#coverage-status');
  showEdgeReview(map, manifest.coverage_policy?.edge_review, note);
  try {
    const response = await fetch(`./charts/${manifest.sha256}-coverage.json`);
    if (!response.ok) { note.textContent = 'No coverage audit for this build.'; return; }
    const report = await response.json();
    map.addSource('coverage-audit', {type: 'geojson', data: `./charts/${manifest.sha256}-coverage.geojson`});
    for (const [kind, color] of [['uncovered', '#525a61'], ['overlap', '#d81b60']]) {
      map.addLayer({id: `audit-${kind}`, type: 'fill', source: 'coverage-audit',
        filter: ['==', ['get', 'kind'], kind], layout: {visibility: 'none'}, paint: {'fill-color': color, 'fill-opacity': 0.35}});
    }
    map.addLayer({id: 'audit-cells', type: 'line', source: 'coverage-audit', filter: ['==', ['get', 'kind'], 'cell'],
      layout: {visibility: 'none'}, paint: {'line-color': '#176fc1', 'line-width': 1.5}});
    let enabled = false;
    toggle.disabled = false;
    toggle.onclick = () => {
      enabled = !enabled;
      toggle.setAttribute('aria-pressed', String(enabled));
      for (const id of ['audit-uncovered', 'audit-overlap', 'audit-cells']) map.setLayoutProperty(id, 'visibility', enabled ? 'visible' : 'none');
    };
    note.textContent = `${report.cells} coverage footprints · ${report.overlap_pairs.length} overlapping pairs. Coverage overlay: blue boundaries, grey uncovered, magenta overlaps. Uncovered includes land; water gaps are not yet classified.`;
  } catch (error) { note.textContent = `Coverage audit unavailable: ${error.message}`; }
}

function matchRows(records) {
  const groups = new Map();
  for (const record of records) {
    const key = JSON.stringify([record.location_id, record.source_layer, record.zooms]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(record);
  }
  return groups;
}

function reviewGroup(map, records) {
  const {source_layer, bounds, zooms: [low, high]} = records[0];
  const group = document.createElement('li');
  const focus = document.createElement('button');
  focus.type = 'button';
  focus.textContent = `Show ${source_layer} on map · z${low}–${high}`;
  focus.onclick = () => {
    const camera = map.cameraForBounds(bounds, {padding: 36, maxZoom: high});
    if (camera) map.jumpTo({...camera, zoom: Math.max(low, camera.zoom)});
  };
  group.append(focus);
  for (const record of records) {
    const key = document.createElement('code');
    key.textContent = record.feature_key;
    group.append(key);
  }
  return group;
}

function showEdgeReview(map, reviews, note) {
  if (!Array.isArray(reviews)) return;
  const records = reviews.filter(record => record.reason === 'ambiguous match');
  const panel = document.createElement(records.length ? 'details' : 'p');
  panel.className = 'edge-review';
  note.after(panel);
  if (!records.length) {
    panel.textContent = 'No ambiguous edge matches.';
    return;
  }

  const summary = document.createElement('summary');
  const list = document.createElement('ol');
  panel.append(summary, list);
  const count = `${records.length} review records`;
  // Early manifests only included feature keys and zoom ranges.
  if (records.some(record => !record.location_id || !record.bounds)) {
    summary.textContent = `Ambiguous edges · ${count} · locations unavailable`;
    for (const record of records) {
      const row = document.createElement('li');
      row.textContent = `${record.feature_key} · z${record.zooms.join('–')}`;
      list.append(row);
    }
    return;
  }

  const groups = matchRows(records);
  const locations = new Set(records.map(record => record.location_id)).size;
  const matches = groups.size === 1 ? '1 ambiguous match' : `${groups.size} ambiguous matches`;
  const places = locations === 1 ? '1 location' : `${locations} locations`;
  summary.textContent = `${matches} · ${count} · ${places}`;
  for (const group of groups.values()) list.append(reviewGroup(map, group));
}
