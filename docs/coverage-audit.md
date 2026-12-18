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

## Depth continuity

Run the optional depth audit from the repository root with the same Python
dependencies. Keep the original build workspace, including the cell extracts,
per-band GeoJSON, manifest and chart.pmtiles.

```bash
.venv/bin/python -m pipeline.depth_audit build/puget-sound-bands-REPLACE_WITH_BUILD_ID > build/depth.csv
```

The command verifies the archive digest and writes `<sha256>-depth.json`
inside that workspace. It compares source extracts with the features handed
to Tippecanoe. It doesn't decode the archive or verify the intermediate files
against NOAA. Run it on an unmodified build. Findings are informational.
No report is published automatically.

### December 15 Puget Sound survey

[Counts for all 120 cells](puget-sound-depth-audit.csv) refer to archive
`ed4b50f2d900854efd555422b22cae36b44fd86c17dee7c170c39a9a728f9502`.

| Measure | Count |
| --- | ---: |
| Source depth areas intersecting the region | 7,992 |
| Both interval bounds present | 7,928 |
| Interval spans at least 100 m | 155 |
| Interval contains a contour level used in that cell extract | 1,190 |
| Both of the preceding conditions | 43 |
| Internal contour ends at a level skipped by a touching area | 835 |
| Those ends retained in at least one zoom band | 835 |
| New ends on the archive rectangle | 165 |
| New ends on the source footprint | 0 |
| New ends on active coverage masks | 149 |
| Unexplained new ends | 0 |

The 835 source ends represent 642 distinct coordinates in 80 cells. Six
are on [the Shilshole polygon](https://github.com/ivanoats/chartiles/issues/25)
in US5SEAGK. Two more in the same cell touch other areas. Look up
`US5SEAGK:DEPARE:02260C765E1C1923` in `cells.US5SEAGK.areas` for the
9.1–182.8 m interval, skipped levels of 18.2 and 91.4 m and 217 soundings
from 9.9 to 159.4 m. Sounding statistics use only points strictly inside
the source polygon from the same regional cell extract. Missing limits
remain null. A level used elsewhere in a cell needn't apply locally.

### Reading the endpoint records

- `source_ends` uses exact coordinates and feature keys. The audit counts
  incident contour segments at source vertices within each cell. Rings and
  junctions are connected. A single incident segment on the cell edge takes
  precedence over an internal depth-area boundary. Other ends need review.
  This geometric screen cannot establish the compiler's intent or replace
  an S-57 connected-node check.
- `skipped_by` lists touching areas whose limits strictly bracket the contour
  depth. The CSV counts such internal ends once per feature and coordinate.
  `retained` lists the bands where the end is exposed after selection.
  For the same feature, an exact match takes priority, followed by a unique
  source end within 1e-9 degrees. Empty contour bands have no GeoJSON file.
- `added_ends` counts exposed ends per band within each cell. The point must
  lie on its original line. Check the archive edge, source footprint and
  active masks in that order, allowing 1e-9 degrees for geometry roundoff.
  Unmatched ends need review. Coincidence with an edge suggests a cut but
  does not prove its cause. A missing line or an end joined across a seam
  needs separate inspection.
