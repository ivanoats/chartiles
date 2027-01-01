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
- **Clipping.** The build intersects each feature with the requested region
  and its source coverage (`M_COVR`, CATCOV 1 less CATCOV 2). At each zoom,
  higher-ranked active cells take precedence in their interiors.
- **Provenance.** A clipped feature keeps its `source_cell` and
  `feature_key`. The audit file contains coverage clipped to the region only.
- **Self-check.** After clipping, the build checks every zoom: the drawn
  coverages may not overlap, and may not leave a hole in what the cells drawn
  there cover. If they do, the build fails. The result is recorded in the
  manifest's `coverage_policy`, along with the ranking and each cell's zoom
  spans.

This selects cells by band and compilation scale. It is not SCAMIN and not
S-52 portrayal.

## Shared edges

For a shared edge within a band, the southern or western cell owns a point
or line on that edge under [S-57 Appendix B.1 §2.2](https://docs.iho.int/iho_pubs/standard/S-57Ed3.1/20ApB1.pdf#page=8).
Across bands, CharTiles prefers the finer band for confirmed duplicates.
The build compares whole point or line geometries on footprint boundaries
within a layer and zoom range. Removing a copy requires identical normalized
2D geometry, matching nonempty `LNAM` and equal sounding depth where present.
For rocks, obstructions and wrecks, the reported depth (`VALSOU`), water
level (`WATLEV`), category (`CATOBS` or `CATWRK`) and sounding quality
(`QUASOU`) must also agree. A value present on only one copy counts as a
disagreement. Missing or different identifiers always leave both copies.
Different vertex sampling or partial line overlaps can leave separate copies.

The manifest records retained and removed edge copies per zoom range in
`edge_features_kept` and `edge_duplicates_removed`. An unexpected owner or
ambiguous match stays in the archive with an `edge_review` entry.
`collapsed_by_cell` counts chart features reduced to a lower dimension by
regional clipping, such as a depth contour touching the Shilshole boundary
at a single point. A contributing cell without usable original coverage
stops the build with its cell name.

## Reviewing ambiguous matches

The build summary's `ambiguous_edges` and the viewer's coverage panel count
one match per layer, normalized geometry and zoom range. Each retained copy
in that range is one review record. A location is one distinct normalized
2D geometry across all layers and ranges. Two coincident rocks carried by
two cells across two ranges give two matches, four records and one location.
Unexpected ownership is a separate review reason.

Expand the match count in the viewer and choose **Show on map** for the
layer and zoom range. Each feature key starts with the source cell and
layer. The manifest's `coverage_policy.edge_review` includes the bounds and
a `location_id` derived from the normalized geometry. Older records can
show keys and zooms without a location. Builds without an edge audit omit
the panel.

### Puget Sound comparison

Using the December 12, 2026 NOAA catalog, we grouped point records from
the 120-cell extract by layer and exact longitude and latitude before
masking. Each pair from different cells counted once. We found 1,705 rock
pairs, 734 obstruction pairs and 149 wreck pairs. The only three pairs
sharing an identifier came from one wreck in three cells. The full build
had zero ambiguous edge matches. Most coincident points lie away from edges.

Of 2,588 pairs, 1,941 lacked a depth on one or both records. The other
647 pairs agreed on depth in 640 cases and disagreed in seven. Water level
agreed in 2,586 pairs. Sounding quality differed in 62. These comparisons
show agreement between records. They cannot establish how many physical
hazards the records represent.

| Rock location (longitude, latitude) | Cells | Evidence |
| --- | --- | --- |
| −122.5717976, 47.5922734 | US4WA1GJ and US5SEAFI | Both report −1.2 m, water level 4 and quality 6, with different identifiers. |
| −122.5058611, 47.7399444 | US3WA1DF and US4WA1HJ | Water level 3 on both charts, with depths of 5.4 m and 5.1 m. |
| −122.8331358, 48.1399347 | US3WA1EF and US4WA1II | The first reports 0.4 m and water level 3. The second omits depth and reports water level 4. |

## Config

```json
"coverage_policy": true,
"band_zooms": {"3": 8, "4": 11, "5": 13}
```

- Without `band_zooms`, every band starts at `minzoom`, so only overlaps are
  resolved.
- `exclude_nations` cuts the map at the boundary NOAA charts for those nations
  and leaves out their deep soundings on our side. See the
  [border expansion](border-expansion.md#where-the-map-stops) and the
  [unlabelled waters](cape-flattery-expansion.md#canadian-waters-noaa-did-not-label) off Cape Flattery.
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
test polygons at zoom 11. The [December release](puget-sound-release-baseline.md) used
2.79.0 with separate ranges. That build did not test the single-cut alternative.

## Historical comparison with tippecanoe 2.49

Puget Sound measurements, one NOAA snapshot of 2026-12-01, GDAL 3.8.4 and
tippecanoe 2.49 under WSL (Ubuntu 24.04):

| Build | Archive | Features at z8 / z12 / z16 | Rectangle covered |
| --- | --- | --- | --- |
| `puget-sound.json`, harbor only | 56,898,407 bytes | 57,020 / 56,921 / 172,739 | 4,578 km² of 9,612 |
| the same with `coverage_policy` | 56,898,341 bytes | the same | the same |
| `puget-sound-bands.json` | 64,701,052 bytes | 5,471 / 40,748 / 338,125 | 9,612 km² (land included) |

Feature counts are per tile, summed over the tiles at that zoom.

- **The harbor cells.** Puget Sound's harbor cells do not overlap one
  another, so the policy left the harbor-only counts unchanged.
- **With all three bands.** The overview at zoom 8 carries a tenth of the
  features. The half of the rectangle that has no harbor cell gets approach
  and coastal charts. The policy's own check found no overlap and no gap at
  any zoom.
- **The identity check.** All three builds failed `verify` at zoom 16 on the
  same sounding, including the harbor-only configuration. Under tippecanoe 2.49,
  `US5SEAEI:SOUNDG:0226F061D2CCDC34:-122.6222818,47.547948,0.6` comes back
  with its `feature_key` decoded as the number 809032167. The published harbor-only
  archive passed with 2.79. The compiler version may explain the difference.
