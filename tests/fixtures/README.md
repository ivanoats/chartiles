# Chart fixtures

## Browser chart bundle

`browser-charts/` contains two PMTiles extracts of NOAA chart data around
Shilshole Bay, a manifest, and a coverage audit. The vector tiles come from the
[Puget Sound build](../../docs/puget-sound-benchmark.md). The raster tiles come
from the [NOAA NCDS import](../../docs/raster-chart-view.md). Both archives are
content-addressed and together take about 1.4 MiB. The bundle is for tests only.

With Node.js 24, a clean checkout can run the same tests as CI with these commands:

```sh
npm ci --ignore-scripts
./node_modules/.bin/playwright install chromium
npm run build:site
cp -R tests/fixtures/browser-charts dist/charts
npm run test:browser -- --workers=1
```

If `web/public/charts` already contains a local bundle, use a clean checkout for
the fixture run. `npm run build:site` copies that local bundle into `dist/charts`.

The extracts retain the original tile payloads through native zoom 16. The
vector bounds are `-122.473,47.649,-122.398,47.689` with `--minzoom=11`.
The raster bounds are `-122.420,47.673,-122.402,47.687` with `--minzoom=9`.
Both archives credit NOAA and carry a navigation disclaimer in their metadata.
The vector metadata omits Tippecanoe's `generator_options` field, which contained
local paths. The coverage audit uses `pipeline/coverage.py`'s `audit` function on
the original `M_COVR` features that intersect the vector bounds. The manifest
counts source features that intersect those bounds.

| Extract | Source archive SHA-256 |
| --- | --- |
| Vector | `d3525e79cc428986f04a781b78c55910354c36e1b752cacb4cc3c06395de5a9d` |
| Raster | `ee2129ccda808ba206e8976a0a5b3d6b243ec027f06a9e26259cbd13f7d8938f` |

## PMTiles header regression fixture

`noaa-raster-v3-header.bin` is the first 127 bytes of the actual raster archive
converted from NOAA `ncds_20c.mbtiles` on 2026-09-27. It is a header fixture,
not a complete PMTiles archive. No fields were synthesized or modified.

- Source: https://distribution.charts.noaa.gov/ncds/mbtiles/ncds_20c.mbtiles
- Converted archive SHA-256: `ee2129ccda808ba206e8976a0a5b3d6b243ec027f06a9e26259cbd13f7d8938f`
- Converter executable SHA-256: `ddd6019d1dc6ee01a38414b89d062f9b4307008c1897f2086c4a353012c18f90`
- Expected encoding: PNG; minzoom 0; maxzoom 16.

The PMTiles v3 specification places tile compression at offset 98, tile type
at 99, zooms at 100/101 and bounds at 102. See the
[header layout](https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md#31-overview).
The installed `pmtiles` JavaScript decoder independently confirms these fields.
This fixture catches an accidental offset shift without relying on the hand-built
publisher fixture to encode the same layout as our parser.

## Shilshole depth geometry

`shilshole-depth.json` retains the full geometry of NOAA US5SEAGK edition 1,
update 1 (ZIP SHA-256 `5cc74a0f8e47e3e0f1a223752470d1564be7e7ad81d7ef10da5a92d1656d9c82`).
From the per-cell GDAL extracts, keep M_COVR, DEPARE LNAM 02260C765E1C1923
and the five DEPCNT features identified by the six endpoint records. One
91.4 m line ends twice on this boundary. The easternmost endpoint lies
outside the initial search window in [#25](https://github.com/ivanoats/chartiles/issues/25).
The source test exercises current coverage selection. The browser archive
test checks the pinned output independently. For testing only, never navigation.

## Shared Shilshole verification case

For inspection and testing only. **Not for navigation.** The input is derived
from [NOAA ENC US5SEAGK](https://www.charts.noaa.gov/ENCs/US5SEAGK.zip),
edition 1, update 1. The NOAA link can change. The [case file](shilshole-case.json)
pins the ZIP digest and contains the observations another engine needs to
check. The original ZIP is not bundled.

With Node 24.14 or later and `npm ci --ignore-scripts` completed, run from
the repository root without a network connection, local chart build or server.

```sh
npm run --silent verify:shilshole
```

The report covers 13 source observations, the same 13 in decoded tiles and
three inspection cards. A passing run leaves tile57 untested unless supplied.
The [tests](../shilshole-verification.test.mjs) run under `npm test`. They
also change decoded features in memory to prove a missing crossing, lost
buoy reference or invented zero depth causes a failure.

### What the observations mean

- **Source.** The command reads pinned GDAL extracts. It does not rebuild an
  archive. The selected points, references and contour coordinates were
  checked against the retained GDAL output for the ZIP in the case file.
  The manifest of the original harbor build records GDAL 3.13.3 and
  tippecanoe 2.79.0. The browser extract has its own digest and includes
  a neighboring cell. Only US5SEAGK contributes observations.
- **Tile.** Use WGS84 longitude, latitude in degrees and XYZ zoom 16.
  Read the tile containing each point or contour endpoint. For the two
  crossing probes, use the explicit tile indices. Intersect the 91.4 m
  contour with the common edge of tiles 10476 and 10477 on row 22874.
  Each side needs a segment extending into its interior. A buffer copy
  ending on the edge from outside cannot satisfy that side. The 0.5 m
  tolerance matches the [existing endpoint regression](../shilshole-depth.test.mjs)
  and is local to these probes. It is not a survey accuracy claim.
- **Inspection.** Pass decoded features to the real card formatter. Resolve
  links by explicit same-cell reference. Check buoy number, light notation
  and the wreck's unknown depth. These checks say nothing about pixels.
  Keep separate human-approved baselines for each renderer and version,
  with fixed viewport, scale, fonts and style. No images are approved yet.

Five source contours supply six ends. Two more probes check opposite sides
of one crossing on an existing contour. Count neither clipped pieces nor
symbols as extra source records. The case covers four classes at one zoom.
It does not exercise cross-band selection, split soundings or all possible
breaks. The older endpoint test still checks zooms 13 through 16.

### Reproduce the tile57 comparison

Run the [adapter](../../scripts/tile57/run.mjs) from the repository root.
Use Node 24.14 or later, npm, a C compiler named `cc` and `unzip`. The
example below was tested on Apple Silicon macOS. For another Unix target,
choose the matching SDK tarball from the
[tile57 0.4.0 release](https://github.com/beetlebugorg/tile57/releases/tag/v0.4.0)
and verify it against the release's SHA256SUMS. The SDK directory must
contain `bin/tile57`, `include/tile57.h` and `lib/libtile57.a`.

```sh
npm ci --ignore-scripts
mkdir -p build
sdk=tile57-0.4.0-aarch64-macos
release=https://github.com/beetlebugorg/tile57/releases/download/v0.4.0
curl -fsSL "$release/$sdk.tar.gz" -o "build/$sdk.tar.gz"
echo "1eccb3f3087965a26d76fcde858112605086e9adf1a4b3c8bae278487da91f29  build/$sdk.tar.gz" |
  shasum -a 256 -c - && tar -xzf "build/$sdk.tar.gz" -C build
curl -fsSL https://www.charts.noaa.gov/ENCs/US5SEAGK.zip -o build/US5SEAGK.zip
```

Once the files are local, the comparison runs offline.

```sh
npm run --silent verify:tile57 -- build/US5SEAGK.zip "build/$sdk"
```

If NOAA has replaced the ZIP, supply a retained copy matching the SHA-256
in [shilshole-case.json](shilshole-case.json). The adapter stops before
extraction on a mismatch. It checks the CLI and library versions, bakes a
fresh single-cell archive, verifies the cell inventory, then compares the
native feature export, decoded MLT tiles and native chart queries against
the same expectations as CharTiles.

**Expect exit 1 and a partial report** for the
[recorded run](../../docs/implementation-plan.md#tile57-comparison).
Check the JSON on stdout. CharTiles passed 29/29. tile57 passed 23/29
with six `unsupported` findings and no failures. Four findings concern
two missing explicit buoy references at source and tile stages. The other
two concern linking the light reports to those buoys. The adapter checks
the light titles but cannot establish a link by position. A failed check
also exits nonzero, so inspect the findings before accepting a run.

Each run prints a fresh ignored `build/shilshole-tile57-*` directory to
stderr. It contains the inputs, archive, `inventory.json`, `source.json`,
native `picks.jsonl`, normalized `observations.json` and `report.json`.
To review the comparison again without the SDK, use the run's
`observations.json` as standard input below.

### Supplying tile57 observations

Export the CharTiles observations to see the wire format. Use a separate
adapter to populate the same shape from the other engine's actual results.

```sh
npm run --silent verify:shilshole -- --observations > reference.json
npm run --silent verify:shilshole -- --tile57 < tile57.json
```

The command reads JSON from standard input in the shape of the **observations** member of reference.json,
without the wrapper. The comparator consumes JSON, never an executable.
It trusts the external producer's provenance. Hash the original NOAA ZIP
before processing it. Preserve the case ID, input, test bounds and zoom.
Supply your own nonempty `tools` map of tool names to version strings and
`outputSha256` for the tested archive. If the input differs, report its
actual identifiers so the comparator can mark the run incomparable.

Provide `source`, `tile` and `inspection` objects keyed by probe ID. For
example, the wreck entry under either of the first two stages has this shape.

```json
{
  "wreck": {
    "xy": [-122.4145, 47.6766],
    "attributes": {
      "SORIND": "US,US,reprt,13thCGD,LNM 48/17",
      "SORDAT": "20171128",
      "VALSOU": null
    }
  }
}
```

Match cell, class and LNAM where available. For portrayal layers, resolve
the underlying object before combining fragments or symbols. If identity
is uncertain use `{"status":"ambiguous"}`. Decode embedded S-57 attributes,
normalize list codes to arrays of strings and measurements to numbers.
Report only the requested fields. Use null for a known absence of depth,
never for a field the adapter cannot read. Under `inspection`, supply the
three objects shown in the case file from the engine's own inspection path.

Use `{"status":"unsupported"}` for unavailable capabilities and
`{"status":"untested"}` for skipped observations. Missing required results
and mismatches fail. Explicitly incomplete results remain distinct from
failures. The command exits nonzero unless all requested engines pass.
Review findings by stage and source ID before attributing a difference to
an engine. Agreement alone cannot establish chart correctness.
