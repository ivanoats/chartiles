---
title: What does the chart say about that wreck?
description: A call with the people building open-source chartplotters gave me an idea for a small experiment with sailors near Shilshole.
date: 2026-12-22
draft: true
---

Dirk Wahrheit needed a few minutes to haul his anchor. By the time he was underway, we could see the sunrise behind him at the helm of his catamaran. It was a beauty. Brandon Keepers joined from his pilothouse. I joined from Seattle, where I sail and make maps of Puget Sound.

We all work on chart software, and I had a question for them. Suppose your chartplotter says one thing about a patch of water and mine says another. How do we work out which of us broke it?

I keep coming back to a wreck off Shilshole Bay. NOAA's record for it credits a Coast Guard notice from late 2017. The record has a field for the depth of water over the wreck, and that field is blank. There's also a rock nearby with a charted depth of zero, which is a real answer that somebody wrote down. A careless bit of code can turn the wreck's blank into a zero too, and then you can't tell the two apart. I make CharTiles, which lets you tap things on a NOAA chart and read what NOAA recorded, so keeping that blank blank is my job. [Tap the wreck in CharTiles](/inspect.html?view=features#18/47.6766/-122.4145) and it should tell you “Depth not recorded.”

## Everybody on the call starts from different data

Dirk's boat runs Signal K, which passes data between the instruments and apps aboard. He wrote [a plugin](https://github.com/dirkwa/signalk-charts-provider-simple) for it that downloads charts, and you can view them in a chartplotter called [Freeboard-SK](https://github.com/SignalK/freeboard-sk). He also builds [Open Data Charts](https://github.com/dirkwa/open-data-charts) from public sources. Some of those depths come from surveys and others from a computer model of the seabed, and I'd love to tap a number and find out which kind I've got.

Brandon started [Open Waters](https://openwaters.io/about/) after working at GitHub. His [chart catalogue](https://github.com/openwatersio/chart-catalog) has charts that are ready to display, and each one also links back to the original file from the hydrographic office. I used that to check that his copy of the Shilshole chart was the same edition as mine (it was), because otherwise we'd have been arguing about two different charts.

Jeremy Collins writes [tile57](https://github.com/beetlebugorg/tile57), the engine that decides how each thing on the chart gets drawn in his chartplotter, [Lookout](https://github.com/beetlebugorg/lookout-marine). Sebastian Haas cares about what happens when nobody's looking at the picture. If you draw a route past a rock, software has to check that route against the rock's actual position, so his [enc-tiler](https://gitlab.com/sebastianhaas/enc-tiler) saves a database of the original chart features along with the map tiles. His [nav-core](https://gitlab.com/sebastianhaas/nav-core) libraries use it to check a route for trouble.

You may already have [OpenCPN](https://opencpn.org/OpenCPN/info/about.html) aboard, perhaps with licensed charts from [o-charts](https://o-charts.org/). Other apps show buoys that volunteers mapped for [OpenSeaMap](https://wiki.openstreetmap.org/wiki/OpenSeaMap). If two of your apps agree about a buoy, they may both have gotten it from the same volunteer.

## The same chart lost a link in one of two programs

Jeremy has a [symbology lab](https://beetlebug.org/tile57/symbology-app/) and a little language for writing chart tests. He makes up a tiny chart with one odd patch of depth in it, sets the scale and the boat's safety contour, and writes down which fill and pattern ought to appear. Anyone else can run that test on their own software. Brandon wondered how much of what a sailor expects from a chart you can even describe in a style for MapLibre, the web mapping software that draws CharTiles. A test like Jeremy's gives us a particular patch of water to argue over.

I tried the same idea with a real chart. We put one NOAA file through CharTiles and tile57 and compared the data that came out. Both kept the wreck's depth blank. Hooray!

Then we got to the buoys. NOAA's file says outright which light belongs to which buoy, and our comparison could follow that link in CharTiles. Through the tile57 interface we tested, we could identify the light but couldn't establish its link to the buoy. The link wasn't in the exports we read from version 0.4.0. That's one chart and one release, so please don't read it as a grade for tile57. Both programs put the light and the buoy at the same coordinates, so I'd never have spotted it by looking at the screen. [The test and its results](https://github.com/ivanoats/chartiles/blob/2b7ebe3564bc54f01b14b2517b0a46e1d6eedb9d/tests/fixtures/README.md#shared-shilshole-verification-case) are public if you want to check my work.

Sebastian would like us to share more of the work of converting charts. He'd also like a better answer for a national hydrographic office considering opening up its data. I can see why. Somebody at that office is going to get an email about a missing buoy, and they'll need to know which edition the sailor had and which program dropped it. With open code we can at least go look. (You still need the office's permission to pass its charts around.)

## Help me test this wreck

We agreed to write up our use cases and poke around in each other's projects. Sebastian offered to survey the existing tools, and we'll check in after the New Year. We haven't decided whether to share one chart engine or keep our own and run the same tests on all of them.

Meanwhile I'd like to try something with sailors in Puget Sound and British Columbia. Do it ashore, please. CharTiles is for looking things up and it isn't for navigation. [Open the wreck](/inspect.html?view=features#18/47.6766/-122.4145), tap it, and tell me what you think the depth message means. Then try to send me back to the exact wreck and chart edition you saw. That second part may be annoying, because the link I can give you today only gets you to the right patch of water. Tell me where you got stuck.

And if you've ever pointed at a plotter and wished you could show the person who made it what you were seeing, send me that spot too. It could be our next test. You don't need a GitHub account. I'm [on Bluesky](https://bsky.app/profile/ivanstorck.com).
