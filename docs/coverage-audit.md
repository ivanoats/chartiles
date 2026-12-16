# Coverage footprint audit

The [December 15 release](puget-sound-release-baseline.md) has 120 source footprints. Their union covers the 9,612 km² rectangle including land. The audit reports 0 km² uncovered and 215 pairs with positive-area overlap. A pair counts two intersecting cells, regardless of how many features they contain.

The overlay shows all source footprints together. The [coverage policy](coverage-policy.md) separately checks the areas assigned to active cells at each zoom. Those checks passed at zooms 8–16. Magenta on the overlay therefore doesn't imply duplicate features in a tile.

Use the **Coverage** button at the bottom left of the map. Blue lines mark individual coverage footprints; grey fill marks parts of the benchmark rectangle outside their union; magenta marks overlaps. Areas outside the rectangle are not audited. The overlay does not enter the nautical feature inspector.

The audit subtracts CATCOV=2 exclusions from CATCOV=1 coverage within each cell, clips to the benchmark rectangle, then checks every pair for positive-area intersection. A shared edge is not an overlap. Invalid geometries and unknown categories fail the audit rather than being silently repaired. Areas use UTM zone 10N after segmentizing geographic edges; this projection is specific to the Puget Sound prototype.

The rectangle includes land. No independent land/water mask has been applied, so the audit cannot report a percentage of navigable water covered or establish that there are no water gaps. Checking source-feature continuity and the 1:12,000 / 1:22,000 boundaries remains manual follow-up.

## Reproduce

Start with a [successful regional build](puget-sound-release-baseline.md#build-the-region).

```bash
python3 -m venv .venv
.venv/bin/pip install -r pipeline/requirements-audit.txt
.venv/bin/python pipeline/coverage.py build/puget-sound-bands-REPLACE_WITH_BUILD_ID
.venv/bin/python -m unittest discover -s tests/audit
npm run build:site
npm run test:browser
```

Use a successful build directory containing manifest.json and M_COVR.geojson. Audit artifacts are keyed to the PMTiles SHA-256 in web/public/charts, so a different archive does not accidentally display an older audit. Run the audit after each chart build; it is currently an explicit step. The viewer reports an unavailable audit when no matching artifact exists.
