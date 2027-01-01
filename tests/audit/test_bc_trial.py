import http.client
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from shapely.geometry import LineString, Point, box, mapping
from pipeline import build_bc

LEVELS = [0, 2, 5, 10]


class DepthBandTests(unittest.TestCase):
    def test_elevations_become_depth_ranges(self):
        self.assertEqual(build_bc.band(-2.0, LEVELS), (2, 5))
        self.assertEqual(build_bc.band(-0.0, LEVELS), (0, 2))

    def test_open_ends_claim_no_limit(self):
        self.assertEqual(build_bc.band(4294967295.0, LEVELS), (None, 0))
        self.assertEqual(build_bc.band(-10.0, LEVELS), (10, None))

    def test_an_unknown_level_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, 'not one of'):
            build_bc.band(-7.0, LEVELS)

    def test_bands_stop_at_the_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bands.geojsonl'
            path.write_text('\x1e' + json.dumps({'geometry': mapping(box(0, 0, 4, 2)), 'properties': {'low': -5, 'high': -2}}))
            (_, geometry), = build_bc.clipped(path, box(0, 0, 1, 2), 'Polygon')
            self.assertEqual(geometry.bounds, (0, 0, 1, 2))

    def test_a_band_that_only_touches_the_boundary_is_dropped(self):
        self.assertIsNone(build_bc.parts(box(0, 0, 1, 1).intersection(box(1, 0, 2, 1)), 'Polygon'))


class LandTests(unittest.TestCase):
    def test_lakes_are_land_and_islands_stay_apart(self):
        island = box(6, 0, 7, 1)
        land = build_bc.without_lakes(box(0, 0, 4, 4).difference(box(1, 1, 2, 2)).union(island))
        self.assertEqual(land.area, 17)


class MarkTests(unittest.TestCase):
    def test_seamark_types_map_to_simple_symbols(self):
        expected = {'buoy_lateral': 'buoy', 'beacon_isolated_danger': 'beacon', 'daymark': 'beacon',
                    'light_minor': 'light', 'rock': 'rock', 'mooring': None, 'ferry_route': None}
        self.assertEqual({t: build_bc.mark_kind({'type': t}) for t in expected}, expected)
        self.assertEqual(build_bc.mark_kind({'type': 'landmark', 'light': 'Fl.G.4s'}), 'light')
        self.assertIsNone(build_bc.mark_kind({'type': 'landmark'}))

    def test_depths_seamap_read_from_other_grids_are_dropped(self):
        kept = build_bc.mark_properties({'type': 'rock', 'osm_id': 7, 'seabed_depth': 0.7, 'surrounding_depth': 0.8,
                                         'near_shore': True, 'seamark:type': 'rock'}, 'rock', 'way/7')
        self.assertEqual(kept, {'type': 'rock', 'osm_id': 'way/7', 'seamark:type': 'rock', 'kind': 'rock'})

    def read(self, *tiles, side=box(-180, -86, 180, 86)):
        """Read fake side-by-side tiles; each item is a geometry, a type, and an OSM element type and number."""
        layers = [(x, 0, {'seamark': {'extent': 4096, 'features': [
            {'geometry': mapping(geometry), 'id': (element << 44) | number, 'properties': {'type': kind, 'osm_id': number}}
            for geometry, kind, element, number in items]}}) for x, items in enumerate(tiles)]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build_bc, 'fetch_tile', side_effect=layers), \
                mock.patch.object(build_bc, 'lonlat_tile', side_effect=[(0, 0), (len(tiles) - 1, 0)]):
            return build_bc.read_seamap([0, 0, 1, 1], Path(folder), side)

    def test_a_mark_in_two_tiles_counts_once_and_its_point_wins(self):
        _, marks, docks = self.read([(box(10, 10, 30, 30), 'wreck', 2, 1)],
                                    [(Point(12, 12), 'wreck', 2, 1), (LineString([(0, 0), (1, 1)]), 'pontoon', 2, 9)])
        self.assertEqual(len(marks), 1)
        self.assertEqual((marks[0][0].x, marks[0][0].y), build_bc.tile_lonlat(1 + 12 / 4096, 12 / 4096))
        self.assertEqual([p['osm_id'] for _, p in docks], ['way/9'])

    def test_a_node_and_a_way_with_one_number_are_two_marks(self):
        _, marks, _ = self.read([(Point(1, 1), 'rock', 1, 5), (box(10, 10, 20, 20), 'rock', 2, 5)])
        self.assertEqual({p['osm_id'] for _, p in marks}, {'node/5', 'way/5'})

    def test_an_area_across_the_boundary_keeps_its_canadian_part(self):
        edge = build_bc.tile_lonlat(1, 0)[0]
        _, marks, _ = self.read([(box(3000, 10, 4096, 30), 'wreck', 2, 1)], [(box(0, 10, 900, 30), 'wreck', 2, 1)],
                                side=box(edge, -86, 180, 86))
        self.assertEqual(len(marks), 1)
        self.assertGreater(marks[0][0].x, edge)

    def test_a_truncated_tile_is_fetched_again(self):
        with mock.patch.object(build_bc, 'download', side_effect=[http.client.IncompleteRead(b''), None]) as download, \
                mock.patch.object(build_bc.time, 'sleep'):
            build_bc.download_tile('x', Path('x'))
        self.assertEqual(download.call_count, 2)

    def test_each_seamap_release_has_its_own_cache(self):
        self.assertEqual(build_bc.release_folder(Path('c'), 'Seamap 2026-12-28, from data 2026-12-21'),
                         Path('c/seamap-2026-12-28-from-data-2026-12-21'))

    def test_a_mark_lost_in_tiling_stops_the_build(self):
        with mock.patch.object(build_bc.subprocess, 'check_output', return_value='{"properties":{"osm_id":1}},\n'), \
                self.assertRaisesRegex(ValueError, r'\[2\]'):
            build_bc.verify_marks('x', [(None, {'osm_id': 1}), (None, {'osm_id': 2})], 14)

    def test_tile_arithmetic_round_trips(self):
        x, y = build_bc.lonlat_tile(-123.3, 48.8)
        west, north = build_bc.tile_lonlat(x, y)
        east, south = build_bc.tile_lonlat(x + 1, y + 1)
        self.assertTrue(west <= -123.3 < east and south < 48.8 <= north)


class OutputTests(unittest.TestCase):
    def test_trial_data_stays_out_of_the_folder_site_builds_copy(self):
        self.assertFalse(build_bc.TARGET.is_relative_to(build_bc.ROOT / 'web/public'))


if __name__ == '__main__':
    unittest.main()
