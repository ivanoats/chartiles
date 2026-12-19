# Lessons from Pelorus Nav and tile57 for ChartTiles

Reviewed 2026-12-19 from source at
[Pelorus Nav `101269f`](https://github.com/garyo/pelorus-nav/tree/101269fb686020c62f9e64674afb225043d777cb)
and [tile57 `1eb9098`](https://github.com/beetlebugorg/tile57/tree/1eb9098fe7ee37af29f17c8397d1d8991d800b7d).
Like the [Njord review](njord-implementation-lessons.md), this is source
inspection, not a benchmark or a correctness audit. The proposals below do not
change the accepted architecture.

## Summary

Both projects are MIT licensed and both are further along than ChartTiles at
drawing charts. Neither is worth adopting wholesale. Pelorus is a full
chartplotter on the same GDAL, tippecanoe, PMTiles and MapLibre stack, so a few
of its pipeline passes and tests drop in almost unchanged. tile57 is a Zig
engine that runs the IHO S-101 portrayal rules. Its code does not port to
Python or plain JavaScript, but three of its ideas do, and it is the obvious
tool if ChartTiles ever needs real S-52 symbology or S-101 input.

Recommended, in order:

1. Port Pelorus's parent/child association pass to start Slice 2.
2. Port NOAA's feet conversion so depths read the way the chart prints them.
3. Add a synthetic test chart that exercises every object class we decode.
4. Add two archive-wide audits modelled on tile57's `audit-holes` and
   `audit-pairs` to the seam review.

Items 1 to 3 are each a day or two of work and are useful whether ChartTiles
continues as a product or becomes a portfolio project. Everything in "Leave
alone" would move ChartTiles toward being a chartplotter, where Pelorus is
already well ahead.

## Pelorus Nav

Pelorus builds per-cell PMTiles with GDAL and tippecanoe, composites them at the
MVT level by `M_COVR`, and renders S-52 style symbology in MapLibre. It ships a
web app plus iOS and Android apps.

### 1. Parent/child associations at build time (Slice 2)

`annotate_parents()` in
[`tools/s57-pipeline/s57_pipeline/enrich.py`](https://github.com/garyo/pelorus-nav/blob/101269fb686020c62f9e64674afb225043d777cb/tools/s57-pipeline/s57_pipeline/enrich.py#L240)
reads each parent's `LNAM_REFS` and `FFPT_RIND`, indexes every feature in the
cell by `LNAM`, and stamps each child with `PARENT_LNAM`, `PARENT_LAYER` and
`PARENT_OBJNAM` before tiling. This is the core of
[Slice 2](implementation-plan.md#slice-2--build-time-aid-associations), and it
covers parents we currently miss: `web/feature-cards.mjs` only links lights to
`BOYLAT`, `BOYSAW` and `BOYSPP`, not beacons or other structures, and only when
both features are rendered in the same view.

Adapt rather than copy. Pelorus drops cross-cell references silently and lets a
later parent overwrite an earlier one. Slice 2's acceptance criteria want
missing, ambiguous, duplicate and cross-cell references recorded and tested, so
count each case in the manifest instead.

### 2. Depths the way NOAA prints them

NOAA compiles most US charts in feet but stores depths in metres truncated to
0.1 m. Pelorus's `chartDepthValue()` in
[`src/settings.ts`](https://github.com/garyo/pelorus-nav/blob/101269fb686020c62f9e64674afb225043d777cb/src/settings.ts#L623)
and
[`src/utils/chart-depth.ts`](https://github.com/garyo/pelorus-nav/blob/101269fb686020c62f9e64674afb225043d777cb/src/utils/chart-depth.ts)
convert back by always rounding down, so the stored 1.8 m contour reads 5 ft,
as on NOAA Custom Chart. ChartTiles cards and sounding labels show metres only.
For a US sailor audience, a feet option with this rule is the cheapest
noticeable improvement available. Keep the stored metre value visible in the
raw attributes.

### 3. A synthetic every-class test chart

[`tools/s57-test-chart/`](https://github.com/garyo/pelorus-nav/tree/101269fb686020c62f9e64674afb225043d777cb/tools/s57-test-chart)
generates one PMTiles archive with a grid of every object class and its key
attribute variants. A unit test runs the card formatter over every variant and
reports fallbacks, and a browser test screenshots the grid and counts missing
icons. ChartTiles tests against real Shilshole extracts, which only contain
what that harbor happens to contain. A small generated chart for the classes and
attribute values `s57-attributes.mjs` decodes would cover missing, zero,
unknown and list values without new NOAA downloads.

### 4. Smaller ideas

- **Enclosing depth for hazards.** `annotate_enclosing_depth()` stores the
  surrounding `DEPARE` depth on each rock, wreck and obstruction, which drives
  the S-52 isolated danger symbol. Our cards already show the surrounding depth
  area from rendered features, so this only matters once that context must
  survive tiling. If ported, take the depth area from the same drawn cell, not
  the deepest overlapping one as Pelorus does.
- **`--debug-latlon`.** Pelorus's compositor prints which cells contribute to
  every tile around a point. A similar flag on `coverage_policy.py` would speed
  up the manual seam review and issue #25.
- **Named-feature search index.** `search_index.py` builds a compact JSON of
  every `OBJNAM` with centroid and bounds. Only worth doing if the pilot needs
  persistent links to features.

### Leave alone

- **S-52 symbols, colours and themes.** Pelorus's sprites are about 85 symbols
  derived from the IHO S-101 Portrayal Catalogue via
  [openwatersio/enc-tiles](https://github.com/openwatersio/enc-tiles)
  (Apache 2.0). Full S-52 portrayal is outside the current scope. If that
  changes, tile57's real rule engine is a better route than a hand-picked
  subset.
- **The MVT-level compositor.** `MULTI_SCALE.md` records seven failed quilting
  approaches before Pelorus decoded and clipped tiles after tippecanoe.
  ChartTiles already solved the same problem before tiling, by emitting each
  feature once per zoom span with a self-check for overlaps and holes
  ([coverage policy](coverage-policy.md)). Switching would lose that check.
- **Chartplotter features.** Safety contour, light sector arcs, routes, tracks,
  tides, GPS and the mobile apps are product features for a navigation app.

## tile57

tile57 parses S-57 and S-101 directly, runs the IHO S-101 Portrayal Catalogue,
and bakes PMTiles with a generated MapLibre style. It also renders PNG and PDF
and runs in the browser as WebAssembly.

### 1. Archive-wide audits for the seam review

Two small tools check a finished archive rather than the build's own reasoning:

- [`audit-holes`](https://github.com/beetlebugorg/tile57/blob/1eb9098fe7ee37af29f17c8397d1d8991d800b7d/tools/audit_holes.zig)
  counts tiles that have content at zoom z+1 but an empty parent at z.
- [`audit-pairs`](https://github.com/beetlebugorg/tile57/blob/1eb9098fe7ee37af29f17c8397d1d8991d800b7d/tools/audit_pairs.zig)
  finds pairs of point symbols from different cells that share both object
  class and symbol name, lie within about 30 m of each other, and have
  overlapping visibility windows (`smax` to `scamin`), so some display scale
  would draw both. Same-class points with different symbols are not counted.
  ChartTiles tiles have no symbol name, so its version would match on layer
  plus the attributes that choose our symbol, and on overlapping zoom ranges.

ChartTiles's coverage self-check runs on geometry before tippecanoe, so it
cannot see anything tippecanoe drops or duplicates. Both audits are a few dozen
lines of Python over the `pmtiles` reader and the existing `source_cell`
property, and they could run in `verify.py`. They give the
[manual seam review](implementation-plan.md#sequence) a number instead of a
visual pass.

### 2. Exact seam coordinates and edition tie-breaks

[`src/coverage/coverage.zig`](https://github.com/beetlebugorg/tile57/blob/1eb9098fe7ee37af29f17c8397d1d8991d800b7d/src/coverage/coverage.zig)
keeps `M_COVR` rings as S-57's native integers (degrees × 10⁷) so that cells
which digitised a shared border independently meet exactly. ChartTiles reads
coverage through GDAL as floating-point GeoJSON. If the seam review finds
slivers, snapping coverage to the 10⁻⁷ grid before the Shapely union is a
one-line test of this idea. tile57 also breaks overlap ties by issue date before
name, where ChartTiles uses compilation scale then name. That is worth recording
in the coverage policy if same-band, same-scale overlaps appear outside Puget
Sound.

### 3. Colour as a name in the tiles

tile57 tiles carry S-101 colour names such as `DEPVS`, and the style resolves
them per Day, Dusk or Night palette, so a theme change needs no rebuild. That is
the same principle as the Njord review's "keep display settings client-side".
Adopt it if ChartTiles adds any colour beyond today's inspection symbols.

### Using tile57 instead of porting it

- **As a portrayal reference in tests.** `tile57 png ENC_ROOT --view lon,lat,zoom`
  renders an S-52 style image of a view. Comparing it with our archive at the
  same view would catch missing features without ChartTiles implementing
  portrayal.
- **As the pipeline.** Not now. `tile57 bake` writes one archive per cell and
  relies on a runtime compositor (`compose-tile`) to serve tiles. There is no
  merged archive, which conflicts with
  [ADR-0005](adr/0005-static-file-serving-no-gis-database.md)'s static range
  serving from R2. It would need either a server or a full-pyramid compose step.
- **For S-101.** GDAL reads S-57 only. tile57 already reads native S-101 cells
  and applies their updates. When NOAA starts issuing S-101 cells for the
  region, tile57 is the most direct path.

## Licensing

Pelorus Nav (© Dark Star Systems) and tile57 (© Jeremy Collins) are MIT, so
ported code needs their copyright notice kept with it. Pelorus's S-52 symbol SVGs
are Apache 2.0 from enc-tiles, and tile57 embeds the IHO S-101 Portrayal
Catalogue (© IHO). Neither applies to items 1 to 4 above, which use no symbols.

## Relation to the direction decision

The [business-plan review](business-plan-review.md) is still open. Both
maintainers are building what ChartTiles's plan calls its market, so these
items are also a reason to talk to them. A Slice 2 port credited to Pelorus or
an audit tool offered back to tile57 is a natural first conversation.
