# Implementation plan

Last revised 2027-01-01. The Puget Sound pipeline, raster display, offline
packaging, and light and hazard inspection cards are implemented. The public
Astro site includes a Markdown developer guide, a blog, and the CUGOS talk.
The [Shilshole verification fixture](#shilshole-verification-fixture) now runs locally.
The objective is a trustworthy inspection pilot and one external developer
integration. Full S-52 rendering remains outside the current scope.

The [Open Waters comparison](open-waters-lessons.md) informs the regional pilot.
The [Njord source review](njord-implementation-lessons.md) informs the technical
work. The [business-plan critique](business-plan-review.md) records the assumptions
that still need customer validation. Static delivery remains in place.
The original Phase 0–6 plan is kept in
[implementation-plan-history.md](implementation-plan-history.md); where it
disagrees with this file, this file wins.

## Status

| Item | Status | Reference |
| --- | --- | --- |
| Slice 1 — Shared attributes and hazard inspection | Done, merged 2026-09-29 | [PR #4](https://github.com/ivanoats/chartiles/pull/4) |
| Slice 1.1 — Sounding labels on initial view | Done, merged 2026-11-14 | [PR #9](https://github.com/ivanoats/chartiles/pull/9) |
| Slice 1.2 — Continuous integration and license | Done, merged 2026-11-14 | [PR #10](https://github.com/ivanoats/chartiles/pull/10) |
| Public site and Markdown blog | Astro site deployed. First post is ready for the public blog. | [PR #14](https://github.com/ivanoats/chartiles/pull/14) |
| CUGOS talk and pilot materials | Deck and guides merged. Sessions and interview outcomes remain to be recorded. | [PR #12](https://github.com/ivanoats/chartiles/pull/12), [PR #13](https://github.com/ivanoats/chartiles/pull/13) |
| Business review | On hold since 2027-01-01, was due 2026-10-29 | [Evidence log](#evidence-log) |
| Shilshole verification fixture | CharTiles 29/29, [tile57 comparison](#tile57-comparison) partial, visual review pending | [Run the case](../tests/fixtures/README.md#shared-shilshole-verification-case) |
| Slice 2 — Build-time aid associations | Not started | — |
| Slice 3 — Verified managed updates | Merged, bootstrap dry run passed, uploads off | `pipeline/check_updates.py`, [managed updates](managed-updates.md) |
| Slice 4 — Multi-scale coverage policy | Released 2026-12-15, manual seam review remains | [PR #17](https://github.com/ivanoats/chartiles/pull/17), [PR #19](https://github.com/ivanoats/chartiles/pull/19), [coverage policy](coverage-policy.md) |
| Northern expansion | Released 2027-01-01, 182 cells to the Canadian border | [Border expansion](border-expansion.md) |
| Western expansion | Built to Cape Flattery, 197 cells, ready to publish | [Cape Flattery expansion](cape-flattery-expansion.md) |

Update this table in the same pull request that changes a slice's state.

## Sequence

On 2027-01-01 Ivan put the developer interviews and business review on hold
and chose to extend the charts [to the Canadian border](border-expansion.md)
first. That overrides steps 1 and 3 below and the interview gate in the
[review and stop conditions](#review-and-stop-conditions).

1. Hold the overdue business review and prioritize developer interviews.
   Bring the bounded Shilshole fixture below to those interviews. Defer
   additional engineering slices until the
   [review and stop conditions](#review-and-stop-conditions) allow them.
   The [Open Waters discussion](open-waters-lessons.md#what-changed-after-the-community-discussion)
   identified a shared testing problem. It did not establish a buyer.
2. Use the same wreck in the [quickstart](developer-quickstart.md) with an
   external MapLibre developer. Time the first inspection, identification of
   the source revision and recovery of the record from a saved release digest and feature key.
3. Apply the fixture method to adjacent chart ownership at Admiralty Inlet.
   Finish the [manual seam review](#slice-4--multi-scale-coverage-policy)
   before expanding toward Deception Pass. Keep the 120-cell baseline.
4. Use the [pilot criteria](#choosing-between-slice-2-and-slice-3) to select
   further work. Keep the regional MVT archive and static delivery model.

## Shilshole verification fixture

Run `npm run verify:shilshole` against NOAA cell `US5SEAGK`. The
[shared case](../tests/fixtures/README.md#shared-shilshole-verification-case)
uses the existing source extracts and browser tiles. Pin edition, update,
input SHA-256, bounds, zooms, tool versions and output digest. Check the
revision of each extract before combining evidence. Report unmatched inputs
as incomparable. The public catalogs alone cannot guarantee identical inputs.

| Case | Expected observation |
| --- | --- |
| [Entrance buoys](feature-inspection.md) | Resolve explicit links to the green and red lights. Preserve color and the 2.5 s period for each. |
| [Wreck](open-waters-lessons.md#repeating-the-wreck-check) | Match the position, class and source reference. Unknown depth stays unknown through inspection. |
| [Depth geometry](../tests/fixtures/README.md#shilshole-depth-geometry) | Preserve the six recorded contour endpoints from five lines. Distinguish a source termination from a new break at a tile edge. |

### Acceptance criteria

Limit the first deliverable to the three cases above.

- Document one repeatable local command and a small machine-readable file of
  expected observations. Include NOAA attribution and the inspection-only
  limitation. Require no hosted service or particular renderer to read the case.
- Run the CharTiles path. Compare the selected source records, decoded
  geometry and attributes, then inspection cards. Mark missing second-engine
  results untested. External participation is optional.
- Demonstrate a passing control and failures for a lost contour crossing and
  an unknown depth changed to zero. Report the stage, location, source record,
  expected and observed values. Use the [tile checks](#proposed-checks-on-the-published-format)
  for boundary tolerances.

### tile57 comparison

On 2026-12-21 UTC, [tile57 0.4.0](https://github.com/beetlebugorg/tile57/releases/tag/v0.4.0)
baked the same US5SEAGK ZIP pinned in the case. Its inventory confirmed
edition 1, update 1. The single-cell archive SHA-256 was
`8fa753bc1c69752e514dbc173f98f1233b4bc2f6cdf9aaff5624193032c2b55b`.

| Stage | CharTiles | tile57 | What remained unverified in tile57 |
| --- | ---: | ---: | --- |
| Source | 13/13 | 11/13 | Two buoy references |
| Decoded zoom 16 tiles | 13/13 | 11/13 | The same two references |
| Inspection | 3/3 | 1/3 | Two explicit light-to-buoy associations |

[Reproduce the comparison](../tests/fixtures/README.md#reproduce-the-tile57-comparison)
with the [adapter](../scripts/tile57/run.mjs). It uses tile57's
`tile57_enc_features`, decoded MLT with @maplibre/mlt 1.3.0 and read
`tile57_chart_query` results through `tile57_s57_report`. CharTiles used
the pinned extracts and archive. Where LNAM was unavailable, the adapter
matched unique observations by cell, class and location within 0.5 m.
It grouped identical buoy attributes at the same point across two symbol
records for each mark. This checks observed values, not persistent identity.

Both engines preserved the six ends, both sides of the crossing and the
wreck's unknown depth. Both reported green and red flashes every 2.5 s.
The tile57 exports examined here had buoy names but no explicit LNAM_REFS.
Matching a nearby light by position would bypass the test. The six affected
observations count as unsupported, so the command returns partial and exits
nonzero. No comparable observation failed. Neither renderer was visually
reviewed. The default offline command still reports tile57 as untested
unless supplied with observations for that run.

### Later comparisons

When a second engine participates, document its inputs and results. Account
for clipped fragments, buffer copies, scale rules and multiple symbols per
object. Keep ambiguous matches and unsupported observations separate from
failures. Consider split soundings only if the pilot adds that class.

- Expand tracking of extraction, attributes, geometry, portrayal and human review by
  object class. Use human-approved images per renderer for visual regressions.
  Keep shared expectations independent of pixel styling. Leave unreviewed
  images pending and make no claim of comprehensive S-57 coverage.

## The pilot

The integration exercise above is proposed. Agree on the following with a
participant before treating it as a pilot.

- **Participant:** to be decided. The working hypothesis from the business-plan
  critique is a small team maintaining a marine web application that needs
  queryable NOAA chart features without operating the ingestion and update
  pipeline.
- **Task:** to be decided. Candidates: integrate chart inspection into an existing
  app, maintain a regional dataset, or deliver a supported offline package.
- **Success:** to be decided. It should be observable, such as a named external
  integration running against a published archive for a stated period.
- **Duration and end date:** to be decided.

## Slice 1 — Shared attributes and hazard inspection (done)

- Extract reusable, versioned S-57 decoding from the light card implementation.
- Add rock (`UWTROC`), wreck (`WRECKS`), and sounding (`SOUNDG`) cards.
- Show recorded water-level effect, wreck category, depth, and sounding quality
  when present. Describe classifications as recorded chart data, not a conclusion
  about whether a vessel can pass safely.
- Keep missing values distinct from zero, preserve unknown codes, support arrays
  and stringified arrays, and retain expandable raw attributes and source context.
- Validate meanings against source definitions independently of Njord.

Acceptance: existing light cases pass; known, missing, zero, negative, and uncertain
hazard depths have regression coverage; browser tests inspect real chart features
and verify readable cards alongside raw data. No archive rebuild is required.

## Slice 1.1 — Sounding labels on initial view

Merged on 2026-11-14. The `styleimagemissing` event generated label images
after MapLibre had assembled the tile worker response. Using
`setMissingStyleImageResolver()` supplies those images before the response.
The browser regression now selects the fixture sounding on fresh loads at each
zoom from 14 through 18 without toggling `SOUNDG`. The suite also checks buoy,
rock, and wreck inspection.

Acceptance: a sounding label is selectable on first load at zoom 14 and above
without touching the layer toggle; the toggle workaround is removed from the
browser test; other point layers still place as before.

## Slice 1.2 — Continuous integration and license

The project uses the [MIT license](../LICENSE), with matching metadata in
`package.json` and the safety posture recorded in
[ADR-0008](adr/0008-mit-license-with-not-for-navigation-disclaimer.md).

The CI workflow runs Python and JavaScript unit tests and the Chromium suite on
pull requests. The [browser fixtures](../tests/fixtures/README.md) contain small
extracts of both chart archives, so the browser job runs without live chart
downloads. The [ruleset for `main`](https://github.com/ivanoats/chartiles/rules/27277677)
requires the `Unit tests` and `Browser tests` status checks.

## Slice 2 — Build-time aid associations

Resolve unambiguous light/buoy links from explicit references within a source cell
before tiling. Preserve the original attributes plus related feature keys and
names. Continue reading older archives that lack enrichment. The client currently
resolves these links itself from features rendered in the same cell
(`web/feature-cards.mjs`); this slice moves that work to the build so identity
survives tiling.

Acceptance: identity remains stable across zoom and tile boundaries; missing,
ambiguous, duplicate, and cross-cell references have tests; version the enriched
schema and compare output before publishing a rebuilt archive. Add a static
feature index only if the pilot requires persistent selected-feature links.

## Slice 3 — Verified managed updates

Extend the existing catalog checker into a candidate-release workflow: detect
changed and newly relevant cells, flag withdrawals, build, validate, and publish
the manifest last. Expose installed release, source revisions, last successful
check, coverage, and download size. Retain the prior release for rollback.

The [daily workflow](../.github/workflows/chart-updates.yml) is implemented.
The [managed updates runbook](managed-updates.md) covers activation and rollback.
A bootstrap dry run passed. Uploads remain off. Verify the installed digest,
last successful check and rollback with a pilot before offering a cadence.

Acceptance: unchanged inputs are a no-op; missed runs catch up; incomplete catalogs
and failed builds cannot replace a usable release; a rollback to the prior release
is exercised in a test, not only described; distinguish changed source cells from
binary archive deltas. Required before promising managed updates.

## Slice 4 — Multi-scale coverage policy

The [120-cell release](puget-sound-release-baseline.md) implements deterministic
source selection, clipping and provenance. The build checks selected areas at
every zoom. Synthetic tests exercise shared edges and conflicting hazards.
Keep ambiguous copies visible for review, even when they share an identifier.

Manual follow-up remains for seams, missing aids and duplicate symbols.
Proposed harbor/approach pairs are `US5OLMBC`/`US4WA1EI` and
`US5OLMCC`/`US4WA1FI`. Compare `US4WA1FI`/`US3WA1DF` for approach/coastal.
Record coordinates, zoom and source IDs for each discrepancy. A passing
footprint check alone cannot establish physical feature continuity.

### Proposed checks on the published format

Extend the [pre-tiling audit](../pipeline/depth_audit.py) using the
[Open Waters test designs](open-waters-lessons.md#what-to-adapt). Decode
adjacent tiles from a candidate PMTiles file. Test a synthetic channel and
shoal across tile and usage-band boundaries at two zooms. A deliberately
dropped contour or depth band must fail, including when its neighbor is
empty. A continuous feature within the encoding tolerance must pass.
Report zoom, tile pair, depth, source cells and keys. Compare with the
input before classifying a mismatch as a conversion defect. Keep manual
review for differences already present in the source charts.

## Choosing between Slice 2 and Slice 3

Slice 3 has merged. The remaining choice is which problem to test with a
pilot team.

- If a link breaks across tiles or zooms, test Slice 2 with the
  [Pelorus association approach](pelorus-tile57-lessons.md).
- If a team spends time verifying updates, exercise Slice 3 on two releases.
  Compare source revisions and changed features separately. Report ambiguous
  identity matches for review, especially when keys depend on record numbers
  or coordinates. Demonstrate rollback before making a service commitment.

## Later, conditional on pilot feedback

- If a developer needs survey context, trial M_QUAL, CATZOC and survey dates
  alongside the source revision. Preserve missing and conflicting values.
- If integration requires copying viewer code, extract reusable MapLibre
  sources and layers. If regional discovery becomes a problem, prototype a
  catalog adapter alongside the release manifest.
- If users struggle to read the chart, test label placement, light sectors
  and optional scale filters while keeping hidden features inspectable.

Defer nationwide hosting, full S-52 portrayal, a chartplotter, global
bathymetry processing and subscription infrastructure. Compare tile57 against
the same inspection fixtures before considering a pipeline change.

## Business track

In parallel with engineering, interview five marine-web developers and observe
three sailor sessions. Seek one external integration and a bounded paid pilot.
Record developer budget/maintenance problems separately from sailor usability
feedback. Prioritize repeated problems, not feature completeness. Unawarded grants
are not operating runway. Production publication and outreach remain separate
actions from local implementation.

Use the [developer interview guide](developer-interview-guide.md) for outreach
and the interview script.
Use the [developer quickstart](developer-quickstart.md) for an integration trial
and the [sailor walkthrough](sailor-walkthrough.md) for inspection sessions.
The [release baseline](puget-sound-release-baseline.md) records current build and
artifact measurements for those conversations.

### Evidence log

One row per conversation or session. Do not record private contact details here.

| Date | Who (role, not name) | Type | Problem described | Budget or maintenance signal |
| --- | --- | --- | --- | --- |
| 2026-12-20 Pacific | Chart developers | [Community discussion](open-waters-lessons.md#what-changed-after-the-community-discussion) | Shared verification and adjacent-cell selection | No budget or pilot commitment. Excluded from interview totals. |

Target: five developer interviews and three sailor sessions.

### Review and stop conditions

The first review was due 2026-10-29 and has not been recorded. Set a new
review date and record the outcome below.

At each review:

- If fewer than five developer interviews are logged, interviews take priority over
  further engineering. Use the three-case fixture for discovery and defer
  expanding it or starting another slice.
- If the interviews show no developer with a budgeted problem this project
  addresses, pause new feature work and revisit the buyer hypothesis in
  [business-plan-review.md](business-plan-review.md) before building more.
- Otherwise, fill in [The pilot](#the-pilot) and record the selected pilot
  task and success criteria.

Next review date: to be set.

## Decisions since the 2026-09-29 revision

- 2026-10-12: keep tippecanoe for the Puget Sound pipeline. tylertoo passed the
  maximum-zoom identity, depth, layer, and scalar-property checks but was slower
  and produced a larger archive in a single local run. Geometry, portrayal, and
  lower-zoom fidelity remain unvalidated. See
  [tylertoo-benchmark.md](tylertoo-benchmark.md) and
  [PR #6](https://github.com/ivanoats/chartiles/pull/6). This work was not on the
  plan.
