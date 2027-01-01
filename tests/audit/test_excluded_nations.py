from pathlib import Path
import tempfile
import unittest
from unittest import mock
from shapely.geometry import box, mapping, shape
from pipeline import build
from pipeline.build import apply_policy, check_boundary, claim_unlabelled, foreign_waters, unattributed, withhold_sources

CELL = {'name': 'US3WA1EF', 'cscale': '180000'}
CONFIG = {'minzoom': 8, 'maxzoom': 9, 'bounds': [0, 0, 4, 4]}


def area(nation, geometry):
    return {'type': 'Feature', 'geometry': mapping(geometry), 'properties': {'LNAM': 'A1', 'NATION': nation}}


def feature(layer, geometry, key, **props):
    return {'type': 'Feature', 'geometry': mapping(geometry),
            'properties': {'source_cell': CELL['name'], 'source_layer': layer, 'feature_key': key, **props}}


def sounding(x, depth, source):
    return feature('SOUNDG', box(x, 1, x, 1).centroid, f'{x}:{depth}', depth_m=depth, SORIND=source)


class ExcludedNationTests(unittest.TestCase):
    def test_only_the_named_nations_waters_become_no_coverage(self):
        holes = foreign_waters([area('US', box(0, 0, 2, 4)), area('CA', box(2, 0, 4, 4)),
                                area(None, box(0, 0, 1, 1))], CELL['name'], ['CA'])
        self.assertEqual([shape(h['geometry']).bounds for h in holes], [(2, 0, 4, 4)])
        self.assertEqual((holes[0]['properties']['CATCOV'], holes[0]['properties']['source_layer']), (2, 'M_COVR'))

    def test_unlabelled_waters_follow_the_neighbor_that_labels_them(self):
        areas = {'coastal': [area('CA', box(0, 2, 4, 4)), area('US', box(0, 0, 4, 2))],
                 'approach': [area(None, box(0, 2, 2, 3)), area(None, box(0, 1, 2, 2))]}
        self.assertEqual(claim_unlabelled(areas, ['CA']), {'approach': ['A1']})
        self.assertEqual([a['properties']['NATION'] for a in areas['approach']], ['CA', None])

    def test_coverage_left_in_excluded_waters_stops_the_build(self):
        areas = {'coastal': [area('CA', box(0, 2, 4, 4))], 'approach': []}

        def footprints(north):
            return {'coastal': [], 'approach': [feature('M_COVR', box(0, 0, 4, north), 'covr', CATCOV=1)]}
        check_boundary(areas, footprints(2.001), ['CA'], [0, 0, 4, 4])
        wide = footprints(2.01)
        with self.assertRaisesRegex(ValueError, 'approach: covers excluded waters'):
            check_boundary(areas, wide, ['CA'], [0, 0, 4, 4])
        check_boundary(areas, wide, ['CA'], [0, 0, 4, 2])  # Outside the build.
        wide['approach'].append(feature('M_COVR', box(0, 2, 4, 3), 'hole', CATCOV=2))
        check_boundary(areas, wide, ['CA'], [0, 0, 4, 4])  # Already no coverage.

    def test_an_unlabelled_area_on_both_sides_is_not_claimed(self):
        areas = {'coastal': [area('CA', box(0, 2, 4, 4))], 'approach': [area(None, box(0, 1, 4, 3.5))]}
        self.assertEqual(claim_unlabelled(areas, ['CA']), {})
        footprints = {'coastal': [], 'approach': [feature('M_COVR', box(0, 1, 4, 3.5), 'covr', CATCOV=1)]}
        with self.assertRaisesRegex(ValueError, 'approach: covers excluded waters'):
            check_boundary(areas, footprints, ['CA'], [0, 0, 4, 4])

    def test_the_cut_uses_the_repaired_boundary(self):
        bowtie = {'type': 'Polygon', 'coordinates': [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]]}
        hole, = foreign_waters([{'type': 'Feature', 'geometry': bowtie, 'properties': {'LNAM': 'A1', 'NATION': 'CA'}}],
                               CELL['name'], ['CA'])
        self.assertTrue(shape(hole['geometry']).is_valid)
        self.assertEqual(shape(hole['geometry']).area, 2)

    def test_the_archive_stops_at_the_boundary(self):
        holes = foreign_waters([area('CA', box(2, 0, 4, 4))], CELL['name'], ['CA'])
        grouped = {'M_COVR': [feature('M_COVR', box(0, 0, 4, 4), 'covr', CATCOV=1), *holes],
                   'DEPARE': [feature('DEPARE', box(1, 1, 3, 2), 'across')],
                   'SOUNDG': [sounding(1, 5, 'US,US,graph,Chart 1'), sounding(3, 5, 'CA,CA,graph,CA1')]}
        clipped, _ = apply_policy(grouped, [CELL], CONFIG)
        self.assertEqual(shape(clipped['DEPARE'][0]['geometry']).bounds, (1, 1, 2, 2))
        self.assertEqual([f['properties']['feature_key'] for f in clipped['SOUNDG']], ['1:5'])

    def test_deep_foreign_soundings_are_withheld_once_and_listed(self):
        deep = sounding(1, 120, 'CA,CA,graph,CA1')
        grouped = {'SOUNDG': [deep, deep, sounding(1, 120.5, 'US,US,graph,Chart 1'), sounding(1, 3, None)]}
        kept, withheld = withhold_sources(grouped, ['CA'])
        self.assertEqual([f['properties']['feature_key'] for f in kept['SOUNDG']], ['1:120.5', '1:3'])
        self.assertEqual(withheld, [{'feature_key': '1:120', 'source': 'CA,CA,graph,CA1'}])

    def test_features_that_name_no_source_are_kept_and_counted_once(self):
        blank = feature('DEPARE', box(1, 1, 2, 2), 'blank', SORIND='')
        grouped = {'DEPARE': [blank, blank, feature('DEPARE', box(1, 1, 2, 2), 'absent')],
                   'SOUNDG': [sounding(1, 5, 'US,US,graph,Chart 1')],
                   'M_COVR': [feature('M_COVR', box(0, 0, 4, 4), 'covr', CATCOV=1)]}
        kept, _ = withhold_sources(grouped, ['CA'])
        self.assertEqual(kept, grouped)
        self.assertEqual(unattributed(kept), {'DEPARE': 2})

    def test_a_foreign_hazard_or_shallow_depth_stops_the_build(self):
        rock = feature('UWTROC', box(1, 1, 1, 1).centroid, 'rock', SORIND='CA,CA,graph,CA1')
        for layer, item in (('UWTROC', rock), ('SOUNDG', sounding(1, 4, 'CA,CA,graph,CA1')),
                            ('SOUNDG', sounding(1, 50, 'CA,CA,graph,CA1'))):
            with self.subTest(layer), self.assertRaisesRegex(ValueError, 'review'):
                withhold_sources({layer: [item]}, ['CA'])

    def test_a_foreign_footprint_source_does_not_stop_the_build(self):
        hole = feature('M_COVR', box(2, 0, 4, 4), 'hole', CATCOV=2, SORIND='CA,CA,graph,CA1')
        self.assertEqual(withhold_sources({'M_COVR': [hole]}, ['CA']), ({'M_COVR': [hole]}, []))

    def test_a_cell_without_a_footprint_reaches_the_policy_error(self):
        config = {'layers': ['M_COVR', 'DEPARE'], 'exclude_nations': ['CA'], **CONFIG}

        def read(stage, name, source, layer, *rest):
            return [feature('DEPARE', box(1, 1, 3, 2), 'area')] if layer == 'DEPARE' else []
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build, 'read_layer', read), \
                mock.patch.object(build, 'fetch_cell'), mock.patch.object(build, 'verify_revision'), \
                mock.patch.object(build.subprocess, 'check_output', return_value=''):
            grouped, _ = build.extract_cells(Path(folder), [CELL], config, None)
        with self.assertRaisesRegex(ValueError, 'US3WA1EF: no usable source M_COVR'):
            apply_policy(grouped, [CELL], config)


if __name__ == '__main__':
    unittest.main()
