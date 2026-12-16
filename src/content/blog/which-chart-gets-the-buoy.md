---
title: Which chart gets the buoy?
description: I drew a line through a Shilshole buoy to see what would happen when two NOAA charts met there. The buoy disappeared.
date: 2026-12-15
draft: true
---

<!-- carries: measurement and its limits | making contributors' work visible | care for the person reading the map -->

I had to move the edge of a chart to lose a buoy at Shilshole.

The buoy was right where NOAA put it, at 47.668178° N. For a test I drew the southern edge of an imaginary, more detailed chart at that latitude. Our code cut away the part of the less detailed chart that the new one covered, right up to and including the edge. There went the buoy.

I’d been trying to solve the opposite problem. I wanted to keep us from drawing it twice.

## Twenty things on a line

Scott, who’s working on PaddleNerd, [sent a pull request](https://github.com/ivanoats/chartiles/pull/17) that expanded our Puget Sound map from 99 harbor charts to 120 charts. The additional 21 are coastal and approach charts. They cover quite a bit of Puget Sound where we had blank spots, and they also cover Shilshole Bay, where we already had a perfectly good harbor chart.

Each NOAA chart comes with an outline telling us where it has data. During the review I suggested we stop the build if a chart gave us features but no usable coverage. Then I checked the two Shilshole builds I’d saved. My suggestion would have failed both of them.

I’d picked 47.7° N for the top of our little test map. It happens to be the bottom of two NOAA charts. When we cut those charts down to the size of our map, we had twenty things left on that line and no area at all.

I went back to the originals. Eleven depth areas and a piece of land had become lines. Eight depth contours had become dots. I was comfortable throwing those out and recording how many we’d dropped.

But a buoy starts out as a dot.

I checked 33,136 points in the harbor charts. I couldn’t find a single one exactly on its own chart’s edge. That’s why I moved the line for the test.

Scott [put it well](https://github.com/ivanoats/chartiles/pull/17#discussion_r4932585055). “A doubled symbol is a cosmetic problem, while a missing aid isn't.”

So which chart gets the buoy? If only one chart has it, we keep it there. If both have it and we can establish they’re the same buoy, we keep the copy on the more detailed chart. For adjoining charts of the same navigational purpose, [the S-57 rule](https://docs.iho.int/iho_pubs/standard/S-57Ed3.1/20ApB1.pdf#page=8) gives the shared edge to the chart to the south or west.

## How many wrecks?

Scott had also gone to the trouble of checking how often two charts used the same identifier for something in the same place. He got very different answers for buoys and rocks. I ran the comparison on our December 12 download.

Of 1,410 pairs of aids to navigation at identical coordinates, 1,386 shared an identifier. For rocks, wrecks and obstructions, I got three matches in 2,588 pairs.

All three were the same wreck. It appeared on three charts. Compare them two at a time and you get three pairs.

Those comparisons were for the whole region. One [rock in the Sound](https://github.com/ivanoats/chartiles/blob/main/docs/coverage-policy.md) had a depth of 5.4 metres on one chart and 5.1 on another. As a sailor, I’d like to know which chart I’m looking at. As the person writing the software, I don’t know enough about that rock to explain the difference.

[We changed the build](https://github.com/ivanoats/chartiles/pull/19) so that if we run into that disagreement on a shared edge, we keep both records. You can see which charts they came from in the coverage panel in [Inspect features](/inspect.html?view=features#13/47.675/-122.415).

The 120-cell build flagged zero ambiguous matches on shared edges. I’m glad we kept the test where I moved the line.
