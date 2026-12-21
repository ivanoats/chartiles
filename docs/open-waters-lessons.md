# Lessons from Open Waters for CharTiles

At Shilshole Bay, both projects put the wreck from the
[developer quickstart](developer-quickstart.md) at the same coordinates.
Both preserve its NOAA source reference. Open Waters tells a renderer which
wreck symbol to draw. CharTiles gives a developer a key to find that record
again in the same release.

That distinction is worth testing with someone who maintains a marine web
map. Open Waters already distributes thousands of NOAA charts. Keep the
Puget Sound pilot focused on what a developer can do with one regional
archive. Can they inspect a feature, explain its source, and tell what changed
when they install an update?

## What we compared

Reviewed 2026-12-21 UTC against [CharTiles b257869](https://github.com/ivanoats/chartiles/tree/b25786936ab6d6c8a0db654004bd3e97edd870b9).
The source links below pin the Open Waters revisions reviewed. The live
catalogs can change. We examined source, compared published inventories and
decoded sample data. We haven't benchmarked either pipeline, tested the
mobile app or established chart accuracy. Both products are experimental
and unsuitable for navigation.

[chart-catalog](https://github.com/openwatersio/chart-catalog/tree/706fa61b82d0af6f13d5ec325d5ad81c1177f43c)
uses [tile57 bake](https://github.com/openwatersio/chart-catalog/blob/706fa61b82d0af6f13d5ec325d5ad81c1177f43c/scripts/bake.sh)
to produce an archive per cell, text notes and an ownership partition for
composition. The separate [enc-tiles](https://github.com/openwatersio/enc-tiles/tree/49732a54bdeb2680c185686de2eab791aab3f36b)
project uses GDAL, assigns zoom ranges by intended use and includes S-52
presentation library tooling. Treat it as a portrayal reference. The
published catalog follows the tile57 path discussed in the
[Pelorus Nav and tile57 review](pelorus-tile57-lessons.md).

| Question | CharTiles | Open Waters chart-catalog |
| --- | --- | --- |
| What does a client load? | One regional MVT archive in PMTiles | Selected cell archives in PMTiles; the reviewed Open Waters tiles used MapLibre Tiles (MLT). |
| Who resolves overlap? | The build ranks cells and clips features at each zoom | The consumer composes cells using coverage and ownership information |
| What changes for an offline user? | Replace the regional archive when its content changes | Replace individual changed cells and keep composition metadata in sync |
| How do I reproduce a selection? | Save the archive digest and feature key | Save the cell, digest and local copy. Published cell URLs can be reused. |
| What is the tradeoff? | Simple client, more regional build work and potentially larger updates | Flexible downloads, more client work and a need to check decoder support |

### Published inventories

Join the [CharTiles manifest](https://chartiles-data.ivanstorck.workers.dev/charts/manifest.json)
by source name to the [NOAA items](https://tiles.openwaters.io/charts/noaa-enc/items.json)
by feature ID. Compare numeric (edition, update) pairs in that order.
Use the [catalog root](https://tiles.openwaters.io/charts/catalog.json) for
the generation time.

| Observation | CharTiles | Open Waters |
| --- | ---: | ---: |
| Published cells | 120 | 7,114 |
| Build or catalog date (UTC) | 2026-12-15 | 2026-10-19 |
| Bytes for the 120 shared cells | 64,694,787 | 66,739,551 |

All 120 appeared in both inventories. Revisions matched for 116. CharTiles
had edition 1 update 2 versus 1/1 for US3WA1DF and US4WA1GI, and 1/1
versus 1/0 for US5SEAGE and US5SEAGF. Neither inventory was checked against
current NOAA releases. The [weekly workflow](https://github.com/openwatersio/chart-catalog/blob/706fa61b82d0af6f13d5ec325d5ad81c1177f43c/.github/workflows/publish.yml)
describes intent. Show users the last successful check and publication
separately. One snapshot tells us little about ongoing reliability.

The [Publish runs](https://github.com/openwatersio/chart-catalog/actions/workflows/publish.yml)
explain the gap. The schedule ran every Monday from 2026-08-24 to 2026-10-19
and every run passed. Then the runs stop, with no failures. The repository
had no commits between 2026-08-19 and 2026-11-21, and GitHub disables
scheduled workflows in public repositories after 60 days without activity.
The dates fit, though only the maintainers can confirm it. Later commits
don't re-enable a disabled schedule. The four cells where CharTiles is newer
are NOAA updates issued 2026-11-20.

The byte totals compare one clipped regional file with the sum of advertised
whole-cell sizes. Extents, zooms, layers and encoding differ. A useful
bandwidth test would measure an actual installation and its next update.

### Repeating the wreck check

Read tile `16/10483/22868` from the [regional archive](https://chartiles-data.ivanstorck.workers.dev/charts/ed4b50f2d900854efd555422b22cae36b44fd86c17dee7c170c39a9a728f9502.pmtiles)
and [US5SEAGK](https://tiles.openwaters.io/charts/noaa-enc/US5SEAGK/US5SEAGK.pmtiles).
The regional filename contains its SHA-256. The downloaded cell matched
catalog SHA-256 `4e4a5358985190e7b3da727ec40753b77c6c1233053d4ecbe3ed89f923e0cc90`.
Check the PMTiles header before decoding. The cell metadata says `pbf`,
but the header specifies type 6 and the tile decoded with `@maplibre/mlt`.
We also verified the checksum and read the header of US3WA1DF.

At approximately 47.6766° N, 122.4145° W, both records carry CATWRK 2,
QUASOU 2, WATLEV 3 and the same 2017-11-28 Coast Guard source reference.
Neither supplies a measured wreck depth. Leave it unknown.

- CharTiles exposes `WRECKS`, LNAM and
  `US5SEAGK:WRECKS:0226EA5A5C0C1923` as the feature key.
- Open Waters exposes `point_symbols`, class `WRECKS`, symbol `WRECKS05`,
  cell and JSON-encoded S-57 attributes. We found no LNAM or feature ID on
  this symbol. Other layers included survey quality and publication records.

One symbol can't establish identity rules for a whole catalog. Even in
CharTiles, [key construction](../pipeline/build.py) can fall back to RCID
or include sounding coordinates. Test identity across editions before
calling a missing key a removed hazard.

## What to adapt

1. **Check the delivered tiles.** Extend the [depth audit](../pipeline/depth_audit.py)
   with a separate decoder. Borrow [Seascape's seam test](https://github.com/openwatersio/seascape/blob/803015c629a39126054c7b45aa6a3845b601bef9/pipelines/seam_check.py).
   Clip tile buffers to the shared edge, match contour crossings by depth and
   compare intervals covered by each depth band within a grid-based tolerance.
   Include an empty neighbor. Compare failures with pre-tiling geometry and
   flag source-cell transitions for review. Independently surveyed charts
   can legitimately disagree where a continuous mosaic should match.
2. **Test layers together.** Adapt the [synthetic consistency test](https://github.com/openwatersio/seascape/blob/803015c629a39126054c7b45aa6a3845b601bef9/pipelines/test_consistency.py)
   to a channel, shoal, drying flat and rock spanning a tile edge and two
   usage bands. Verify geometry, missing values and provenance at overview
   and harbor zooms. Run it alongside the Pelorus association fixtures.
3. **Make provenance useful.** Trial an optional M_QUAL card with CATZOC,
   survey dates and source. Distinguish survey date, chart revision and build
   date. Show missing or ambiguous coverage explicitly.
4. **Make integration smaller.** Try [Seamap's separate sources and layers](https://github.com/openwatersio/seamap/blob/58a9d495c7dba68d1bb92c1f4dc388ab52062e7e/style/index.ts)
   in the quickstart. If discovery blocks a second region, map our manifest
   to their [STAC-inspired format](https://github.com/openwatersio/chart-catalog/blob/706fa61b82d0af6f13d5ec325d5ad81c1177f43c/docs/format.md).
   Keep the regional asset explicit. A cell footprint doesn't imply a
   separately downloadable cell. Check compatibility before publishing an API.
5. **Improve legibility selectively.** Study [anchor placement](https://github.com/openwatersio/seamap/blob/58a9d495c7dba68d1bb92c1f4dc388ab52062e7e/style/layers/placement.ts),
   [sector visibility](https://github.com/openwatersio/seamap/blob/58a9d495c7dba68d1bb92c1f4dc388ab52062e7e/style/layers/sectors.ts)
   and [scale filters](https://github.com/openwatersio/enc-tiles/blob/49732a54bdeb2680c185686de2eab791aab3f36b/packages/styles/src/filters.ts).
   Keep raw inspection possible when symbols are hidden.

## enc-tiles in more detail

The build in [`bin/s57-to-tiles`](https://github.com/openwatersio/enc-tiles/blob/49732a54bdeb2680c185686de2eab791aab3f36b/bin/s57-to-tiles)
runs `ogr2ogr` to PMTiles per cell and gives each usage band its own zoom
window. The [Makefile](https://github.com/openwatersio/enc-tiles/blob/49732a54bdeb2680c185686de2eab791aab3f36b/Makefile)
then joins every cell with `tile-join`. Nothing fills a band's gaps at finer
zooms, so the map goes blank past zoom 12 outside harbor coverage, and
overlapping cells in one band both draw. CharTiles' coverage policy already
handles both. Work on the S-52 styles stopped with the November 2025 PresLib
update. June 2026 added a NOAA publishing workflow and a viewer deploy, and the organization's
newer chart work uses tile57.

The style generator is the useful part. [`packages/s52`](https://github.com/openwatersio/enc-tiles/tree/49732a54bdeb2680c185686de2eab791aab3f36b/packages/s52)
holds the S-52 Presentation Library colour tables for day, dusk and night
and its look-up tables as JSON. [`packages/styles`](https://github.com/openwatersio/enc-tiles/tree/49732a54bdeb2680c185686de2eab791aab3f36b/packages/styles)
turns look-ups into MapLibre layers and sets `promoteId: "LNAM"`. Of the
conditional symbology procedures, only `DEPARE03`, `DEPCNT03`, `SEABED01`
and `SAFCON01` exist. Lights, rocks, wrecks and soundings are still TODOs.
If CharTiles adds a vector chart view, take the colour tables and the
SCAMIN filter rather than picking colours by hand.

## What CharTiles could contribute

Ordered by how likely Open Waters is to want it and how little it costs.

1. **Restart their schedule.** Report the stalled Publish workflow and offer
   a check that fails when `ow:generated` falls more than two cadence periods
   behind.
2. **Compare two pipelines on one fixture.** Build the same Puget Sound
   cells with GDAL and tippecanoe and with tile57. Compare feature counts by
   cell and class, and seams around Shilshole and Admiralty Inlet.
3. **Small catalog fixes.** A CharTiles entry in the app's
   [chart catalog](https://github.com/openwatersio/OpenWaters/blob/389248e97cf7e5ec65f0be5c2d231558edb6e7bb/docs/charts/catalog-spec.md),
   which accepts `pmtiles` and `style` sources. Their
   [alternatives doc](https://github.com/openwatersio/chart-catalog/blob/706fa61b82d0af6f13d5ec325d5ad81c1177f43c/docs/alternatives.md)
   says items fail STAC 1.0.0 on one missing `links` property. The tile57
   metadata also reports `format: "pbf"` for MLT tiles.
4. **The merged regional asset.** The same alternatives doc wants a merged
   per-region asset "once a consumer defines what a region is." CharTiles'
   archive is MVT with its own layers and theirs is MLT with tile57's, so
   the contribution is the coverage policy, not our file. Start with a
   conversation.

Inspection cards and the offline bundle are less likely to fit. The cards
read our schema, and the app already handles offline downloads.

Two smaller references: chart-catalog's
[licensing tiers](https://github.com/openwatersio/chart-catalog/blob/706fa61b82d0af6f13d5ec325d5ad81c1177f43c/docs/licensing.md)
summarise which ENC sources may be redistributed, worth reading before any
expansion beyond NOAA. [tile-fonts](https://github.com/openwatersio/tile-fonts)
fails its build when a glyph stack lacks a codepoint the style sets, after
finding sounding subscript digits silently missing from a demo font stack.

## Where to collaborate

[Seamap](https://github.com/openwatersio/seamap/tree/58a9d495c7dba68d1bb92c1f4dc388ab52062e7e)
draws OpenStreetMap seamarks over [Seascape](https://github.com/openwatersio/seascape/tree/803015c629a39126054c7b45aa6a3845b601bef9)
bathymetry. A global mosaic can mix survey ages, resolutions and vertical
datums. Keep any comparison layer separately labeled. Never fill a missing
ENC depth from that surface.

The [mobile app](https://github.com/openwatersio/OpenWaters/tree/389248e97cf7e5ec65f0be5c2d231558edb6e7bb)
already handles chart installation, tracks, routes and instruments.
The [wider ecosystem](https://openwaters.io/) includes Slackwater for tides,
Aiscast for vessel traffic, Crowd Depth for observations and Stillwell for
water levels. Start a technical conversation with a shared Shilshole fixture
or a catalog compatibility test. Revisit a tile57 backend only if it can
preserve the inspection contract and reduce maintenance.

Check licenses at the component level before reuse. The catalog and Seamap
style package are MIT, enc-tiles is Apache 2.0 and Seascape's pipeline is
BSD 3-Clause. Seamap's main project and the mobile app are GPLv3. Review
notices, artwork, portrayal rules and data terms separately.

The [implementation plan](implementation-plan.md) sets the engineering
sequence. The [business review](business-plan-review.md) describes how to
test whether the regional service is worth paying for.
