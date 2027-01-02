const {test, expect} = require('@playwright/test');

const open = async (page, lanes) => {
  await page.route('**/charts/manifest.json', async route => {
    const response = await route.fetch(), manifest = await response.json();
    Object.assign(manifest.counts, lanes);
    await route.fulfill({response, json: manifest});
  });
  await page.goto('/inspect.html?view=features');
  await expect(page.getByRole('heading', {name: 'Hazards'})).toBeVisible();
};

test('the legend shows the lane symbols the release has', async ({page}) => {
  await open(page, {TSSLPT: 4, TSEZNE: 2, TSSBND: 3, PRCARE: 1, TWRTPT: 1, RCTLPT: 0});
  const rows = page.locator('#legend h3:text-is("Shipping lanes") + ul li');
  await expect(rows).toHaveText(['One-way traffic lane', 'Two-way route', 'Separation zone', 'Edge of a traffic scheme', 'Precautionary area']);
  const painted = await rows.locator('canvas').evaluateAll(marks => marks.map(mark =>
    mark.getContext('2d').getImageData(0, 0, mark.width, mark.height).data.some(Boolean)));
  expect(painted).toEqual([true, true, true, true, true]);
});

test('the legend leaves lanes out when the release has none', async ({page}) => {
  await open(page, {TSSLPT: 0, TSEZNE: 0, TSSBND: 0, PRCARE: 0, TWRTPT: 0, RCTLPT: 0});
  await expect(page.getByRole('heading', {name: 'Shipping lanes'})).toHaveCount(0);
});
