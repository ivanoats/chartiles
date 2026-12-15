# Puget Sound release baseline

## December 15, 2026 release

The [public manifest](https://chartiles-data.ivanstorck.workers.dev/charts/manifest.json)
identified the 18:07 UTC `puget-sound-bands` build from [f9c9a97](https://github.com/ivanoats/chartiles/commit/f9c9a97).
Its vector SHA-256 is
`ed4b50f2d900854efd555422b22cae36b44fd86c17dee7c170c39a9a728f9502`.

| Measure | Result |
| --- | --- |
| Region | 123.15°W to 122.15°W, 47°N to 48.15°N |
| Sources | 4 coastal, 17 approach and 99 harbor cells |
| Build | 286.47 s with GDAL 3.13.4 and tippecanoe 2.79.0 |
| Vector archive | 64,694,787 bytes (61.70 MiB) |
| Zoom 16 verification | 52,760 feature identities checked, zero missing, sounding depth check passed |
| [Source footprints](coverage-audit.md) | 9,612 km² including land, 0 km² uncovered, 215 overlapping pairs |
| [Selected coverage](coverage-policy.md) | Checks passed at zooms 8–16, no edge review entries |

The release kept the existing Chart view raster archive (SHA-256 prefix
`ee2129ccda80`). The figures above describe Inspect features. The earlier
offline ZIP measurements below apply only to the September build.

## Build the region

Install GDAL and tippecanoe (including `tile-join`) as in the
[quick start](../README.md#quick-start). Use the Python environment below
for both selection and the separate footprint audit.

```sh
python3 -m venv .venv
.venv/bin/pip install -r pipeline/requirements-audit.txt
.venv/bin/python pipeline/build.py --config pipeline/puget-sound-bands.json
```

Use the directory printed after `Build workspace` for the audit.

```sh
.venv/bin/python pipeline/coverage.py build/puget-sound-bands-REPLACE_WITH_BUILD_ID
```

For a repeatable build, append `--snapshot` and a retained 120-cell workspace
path to the build command. A fresh download can change the results.
The build carries forward a raster attachment only for the same region name.
If switching from `puget-sound` to `puget-sound-bands`, check the bounds and
[attach matching imagery](raster-chart-view.md#import-and-run) before publishing.

## Historical harbor-only baseline

Observed 2026-11-15. The public manifest identified the vector release by SHA-256
`d3525e79cc428986f04a781b78c55910354c36e1b752cacb4cc3c06395de5a9d`,
built 2026-09-26 at 21:13 UTC from 99 NOAA cells. The manifest reports
47,262 feature identities checked at zoom 16 with zero missing.
[Public manifest](https://chartiles-data.ivanstorck.workers.dev/charts/manifest.json)

| Measure | Baseline | Source |
| --- | ---: | --- |
| Vector build and validation | 122.18 s | Retained-input build recorded in the manifest. Excludes input downloads. |
| Vector archive | 56,891,449 bytes (54.26 MiB) | Public manifest and Worker byte-range response. |
| Vector offline ZIP | 57,019,317 bytes (54.38 MiB) | Retained local package with the same vector archive. |
| Vector plus raster offline ZIP | 536,108,530 bytes (511.27 MiB) | Retained local package with raster hash prefix `ee2129ccda80`. |

ZIP sizes include the viewer packaged at the time. The offline ZIPs are local
artifacts. See [the build benchmark](puget-sound-benchmark.md) for timing and
validation limits.

## Reproduce the release checks

1. Build and audit the region as above. Save the manifest and input hashes.
   Review feature continuity and portrayal separately.
2. Run `npm run package:offline`. For the combined package use
   `npm run package:offline:raster` with a matching raster archive. Verify the
   adjacent checksum and open the extracted bundle locally.
3. Run `python3 pipeline/publish_charts.py` to verify archive sizes and hashes
   and preview the upload. An authorized release operator can add `--upload`.
   The uploader publishes the manifest after its referenced archives.
4. Fetch the published manifest and verify its hash and byte count refer to
   the intended build. Request bytes 0–126 directly from the Worker archive URL.
   Expect HTTP 206, a `Content-Range` total matching the manifest, an
   `Access-Control-Allow-Origin` header, and the `PMTiles` header bytes.
   Open the quickstart and the production viewer to check the map and click
   a known feature.

During the earlier harbor-only check, the data endpoint returned the expected PMTiles header bytes and asset size.
A range request through the viewer domain returned a partial redirect body
during this check. Use the data endpoint for third-party integrations and
check the viewer path independently when verifying a release.
[Hosting and publication](../hosting/README.md)
