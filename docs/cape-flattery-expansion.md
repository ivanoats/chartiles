# West to Cape Flattery

Released January 1, 2027: 197 cells, 143,522,982 bytes, no missing features. It replaced the
182-cell [border release](border-expansion.md), which is kept as the rollback target until the next release.

[`pipeline/cape-flattery-to-border.json`](../pipeline/cape-flattery-to-border.json)
adds 15 NOAA cells and moves the western edge from 123.30° W to 124.80° W.
That takes in the US side of the Strait of Juan de Fuca: Port Angeles,
Freshwater and Crescent Bays, Clallam Bay, Neah Bay, Cape Flattery and
Tatoosh Island. It also covers the outer coast south to 48° N, past Cape Alava.

| Band | New cells |
| --- | --- |
| Coastal | US3WA1EE, at 1:350,000 |
| Approach | US4WA1IC, ID, IE, IF, JC, JD and JE at 1:90,000, and IG at 1:45,000 |
| Harbor | Port Angeles US5WA1BE, BF and BG. Neah Bay US5WA2XC and YC. Cape Flattery US5WA2YA |

The approach charts here are half as detailed as those in Puget Sound. Only
Port Angeles, Neah Bay and Cape Flattery have harbor charts.

The edge at 124.80° W is where NOAA's own charts meet, about 5 km west of
Tatoosh Island. The ocean approach to the strait is on three more cells:
US3WA1ED, US4WA1IB and US4WA1JB. South of 48° N and west of
123.60° W the map is blank. That is the Olympic Peninsula and the coast from
La Push south.

## Canadian waters NOAA did not label

The border build cuts Canadian waters where a cell labels them with `NATION`
CA. Along the strait, US4WA1JE (134 km²) and US4WA1IE (12 km²) chart Canadian
waters as an area with no nation at all. The old rule would have drawn them.

- The build now gives an unlabelled area to an excluded nation when it lies in
  waters another cell labels as that nation's, give or take a sliver.
- It stops if a cell still covers a band more than about 300 m wide that another
  cell gives to an excluded nation. Narrower slivers are allowed, because charts
  at different scales draw the line slightly differently.
- This also trims about 0.8 km² north of the line from harbor cells US5WA1NN
  and US5WA1NO at Blaine, which the border release includes.

A region with no labelled neighbor would still slip through, so check
`ADMARE` in any new border cell.

US3WA1EE carries the same Canadian Hydrographic Service licence notice as
US3WA1EF. In the finished build, nothing lies more than about 100 m past the
boundary and no feature names a Canadian source.

## Results

Built from NOAA's catalog of January 1, 2027 with GDAL 3.8.4 and tippecanoe 2.79.0.

| Measure | To the border, live | To Cape Flattery |
| --- | ---: | ---: |
| Cells (coastal / approach / harbor) | 4 / 24 / 154 | 5 / 32 / 160 |
| Vector archive | 129,909,363 bytes | 143,522,963 bytes |
| Features checked at zoom 16 | 97,955 | 104,691 |
| Missing features | 0 | 0 |
| Gaps or double coverage, zooms 8–16 | none | none |
| Ambiguous edge matches | 0 | 0 |
| Unexplained contour ends | 0 | 0 |
| Deep Canadian soundings withheld | 34 | 35 |

The first build stopped because a depth area at the corner of three cells was
clipped to a few square millimetres, which no tile can hold. The coverage
policy now drops clipped areas smaller than one step of the tile grid, about 6 mm.

## Seams

For contours cut at a chart edge west of 123.30° W, we looked for the same depth
within about 30 m on the other side, at zooms 13–16:

| Edge | Contours that continue |
| --- | ---: |
| Approach to approach | 158 of 158 |
| Harbor to harbor | 96 of 96 |
| Approach to harbor | 54 of 88 |
| Coastal to approach | 0 of 1 |

The 34 approach-to-harbor misses are all around Neah Bay and Cape Flattery.
In 25 of them the neighbor has no contour at that depth within about 1 km. Most
are deeper than 50 m. In the rest, the two charts put the contour 50 to 712 m
apart. Those seams show on screen as lines that stop at the harbor chart's edge.

Port Angeles, Neah Bay, Cape Flattery and the boundary in mid-strait looked
right on screen. That was a spot check by Claude, not a comparison with NOAA's
own chart display.

<<<<<<< HEAD
Special-purpose beacons (`BCNSPP`) are in NOAA's charts here but not in the
CharTiles layers, as in the rest of the map. Traffic lanes were left out of this
build too, and [added afterward](shipping-lanes.md).
=======
Traffic lanes (`TSSLPT`, `TSEZNE`) and special-purpose beacons (`BCNSPP`) are
in NOAA's charts here but not in the CharTiles layers, as in the rest of the map.
>>>>>>> origin/main

## How it was published

For the next coverage change, follow the same steps. Publish from the release branch, then merge it. The daily run at 11:17 UTC
uses the config on `main`, and it stops without changing anything when that
differs from the live map. So do both between two daily runs.

1. In the GitHub repository settings, check that the variable `CHART_CONFIG` is unset.
   If it is set, point it at `pipeline/cape-flattery-to-border.json`.
2. Run **Chart updates** from the release branch with **change_coverage** and
   **dry_run** on and **bootstrap** off. Expect 197 cells and no missing features.
   If NOAA's download cache sends an old copy of a chart, the build asks again past the cache, up to
   three more times. If it still stops with "differs from catalog", run it again.
3. Check that the variable `CHARTS_UPLOAD` is `true`, or the next run uploads
   nothing. Run it again with **dry_run** off.
4. Open the [live manifest](https://chartiles-data.ivanstorck.workers.dev/charts/manifest.json)
   and check that `region` is `cape-flattery-to-border`. Chart view shows Neah
   Bay either way, so use **Inspect features** to look at the map. Then merge the release branch.

On January 1, 2027 we rehearsed the release step against the live records
without uploading, using the finished build. It refused the new region without
**change_coverage**. With it, the release kept the Chart view raster and the
182-cell map as the rollback target.

To go back, follow the [rollback steps](managed-updates.md#rehearse-a-remote-rollback)
with `pipeline/puget-sound-to-border.json`, set `CHART_CONFIG` to that file, and
revert the site text. Two releases are kept, so this works only until the next
chart release. After that, run **Chart updates** with **change_coverage** on and
`CHART_CONFIG` set to that file.

Experimental chart inspection only. Not for navigation.
