# Puget Sound to the Canadian border

Built and checked January 1, 2027. Nothing here is published. The live map is
still the [120-cell release](puget-sound-release-baseline.md).

[`pipeline/puget-sound-to-border.json`](../pipeline/puget-sound-to-border.json)
adds 62 NOAA cells and moves the edges of the map from 48.15° N to 49.005° N
and from 123.15° W to 123.30° W. That takes in Deception Pass, the San Juans,
Bellingham, Blaine and Point Roberts. It replaces the three-step
[Deception Pass trial](deception-pass-expansion.md) with one build.

About 1 km² of US water northwest of Point Roberts lies west of 123.30° W.
Reaching it means three more cells for the Strait of Juan de Fuca, so it
waits for that expansion.

## Where the map stops

One NOAA chart, US3WA1EF, continues past the border. Its Canadian side came
from Canadian Hydrographic Service charts, and the notice NOAA ships with the
cell (`US073EFN.TXT`) says a CHS licence is required to reproduce or
distribute that work. NOAA's own data needs no licence.

`"exclude_nations": ["CA"]` keeps the Canadian side out.

- The build reads the administration areas (`ADMARE`) in every cell. Any area
  with `NATION` CA counts as no coverage, so features are cut at the boundary
  NOAA charts. The coverage overlay shows Canada as uncovered.
- After the cut, 34 soundings on the US side still named a Canadian chart as
  their source. They lie west of Point Roberts in 79 to 179 m of water.
  The build leaves them out and lists them in the manifest under
  `coverage_policy.withheld`.
- A buoy, hazard or depth of 50 m or less from a Canadian source on the US side
  stops the build for review. None turned up.

These checks can only read a source that the chart names. Across the build,
41,069 of 155,861 features name none: 20,271 contours, 18,441 depth areas,
2,342 land areas, 12 coastlines and one light, at Tacoma, in three cells. No
buoy, hazard or sounding is among them. Stopping on a missing source would stop
every build, so these stay, and new builds count them in
`coverage_policy.unattributed`. In US3WA1EF, 2,274 of them are on the US side.
NOAA's licence notice covers only the Canadian side.
Harbor cells US5WA1NN and US5WA1NO run up to about 100 m past the line at
Blaine. Every source they name is NOAA's, and neither has a CHS notice.

The raster archive behind **Chart view** is separate and is not cut here. Its
bounds already reach 60° N. Check whether its imagery includes Canadian chart
data before promoting Chart view for these waters.

## Dredged channels

The live map omits S-57 dredged areas (`DRGARE`), so dredged channels show as
blank grey. In the new waters that included the whole middle of Swinomish
Channel and the Bellingham waterways. This config adds the layer. The viewer
draws it as water and gives the charted depth when selected. The 120-cell
config is unchanged.

## Results

Both builds used NOAA's catalog of December 31, 2026, GDAL 3.8.4 and
tippecanoe 2.79.0.

| Measure | 120 cells | To the border |
| --- | ---: | ---: |
| Cells (coastal / approach / harbor) | 4 / 17 / 99 | 4 / 24 / 154 |
| Vector archive | 64,694,761 bytes | 129,905,460 bytes |
| Build time | 167 s | 312 s |
| Features checked at zoom 16 | 52,760 | 97,955 |
| Missing features | 0 | 0 |
| Gaps or double coverage, zooms 8–16 | none | none |
| Ambiguous edge matches | 0 | 0 |
| Unexplained contour ends | not rerun | 0 |

## Seams

For every depth contour cut at a chart edge, we looked for a contour of the
same depth within about 30 m on the other side. Zooms 13–16 of the new build:

| Edge | Contours that continue |
| --- | ---: |
| Harbor to harbor | 4,385 of 4,432 |
| Approach to harbor | 1,301 of 1,321 |
| Approach to approach | 290 of 290 |
| Coastal to approach | 80 of 155 |
| Coastal to harbor | 0 of 4 |

The coastal chart is 1:180,000 and its contours are simplified, so they
often miss a 1:45,000 neighbor. Those edges are in Haro Strait, Boundary
Pass and the Strait of Georgia, mostly in deep water. Two places to look at:

- **Head of Eld Inlet, west of Olympia** (47.066° N, 123.000° W). The coastal chart
  US3WA1DF shows water up to the edge and harbor chart US5OLMBC shows land
  across it. This is in the live map today.
- **Boundary Pass** (48.767° N, 123.005° W). Contours from US4WA1KH stop
  where US3WA1EF takes over.

The old northern edge at 48.15° N, the Deception Pass bridge, Friday Harbor,
Bellingham and the border at Blaine looked continuous on screen. That was a
spot check by Claude, not a comparison with NOAA's own chart display.

## Before publishing

1. Look over the new waters, starting with the two places above.
2. The region name, bounds and cell list all change, so the daily checker
   will stop on a mismatch until `CHART_CONFIG` points at this file. Start
   its records again with a bootstrap run and keep the 120-cell manifest and
   archive for rollback. See [managed updates](managed-updates.md).
3. Import the raster again. The build carries it forward only within
   the same region name.
4. Update the pages that say 120 cells and Admiralty Inlet.

Experimental chart inspection only. Not for navigation.
