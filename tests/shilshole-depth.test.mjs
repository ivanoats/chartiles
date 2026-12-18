import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {VectorTile} from '@mapbox/vector-tile';
import {PbfReader} from 'pbf';
import {PMTiles} from 'pmtiles';

const read = path => readFileSync(new URL('./fixtures/' + path, import.meta.url));
const {endpoints} = JSON.parse(read('shilshole-depth.json'));
const {sha256} = JSON.parse(read('browser-charts/manifest.json'));
const bytes = read('browser-charts/' + sha256 + '.pmtiles');
const archive = new PMTiles({
  getKey: () => sha256,
  getBytes: async (offset, length) => ({
    data: Uint8Array.from(bytes.subarray(offset, offset + length)).buffer
  })
});

async function features(z, [lon, lat], layer, key) {
  const x = Math.floor((lon + 180) / 360 * 2 ** z);
  const y = Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * 2 ** z);
  const tile = await archive.getZxy(z, x, y);
  const source = new VectorTile(new PbfReader(tile.data)).layers[layer];
  return Array.from({length: source.length}, (_, i) => source.feature(i))
    .filter(f => f.properties.feature_key === key).map(f => f.toGeoJSON(x, y, z));
}

for (const z of [13, 14, 15, 16]) {
  test('Shilshole depth interval and six contour ends at z' + z, async () => {
    const areas = await features(z, [-122.433, 47.67], 'DEPARE', 'US5SEAGK:DEPARE:02260C765E1C1923');
    assert.ok(areas.some(({properties: p}) => p.DRVAL1 === 9.1 && p.DRVAL2 === 182.8));
    assert.equal(endpoints.length, 6);
    for (const {contour, depth, xy} of endpoints) {
      const lines = await features(z, xy, 'DEPCNT', 'US5SEAGK:DEPCNT:' + contour);
      const distances = [];
      for (const {geometry, properties} of lines) {
        assert.equal(properties.VALDCO, depth);
        const parts = geometry.type === 'LineString' ? [geometry.coordinates] : geometry.coordinates;
        for (const part of parts) {
          for (const [lon, lat] of [part[0], part.at(-1)]) {
            // Local metres per degree at Shilshole, used only for sub-metre offsets.
            distances.push(Math.hypot((lon - xy[0]) * 75100, (lat - xy[1]) * 111200));
          }
        }
      }
      assert.ok(Math.min(...distances) <= 0.5, contour + ' missing or moved at ' + xy);
    }
  });
}
