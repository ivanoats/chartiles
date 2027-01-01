# Puget Sound through Deception Pass

Superseded January 1, 2027 by the [build to the Canadian border](border-expansion.md),
which includes every cell listed here.

Proposed December 16, 2026. Keep the [120-cell release](puget-sound-release-baseline.md)
and its update configuration in place. The next experiment is a separate
local build with a northern limit of 48.45° N. That puts both sides of
Deception Pass inside the map and leaves room to inspect Bowman Bay and
Cornet Bay. See the [state park map and facilities](https://parks.wa.gov/find-parks/state-parks/deception-pass-state-park).

## What changes at the north edge

The five cells flagged on the [first scheduled-workflow rehearsal](https://github.com/ivanoats/chartiles/actions/runs/49713913939)
share a boundary at 48.15° N. Together they add zero area inside today's
bounds. Moving the edge north makes them the first row of a larger selection.

Keep 123.15° W to 122.15° W and the southern limit of 47° N for comparison.
The extra strip spans about 2,475 km² including land. The existing source
files already cover the strip at coastal scale, although the published
archive clips them at 48.15° N. Re-extract from the source ZIPs.

| Local trial | Cells to add in this step | Total | What to inspect |
| --- | --- | ---: | --- |
| 48.225° N | US5SEANF, US5SEANG, US5SEANH, US5SEANI, US5SEANJ | 125 | Port Townsend to the Coupeville ferry terminal at Keystone, including the old north seam |
| 48.30° N | US5SEAOF, US5SEAOG, US5SEAOH, US5SEAOI, US5SEAOJ | 130 | Penn Cove, Oak Harbor, Crescent Harbor and the approach to Skagit Bay |
| 48.45° N | US4WA1JH, US4WA1JI, US4WA1JJ plus the eleven harbor cells below | 144 | Both approaches to Deception Pass, the bridge area, Bowman Bay and Cornet Bay |

The last two rows of harbor detail are

- 48.30–48.375° N — US5WA1EN, US5WA1EO, US5WA1EP, US5SEAPI and US5SEAPJ.
- 48.375–48.45° N — US5WA1FL, US5WA1FN, US5WA1FO, US5SEAQH, US5SEAQI and US5SEAQJ.

The full width also picks up part of Haro Strait and Middle Channel.
Review US4WA1JH and US5WA1FL explicitly before committing to that extent.
If we want a narrower corridor, compare a separate northern region against
the full rectangle. Moving the western boundary of the whole build would
cut existing coverage.

## Evidence and limits

The [NOAA catalog](https://www.charts.noaa.gov/ENCs/ENCProdCat.xml) snapshot
from December 16 has SHA-256
`d0b1ce866037765d2d70483c0118a5cc18be7350caea67771af3180271067a77`.
All 24 candidate downloads matched the catalog edition and applied update.
Each had positive area inside the proposed bounds after subtracting no-coverage
polygons from its S-57 `M_COVR` layer. The three approach cells are 1:45,000
and the 21 harbor cells are 1:12,000. Together the ZIPs were 4,954,225 bytes.
Measure the resulting PMTiles size separately.

A footprint-only trial combined the retained regional audit geometry with
unclipped coverage from the six northern coastal and approach sources and
the 24 candidates. The [coverage policy](coverage-policy.md) passed its
gap and overlap checks at zooms 8–16 within the build tolerance of 0.000001.
The trial used 4 coastal, 20 approach and 120 harbor cells. Feature retention,
portrayal and actual download cost still need a build.

## Before proposing a release

1. Refresh the catalog and verify revisions again. Copy the production config
   to a separately named trial config, append the candidates and scales in
   stages, and use isolated build and chart directories. Keep the current
   zoom thresholds of 8, 11 and 13. Leave scheduled publication alone.
2. Generate both audit files. Inspect changes at zooms 10/11 and 12/13,
   including the handoff from US4WA1JJ to US5SEAQH and US5SEAQI at the
   pass. Check the seam at 122.625° W against the source charts. Review
   duplicate lights, rocks, depth contours and soundings, including every
   ambiguous edge. Recheck existing coverage south of the old limit.
3. Require zero missing feature identities at zoom 16 and passing depth
   checks. Compare run time, memory, archive and offline package sizes with
   the baseline. Check actual raster imagery, range requests and offline
   inspection on both sides of the pass.
4. Bring the comparison and seam review back for a release decision. A
   selection change needs a deliberate migration and a tested rollback to
   the 120-cell release. The managed checker must still stop on a mismatch.

Experimental chart inspection only. Not for navigation.
