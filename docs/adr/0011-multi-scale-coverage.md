# ADR-0011: Select chart coverage by zoom during the vector build

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

The 99 harbor cells cover less than half the Puget Sound test rectangle.
Approach and coastal cells fill gaps but also describe many of the same
places. Drawing every chart at once can double symbols. Subtracting an
entire finer footprint can erase a feature found only on its boundary.
Two reports at identical coordinates can disagree about a rock’s depth.

## Decision

Resolve coverage in the build so hosted and offline clients read the same
vector archive. Puget Sound uses coastal cells from zoom 8, approach from
11 and harbor from 13. Rank active cells by finer usage band, finer
compilation scale and then cell name. Clip to the region and the source’s
usable footprint before giving higher-ranked cells the interior of overlaps.
Fail with the cell name if a contributing cell lacks usable original coverage.
Count and discard geometries that lose dimension at the region boundary.

Preserve shared-edge points and lines unless the evidence supports removing
a copy. Follow [S-57 Appendix B.1 §2.2](https://docs.iho.int/iho_pubs/standard/S-57Ed3.1/20ApB1.pdf#page=8)
for southern or western ownership within a band. Across bands we prefer
the finer chart for confirmed duplicates. Require matching layer, normalized
geometry, nonempty identifier and applicable depth and hazard attributes.
Retain conflicts for review with their source keys.

## Consequences

Build and join separate zoom ranges. Check the selected areas for overlap
and gaps against the active source union at every zoom. The independent
footprint overlay can still show overlaps. The viewer can surface ambiguous
edges from the manifest. Neither check proves features join across a seam.

See the [coverage policy and measurements](../coverage-policy.md),
[PR #17](https://github.com/ivanoats/chartiles/pull/17) and
[PR #19](https://github.com/ivanoats/chartiles/pull/19).
