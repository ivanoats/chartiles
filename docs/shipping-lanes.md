# Shipping lanes

Built and checked January 1, 2027, on all 197 cells of the
[Cape Flattery release](cape-flattery-expansion.md). Not published yet.

The Inspect features map now draws NOAA's traffic separation data. Chart view
already shows it, because there it is part of NOAA's chart image.

| Layer | What it is | How it is drawn | Features |
| --- | --- | --- | ---: |
| `TSSLPT` | One-way traffic lane | Light tint, arrow in the direction of traffic | 244 |
| `TSEZNE` | Separation zone between lanes | Stronger tint | 88 |
| `TSSBND` | Outer edge of a scheme | Dashed line | 182 |
| `PRCARE` | Precautionary area, where lanes meet | Light tint, warning triangle | 64 |
| `TWRTPT` | Two-way route, as in Rosario Strait and Boundary Pass | Light tint, two-way arrow | 13 |
| `RCTLPT` | Recommended direction of traffic, off the lanes near Cape Flattery | Faint tint, dashed arrow | 25 |

Counts are pieces, since each NOAA cell carries its own part of a lane. These
cells have no roundabouts, deep-water routes, inshore traffic zones or
crossings. Fairways (`FAIRWY`), recommended tracks (`RECTRC`) and ferry routes
(`FERYRT`) are in the cells but are not shipping lanes, so they are left out.

Arrows use NOAA's charted direction (`ORIENT`). Arrows and warning triangles appear from
zoom 9, to keep the zoomed-out chart clear; the tints show at every zoom. Clicking a
lane shows its direction and NOAA's note. The style is in
[`web/traffic-lanes.mjs`](../web/traffic-lanes.mjs). It is simplified, not S-52.
The map legend explains the lane symbols when the release has lane data.

## At the Canadian boundary

The lanes go through the same [cut](border-expansion.md) as every other layer,
so they stop at the boundary. Ships leaving through the Strait of Juan de Fuca
use the lane on the Canadian side, so much of the outbound lane is missing. Haro
Strait and Boundary Pass show only their US side.

In the finished build no lane feature reaches more than about 100 m past the boundary,
and none names a Canadian source. One precautionary area names no source. The source cells
hold three lane boundaries that name a Canadian one, and none was left after the cut.

## Results

| Measure | Without lanes | With lanes |
| --- | ---: | ---: |
| Vector archive | 143,522,963 bytes | 148,846,743 bytes |
| Features checked at zoom 16 | 104,691 | 105,060 |
| Missing features | 0 | 0 |

The two builds used catalogs fetched at different times on January 1, 2027.

## Publish

The layers are in `pipeline/cape-flattery-to-border.json`, and in the border
config for a rollback. Once this is merged, the next daily run at 11:17 UTC
builds and publishes the lanes by itself. Until now that run compared only cells and NOAA's
revisions, so a new layer waited for the next NOAA change.

Older releases keep working in the viewer. Without lane data it draws no lanes.

Experimental chart inspection only. Not for navigation.
