# Coverage policy

Slice 4 of the [implementation plan](implementation-plan.md): which NOAA cell
draws each place at each zoom when cells overlap.
[`pipeline/coverage_policy.py`](../pipeline/coverage_policy.py) implements it,
and a region turns it on in its config.

## The rule

- **Rank.** Cells are ranked by finer usage band first (the third character
  of the name: 3 coastal, 4 approach, 5 harbor, 6 berthing), then by finer
  compilation scale, then by name. The same inputs give the same ranking on
  every run.
- **Start zoom.** A cell is drawn from its band's start zoom (`band_zooms`)
  to the archive's maximum zoom.
- **Clipping.** At each zoom, a cell's features are clipped by the coverage
  of every higher-ranked cell drawn at that zoom. Coverage is `M_COVR`,
  CATCOV 1 less CATCOV 2. Where cells overlap, only the higher-ranked cell
  draws. Where it ends, the next one shows.
- **Provenance.** A clipped feature keeps its `source_cell` and
  `feature_key`. `M_COVR` itself is not clipped.
- **Self-check.** After clipping, the build checks every zoom: the drawn
  coverages may not overlap, and may not leave a hole in what the cells drawn
  there cover. If they do, the build fails. The result is recorded in the
  manifest's `coverage_policy`, along with the ranking and each cell's zoom
  spans.

This selects cells by band and compilation scale. It is not SCAMIN and not
S-52 portrayal.

## Config

```json
"coverage_policy": true,
"band_zooms": {"3": 8, "4": 11, "5": 13}
```

- Without `band_zooms`, every band starts at `minzoom`, so only overlaps are
  resolved.
- The policy needs `M_COVR` among the `layers`.
- [`puget-sound-bands.json`](../pipeline/puget-sound-bands.json) is Puget
  Sound from coastal to harbor. It holds the 99 harbor cells of
  `puget-sound.json` plus the 4 coastal and 17 approach cells that cover
  the same rectangle.

## Tiling

What is drawn changes only where a band starts. So the build cuts one
archive for each range of zooms between band starts, with tippecanoe, and
joins the ranges with `tile-join`.

The alternative is one cut with a per-feature `tippecanoe.minzoom`. Under
tippecanoe 2.49 that keeps about one feature per layer per tile: 1 of 50
test polygons at zoom 11. tippecanoe 2.79 has not been tried; if it keeps
them all, the single cut is simpler.

## Measured

Puget Sound measurements, one NOAA snapshot of 2026-12-01, GDAL 3.8.4 and
tippecanoe 2.49 under WSL (Ubuntu 24.04):

| Build | Archive | Features at z8 / z12 / z16 | Rectangle covered |
| --- | --- | --- | --- |
| `puget-sound.json`, as today | 56,898,407 bytes | 57,020 / 56,921 / 172,739 | 4,578 km² of 9,612 |
| the same with `coverage_policy` | 56,898,341 bytes | the same | the same |
| `puget-sound-bands.json` | 64,701,052 bytes | 5,471 / 40,748 / 338,125 | 9,612 km² (land included) |

Feature counts are per tile, summed over the tiles at that zoom.

- **The harbor cells.** Puget Sound's harbor cells do not overlap one
  another, so the policy leaves today's archive as it is.
- **With all three bands.** The overview at zoom 8 carries a tenth of the
  features. The half of the rectangle that has no harbor cell gets approach
  and coastal charts. The policy's own check found no overlap and no gap at
  any zoom.
- **The identity check.** All three builds failed `verify` at zoom 16 on the
  same sounding, today's archive included. Under tippecanoe 2.49,
  `US5SEAEI:SOUNDG:0226F061D2CCDC34:-122.6222818,47.547948,0.6` comes back
  with its `feature_key` decoded as the number 809032167. The published
  archive was built with 2.79 and passed, so this is likely the older
  tippecanoe.
