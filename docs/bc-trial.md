# BC trial: southern Gulf Islands

Built and checked January 1, 2027. Nothing here is published, and nothing links
to it. Publish the [US charts to the border](https://github.com/ivanoats/chartiles/pull/42)
first.

This is a test of covering BC without Canadian Hydrographic Service (CHS)
charts. It puts OpenStreetMap buoys and lights over a Geological Survey of
Canada depth grid. It is a different kind of map from the NOAA build, so it has
its own build, files and page.

## What we learned

**The depths are good enough to keep exploring. The hazards are not.**

- OpenStreetMap has no rocks or obstructions mapped on the Canadian side of
  this area. All 83 rocks in the box are in the San Juans. It has 62 lights, 19
  beacons, 15 buoys and 3 wrecks.
- The grid does not make up for that. On the US side it can be checked against
  NOAA chart US4WA1KH. Of 121 charted rocks, 21 sit where the grid's shallowest
  depth within about 30 m is over 2 m, and 6 where it is over 5 m.
- Typical depths agree. For 333 NOAA soundings of 20 m or less, the median
  difference is 0.05 m, but at 40 of them the grid is more than 3 m deeper. The
  two use slightly different datums, and the grid's US sources may differ from
  its Canadian ones, so read this as a warning and not a score for BC.

## Sources and licences

| File | Source | Licence |
| --- | --- | --- |
| `depths` | [Canada west coast topo-bathymetric DEM](https://open.canada.ca/data/en/dataset/e6e11b99-f0cc-44f7-f5eb-3b995fb1637e), 10 m, Geological Survey of Canada | Open Government Licence – Canada |
| `marks` | OpenStreetMap by way of [Open Waters Seamap](https://github.com/openwatersio/seamap#data-sources) tiles | ODbL (data), CC BY 4.0 (tiles) |

Neither file is used to cut the other. The coastline is drawn over the depths
instead, so the share-alike terms on OpenStreetMap data stay with one file.
Seamap also attaches depths to rocks from other grids. The build drops those.

Two points to settle before publishing:

- The dataset page gives the Open Government Licence, which allows commercial
  use. The report that describes it,
  [Open File 8963](https://doi.org/10.4095/331539), carries a notice that
  limits "this publication or product" to non-commercial copying. The data
  page looks like the one that governs the data. Ask NRCan to confirm.
- The grid includes CHS data under an agreement between the two agencies. Its
  own source map shows CHS and NRCan multibeam outlines over 98% of the water
  here, a Fisheries and Oceans coastal model inshore, and no NONNA or chart
  contours. NONNA and chart contours are used elsewhere on the coast, so check
  again before widening the area.

The report also says the grid is for use at about 1:50,000 and not for navigation.

## Build it

Needs GDAL 3.7 or later, tippecanoe, `pip install shapely mapbox-vector-tile`
and about 16 GB of disk for the
[7.9 GB grid](https://ftp.maps.canada.ca/pub/nrcan_rncan/Topography_Topographie/canada_west_coast_DEM-MNA_cote_ouest_canada/canada_west_coast_DEM_original.gdb.zip).

```sh
python3 pipeline/build_bc.py \
  --dem 'OpenFileGDB:"canada_west_coast_DEM_original.gdb":WEST_COAST_DEM'
npm run dev                          # then open /bc-trial.html
node scripts/bc-trial-file.mjs       # or pack one HTML file that opens without a server
```

`npm run build` and `npm run build:site` leave out the page and its data, which
stay in `web/bc-trial-data/` and are not committed. The trial build stops at the
US boundary charted in NOAA cell US3WA1EF. It reads only the boundary from it.

## Checks

- Every one of the 99 marks is in the finished file.
- At 20,000 random points, 15,264 fell on the Canadian side. The file gives the
  same depth range as the grid at 15,160 of them. Another 97 match a
  neighbouring 10 m cell and 7 do not, on steep shores.
- This check caught a real mistake: GDAL 3.8 writes 0 as the lower limit of the
  deepest band, which had labelled water over 200 m as 100–200 m.

Experimental. Not an official chart. Not for navigation.
