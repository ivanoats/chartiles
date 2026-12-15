const {test, expect} = require('@playwright/test');
test('renders and inspects real tiles with all external requests blocked', async ({page}) => {
  const errors = [];
  const external = [];
  const ranges = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/*', route => {
    if (new URL(route.request().url()).hostname !== '127.0.0.1') {
      external.push(route.request().url()); return route.abort();
    }
    return route.continue();
  });
  page.on('response', response => {if (response.url().endsWith('.pmtiles')) ranges.push(response.status());});
  await page.goto('/inspect.html');
  await page.getByRole('button', {name: 'Inspect features', exact: true}).click();
  const manifest = await (await page.request.get('/charts/manifest.json')).json();
  await expect(page.locator('#status')).toContainText(`${manifest.sources.length} NOAA cells`);
  // Poll by interacting until the worker has decoded and painted real features.
  await expect(async () => {
    await page.locator('#map').click({position: {x: 450, y: 340}});
    await expect(page.locator('#details')).toContainText('source_cell', {timeout: 1000});
  }).toPass();
  await expect(page.locator('#details')).toContainText('feature_key');
  await expect(page.locator('.maplibregl-canvas')).toHaveCSS('cursor', /identify-cursor\.svg/);
  await expect(page.locator('.maplibregl-popup')).toContainText('selected');
  const details = await page.locator('#details').textContent();
  await page.getByRole('button', {name: 'Pan', exact: true}).click();
  await expect(page.getByRole('button', {name: 'Pan', exact: true})).toHaveAttribute('aria-pressed', 'true');
  await page.locator('#map').click({position: {x: 100, y: 100}});
  await expect(page.locator('#details')).toHaveText(details);
  await page.keyboard.press('Control+Shift+I');
  await expect(page.getByRole('button', {name: 'Inspect', exact: true})).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('#map .map-tools')).toBeVisible();
  await expect(page.locator('.maplibregl-canvas')).toHaveCSS('cursor', /identify-cursor\.svg/);
  await page.getByLabel(`SOUNDG (${manifest.counts.SOUNDG})`, {exact: false}).uncheck();
  await page.screenshot({path: 'build/viewer.png'});
  expect(external).toEqual([]);
  expect(errors).toEqual([]);
  expect(ranges).toContain(206);
});

test('detail view renders sounding labels with no external fonts or sprites', async ({page}) => {
  const errors = [];
  const external = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', route => {
    if (new URL(route.request().url()).hostname !== '127.0.0.1') {
      external.push(route.request().url()); return route.abort();
    }
    return route.continue();
  });
  await page.goto('/inspect.html#15/47.681/-122.411');
  await page.getByRole('button', {name: 'Inspect features', exact: true}).click();
  await page.waitForFunction(() => performance.getEntriesByName('chartiles-first-idle').length > 0);
  await expect(page.locator('#zoom-hint')).toContainText('Zoom 15.0');
  await expect(page.locator('#status')).not.toContainText('error');
  await page.screenshot({path: 'build/detail-viewer.png'});
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});

test('coverage audit can be toggled on the map', async ({page}) => {
  const manifest = await (await page.request.get('/charts/manifest.json')).json();
  await page.goto('/inspect.html');
  await page.getByRole('button', {name: 'Inspect features', exact: true}).click();
  await expect(page.locator('#coverage-status')).toContainText(`${manifest.sources.length} coverage footprints`);
  const button = page.getByRole('button', {name: 'Coverage', exact: true});
  await button.click();
  await expect(button).toHaveAttribute('aria-pressed', 'true');
  await page.screenshot({path: 'build/coverage-viewer.png'});
  await button.click();
  await expect(button).toHaveAttribute('aria-pressed', 'false');
});

async function openReview(page, edgeReview) {
  await page.route('**/charts/manifest.json', async route => {
    const response = await route.fetch();
    const manifest = await response.json();
    manifest.coverage_policy = {edge_review: edgeReview};
    await route.fulfill({response, json: manifest});
  });
  await page.goto('/inspect.html');
  await page.getByRole('button', {name: 'Inspect features', exact: true}).click();
}

test('edge review counts locations once and opens the selected zoom range', async ({page}) => {
  const records = [[11, 12], [13, 16]].flatMap(zooms =>
    ['US4WEST', 'US4EAST'].map(cell => ({
      reason: 'ambiguous match', source_cell: cell, source_layer: 'UWTROC',
      feature_key: `${cell}:UWTROC:42`, zooms, location_id: 'rock',
      bounds: [-122.411, 47.681, -122.411, 47.681],
    })));
  await openReview(page, [...records, {reason: 'unexpected owner'}]);
  await page.getByText('2 ambiguous matches · 4 review records · 1 location').click();
  const row = page.locator('.edge-review li').last();
  await expect(row).toContainText('US4WEST:UWTROC:42');
  await expect(row).toContainText('US4EAST:UWTROC:42');
  await row.getByRole('button', {name: 'Show UWTROC on map · z13–16'}).click();
  await expect(page.locator('#zoom-hint')).toContainText('Zoom 16.0');
  await expect(page).toHaveURL(/#16\/47\.6810*\/-122\.4110*$/);
});

test('a long edge opens at the minimum zoom of the selected range', async ({page}) => {
  const records = ['US5NORTH', 'US5SOUTH'].map(cell => ({
    reason: 'ambiguous match', source_cell: cell, source_layer: 'COALNE',
    feature_key: `${cell}:COALNE:42`, zooms: [13, 16], location_id: 'coast',
    bounds: [-122.51, 47.681, -122.31, 47.681],
  }));
  await openReview(page, records);
  await page.getByText('1 ambiguous match · 2 review records · 1 location').click();
  await page.getByRole('button', {name: 'Show COALNE on map · z13–16'}).click();
  await expect(page.locator('#zoom-hint')).toContainText('Zoom 13.0');
  await expect(page).toHaveURL(/#13\/47\.6810*\/-122\.410*$/);
});

test('legacy edge records show keys without guessing locations', async ({page}) => {
  await openReview(page, [{reason: 'ambiguous match', feature_key: 'US5WEST:WRECKS:99', zooms: [13, 16]}]);
  await page.getByText(/locations unavailable/).click();
  await expect(page.locator('.edge-review')).toContainText('US5WEST:WRECKS:99 · z13–16');
});
