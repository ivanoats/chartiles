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
                                         'near_shore': True, 'seamark:type': 'rock'}, 'rock')
        self.assertEqual(kept, {'type': 'rock', 'osm_id': 7, 'seamark:type': 'rock', 'kind': 'rock'})

    def test_a_mark_in_two_tiles_counts_once_and_its_point_wins(self):
        def item(geometry, kind):
            return {'geometry': mapping(geometry), 'properties': {'type': kind, 'osm_id': 1}}
        area = {'seamark': {'extent': 4096, 'features': [item(box(10, 10, 30, 30), 'wreck')]}}
        point = {'seamark': {'extent': 4096, 'features': [item(Point(12, 12), 'wreck'), item(LineString([(0, 0), (1, 1)]), 'pontoon')]}}
        tiles = [(0, 0, area), (0, 0, point)]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build_bc, 'fetch_tile', side_effect=tiles), \
                mock.patch.object(build_bc, 'lonlat_tile', side_effect=[(0, 0), (1, 0)]):
            _, marks, docks = build_bc.read_seamap([0, 0, 1, 1], Path(folder))
        self.assertEqual(len(marks), 1)
        self.assertEqual((marks[0][0].x, marks[0][0].y), build_bc.tile_lonlat(12 / 4096, 12 / 4096))
        self.assertEqual(len(docks), 1)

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
