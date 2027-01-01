# Chart symbols

How the Inspect features map draws NOAA's chart data, which standards exist,
and what we can reuse. Checked on 2027-01-01.

## Is there a standard?

Yes, several. They describe the same objects for different displays.

| Standard | Used for | Status | Reuse |
| --- | --- | --- | --- |
| [IHO S-52](https://iho.int/en/standards-and-specifications) | S-57 charts on ECDIS, the chart system ships carry in place of paper | Edition 6.1.1. Its Presentation Library is 4.0.4, clarified in March 2025 | © IHO. Reproduction needs written permission, and so does any sale |
| [IHO S-101 Portrayal Catalogue](https://github.com/iho-ohi/S-101_Portrayal-Catalogue) | The next generation of ECDIS charts | Ships may use S-100 ECDIS since 2026. New installations must from 2029 ([roadmap](https://iho.int/uploads/user/About%20IHO/Council/S-100_ImplementationStrategy/S100_Roadmap_Decade_v5.0_clean_October2025.pdf)) | The repository has no licence |
| [U.S. Chart No. 1](https://repository.library.noaa.gov/view/noaa/2719) | NOAA and NGA paper charts, with the international (INT 1) and ECDIS symbols alongside | 2013 edition used here. NOAA has since published [edition 13](https://nauticalcharts.noaa.gov/publications/us-chart-1.html) | NOAA's library record says Public Domain |

## Is S-52 right for CharTiles?

Its ideas are. Full conformance isn't. S-52 exists so a certified ship's display
behaves predictably. Much of it depends on a vessel's draft and safety contour,
which CharTiles doesn't ask for. The IHO's own symbol files also come with terms
that don't suit an MIT project.

Some open source projects ship symbols derived from the IHO catalogue. tile57's
[third-party notice](https://github.com/beetlebugorg/tile57/blob/main/THIRD_PARTY_LICENSES.md)
lists the licence of that material as "to be confirmed". We copied no files,
paths or color tables from them or from the IHO.

So CharTiles takes its shapes from U.S. Chart No. 1, draws them from its own
paths, and borrows display rules from S-52 where they help anyone reading a
chart. The map isn't S-52 compliant and says so.

## Display rules

- **Water gets darker as it gets shallower.** Each area takes its color from its
  shallowest recorded depth. Bands change at 0, 1.8, 5.4 and 18.2 m, NOAA's 1, 3
  and 10 fathom contours. They are fixed and don't describe safe water for a boat.
- **Missing depth looks like missing data.** An area with no depth is grey, never
  the color of deep water.
- **Hazards and aids always draw.** Only soundings and text give way. Where
  soundings crowd, the shallowest wins.
- **Depths are cut toward the shallow side.** 4.57 m shows as 4₅. From 31 m only
  whole metres show. An underlined figure dries at low water. The feature card
  has the exact value.
- **Shape and color both carry meaning.** Cans and nuns differ in outline, and so
  do green square and red triangle daybeacons.
- **Unknown stays visible.** A buoy with no recorded color is grey. A rock or
  wreck with no recorded category gets the dangerous symbol.
- **Magenta is for regulation**, such as traffic lanes.

Lights carry a flare in their own color. White and yellow lights both use yellow,
as on ECDIS. The label tells them apart: `Fl W 4s` or `Fl Y 4s`.

## How it works

[`web/portrayal.mjs`](../web/portrayal.mjs) lists the map layers in drawing order.
Each layer passes a feature's attributes to
[`web/symbols.mjs`](../web/symbols.mjs) as an image name, such as
`aid:BOYLAT|1|["3"]|` for a red nun. Plain JavaScript picks and draws the symbol.
That keeps the rules out of long map expressions and lets `npm test` check them
without a browser. The map downloads no fonts or sprite sheets.

tile57 takes another route. It runs the IHO's rules while building tiles. We
don't depend on it or on Zig, and the published tiles don't change.

## Not drawn yet

- Light sectors. A sectored light shows one flare for each color.
- Day, dusk and night palettes, which S-52 defines.
- Depths in feet or fathoms.
- A safety contour based on a boat's draft.
- Cables, pipelines, restricted areas, landmarks and bridges. These aren't in the
  tiles yet.
