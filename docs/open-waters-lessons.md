# Lessons from Open Waters for ChartTiles

Reviewed 2026-12-21 from the [openwatersio](https://github.com/openwatersio)
organization on GitHub (46 repositories), the published catalog at
`tiles.openwaters.io`, and [openwaters.io](https://openwaters.io). Like the
[Pelorus Nav and tile57 review](pelorus-tile57-lessons.md), this is source
inspection, not a benchmark.

Open Waters is run by Open Water Software, LLC (enc-tiles names Brandon
Keepers as author). It is an umbrella for open marine software and data: a
chart app, tides, AIS, sky, crowd-sourced depths and several tile products.
Most of it doesn't touch ChartTiles. Four repositories do:
[enc-tiles](https://github.com/openwatersio/enc-tiles),
[chart-catalog](https://github.com/openwatersio/chart-catalog),
[seascape](https://github.com/openwatersio/seascape) and the
[OpenWaters app](https://github.com/openwatersio/OpenWaters).

## Summary

**Yes, there is duplicated effort, and it is larger than the Pelorus overlap.**
Open Waters already publishes every NOAA ENC cell as its own PMTiles archive:
7,114 cells, 3.45 GB, CC0, free on R2 behind `tiles.openwaters.io`, with a
STAC-style catalog of coverage polygons, edition/update numbers and SHA-256
checksums. All 120 cells in our Puget Sound release are in it. Hosting NOAA
vector tiles on R2 is no longer something ChartTiles can offer that nobody
else does.

What Open Waters does not do, and ChartTiles does:

- **Resolve coverage before tiling.** chart-catalog publishes per-cell
  archives and leaves the quilting to tile57's compositor in the client.
  enc-tiles merges cells with `tile-join` and no coverage policy at all.
  ChartTiles builds one regional archive with band precedence, seam rules and
  an overlap and gap self-check ([ADR-0011](adr/0011-multi-scale-coverage.md)).
- **Inspect features.** Readable light and hazard cards, raw attributes, and
  a raster chart view. Open Waters has no inspection UI for ENC data.
- **Keep releases fresh and reversible.** The catalog claims a weekly cadence
  but was last generated 2026-10-19, two months before this review. ChartTiles
  has a daily check with a last-good rollback ([ADR-0012](adr/0012-managed-chart-updates.md)).
- **Ship an offline bundle** with its own range server.

Recommended, in order:

1. Treat this as more evidence for the open direction question in the
   viability assessment. Open Waters is the natural project to talk to, or to
   contribute to, before building more hosting.
2. Publish the Puget Sound archive as an Open Waters chart catalog entry. It
   is a JSON file and costs an afternoon.
3. Use enc-tiles' S-52 colour and lookup tables if ChartTiles ever adds a
   vector chart view, instead of hand-picking colours.
4. Borrow three small things: the SCAMIN zoom expression, a glyph coverage
   gate, and STAC-style edition/checksum fields in our manifest.

## enc-tiles

Apache 2.0. Two parts: a NOAA ENC to PMTiles build, and a TypeScript
generator that turns the IHO S-52 Presentation Library into MapLibre styles.

### Activity

Feature work happened in October and November 2025 (S-101 symbols, build
scripts, PresLib 4.0.4, lookup grouping). Since then it has had a GitHub
Pages deploy, a publish workflow in June 2026, and dependency and licence
housekeeping. The organization's newer ENC work, chart-catalog (August 2026),
bakes with tile57 instead of enc-tiles' build. Pelorus Nav took its 85
sprites from enc-tiles. Read it as a parked prototype whose style generator
is the part still worth anything.

### The build, compared with ours

[`bin/s57-to-tiles`](https://github.com/openwatersio/enc-tiles/blob/main/bin/s57-to-tiles)
runs `ogr2ogr` straight to PMTiles per cell (GDAL's MVT writer, not
tippecanoe). Zoom comes from the cell's `DSID_INTU` band: coastal 9–10,
approach 11–12, harbor 13–14. The
[Makefile](https://github.com/openwatersio/enc-tiles/blob/main/Makefile)
downloads `All_ENCs.zip` and `tile-join`s every cell into one `noaa.pmtiles`.

That is the approach ChartTiles started from and moved past:

- Each band shows only in its own zoom window. Zoom in past 12 outside harbor
  coverage and the chart goes blank, because nothing fills the hole. Our
  coverage policy lets coarser cells fill gaps at finer zooms.
- There is no `M_COVR` clipping and no seam handling, so overlapping cells in
  the same band draw duplicate features.
- List attributes are flattened to strings with `-mapFieldType`.
- No checks on the output.

Nothing here should replace our pipeline.

### The style generator: the part worth taking

[`packages/dai`](https://github.com/openwatersio/enc-tiles/tree/main/packages/dai)
parses the PresLib `.dai` file. [`packages/s52`](https://github.com/openwatersio/enc-tiles/tree/main/packages/s52)
ships it as JSON: colour tables for day, dusk and night, and the look-up
tables. [`packages/styles`](https://github.com/openwatersio/enc-tiles/tree/main/packages/styles)
turns look-ups into MapLibre layers, following PresLib §10.3.3.1 for matching
attribute combinations, with draw priority as sort key and an `s52` metadata
block on each layer.

How far it gets: the look-up table and the simple show commands (`AC`, `AP`,
`LC`, `LS`, `SY`, `TX`, `TE`) work. Of the conditional symbology procedures
only `DEPARE03`, `DEPCNT03`, `SEABED01` and `SAFCON01` exist.
`LIGHTS06`, `OBSTRN07`, `DEPVAL02`, `QUAPOS01` and `RESARE04` are TODOs.
Those are the procedures that draw lights, rocks, wrecks and soundings, which
is what ChartTiles users inspect. So the generator gives a correct base chart
(depth shading, contours, safety contour, land, area fills) but not the
hazards.

What to port, if ChartTiles adds a vector chart view:

- **The colour tables and look-up JSON.** Authoritative S-52 colours in three
  palettes, instead of picking our own.
- **[`scaleFilter()`](https://github.com/openwatersio/enc-tiles/blob/main/packages/styles/src/filters.ts)**,
  a MapLibre expression that hides features outside their `SCAMIN`/`SCAMAX`
  range by converting the scale to a zoom with `log2`. Our manifest says
  plainly that we select by band and compilation scale, not SCAMIN. This is
  a style-only fix, so it doesn't touch the coverage policy.
- **`promoteId: "LNAM"`** on the source, so feature-state highlighting keys
  on the S-57 long name. That fits our feature cards.

The licence is Apache 2.0, which is compatible with our MIT code. Copying
files means keeping their licence header and adding a NOTICE entry.

If ChartTiles wants the hazard procedures too, tile57 already runs the full
S-101 portrayal (see the [Pelorus and tile57 review](pelorus-tile57-lessons.md)),
and Open Waters itself has moved to it.

## chart-catalog

MIT. This is the duplicate. It fetches NOAA's product catalog and exchange
set, runs `tile57 bake` over every cell, and publishes to R2:

- `catalog.json` → `noaa-enc/collection.json` → `noaa-enc/items.json`, a
  GeoJSON FeatureCollection with one feature per cell: real coverage
  MultiPolygon, `enc:edition`, `enc:update`, `enc:band`, `enc:scale`, and two
  assets: the upstream NOAA zip and the baked `.pmtiles` with `file:size` and
  `file:checksum`.
- Per-cell archives laid out for tile57's live compositor, which stitches
  cells by tile in the client.
- A licensing tier system: tier 1 sources are re-hosted (NOAA, USACE IENC,
  German and Dutch inland ENCs, LINZ), tier 2 are listed but not re-hosted.

Checked on 2026-12-21: 7,114 cells listed, all baked, 3.45 GB in total,
generated 2026-10-19. Spot-checked cells match NOAA editions (for example
`US3WA1EF` edition 1 update 5).

### Pros and cons against ChartTiles

| | Open Waters chart-catalog | ChartTiles |
| --- | --- | --- |
| Coverage | All NOAA plus some inland sources | 120 Puget Sound cells |
| Unit of release | One archive per cell | One regional archive |
| Quilting | Client-side, tile57 compositor | Build-time, with overlap and gap checks |
| Portrayal | S-101 via tile57 | Raster view plus inspection cards |
| Update detection | Edition/update per cell in `items.json` | Daily check, manifest, rollback |
| Freshness seen | Two months since last build | Managed by ADR-0012 |
| Client needs | tile57 or own compositor to merge cells | Plain MapLibre and the PMTiles protocol |
| Licence | MIT code, CC0 data | MIT code |

Their own [alternatives doc](https://github.com/openwatersio/chart-catalog/blob/main/docs/alternatives.md)
names the gap ChartTiles fills: one file per cell means a regional download is
thousands of files, and "a merged per-region or per-band tile asset alongside
the per-cell ones is worth having, once a consumer defines what a region is."
A coverage-resolved regional archive is exactly that. That is the most
concrete opening for working with them.

### What to port

- **Item fields in our manifest.** Add `edition`, `update`, `file:size` and a
  SHA-256 `file:checksum` per source cell and per archive. It makes our
  update check comparable with theirs and lets a client verify an offline
  download.
- **Their licensing research.** The tier table in
  [`docs/licensing.md`](https://github.com/openwatersio/chart-catalog/blob/main/docs/licensing.md)
  is the best summary I've seen of which ENCs can be redistributed. Read it
  before any expansion beyond NOAA.

## OpenWaters app

GPL-3.0 with a CLA. An Expo/React Native chartplotter: tracks, markers,
routes, Signal K and NMEA instruments, and a chart catalog. It reads MapLibre
styles, raster, MBTiles and PMTiles. S-57 is listed as planned.

It overlaps with nothing ChartTiles builds, and it's a distribution channel.
The app's [catalog format](https://github.com/openwatersio/OpenWaters/blob/main/docs/charts/catalog-spec.md)
(a different, simpler format from chart-catalog's) takes an entry with a
`pmtiles` or `style` source, bounds, licence and attribution. A ChartTiles
entry pointing at our style and archive would put the Puget Sound chart in
front of their users without any code.

## Seascape and Seamap

**Seascape** (BSD-3 code, CC BY 4.0 tiles) is global bathymetry as Terrarium
raster DEM plus vector depth areas, contours and soundings, from GEBCO up to
regional surveys. Two ideas carry over even if we never use the tiles:

- Every rounding errs shallow, and feet mode gets real fathom curves rather
  than converted metre contours. The same rule as the NOAA round-down feet
  conversion in the Pelorus review.
- Style parameters `?unit=m|ft|fm` and `?safety=<metres>` on the published
  style URL.

Seascape could also fill the area outside ENC coverage below our zoom 8, if
the inspection map ever needs context there.

**Seamap** (GPL-3.0, MIT style package) is an OpenStreetMap seamark chart for
the whole planet, rebuilt weekly. It's a different data source with different
trust, and not a substitute for ENC data. Leave it alone.

## tile-fonts

BSD-3 tooling, OFL fonts. One idea: a coverage gate that fails the build when
a glyph stack lacks any codepoint the style sets. They found the MapLibre demo
font stack was missing seven of ten subscript digits, so sounding decimals
silently vanished. ChartTiles labels soundings too. A test that every
character in our label fields exists in our glyph stack is cheap.

## Leave alone

- **AIS (aiscast), tides (Slackwater), sky (Almanac), crowd-depth.** Good
  projects, unrelated to chart tiles.
- **Their forks of tile57, njord, lookout-marine, GDAL, GEOS and
  maplibre-contour.** Forks for their own builds. Read upstream.
- **enc-tiles' build.** Covered above: ours already handles what it doesn't.
