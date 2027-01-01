import unittest
from shapely.geometry import box, mapping, shape
from pipeline.build import apply_policy, foreign_waters, withhold_sources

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

    def test_a_foreign_hazard_or_shallow_depth_stops_the_build(self):
        rock = feature('UWTROC', box(1, 1, 1, 1).centroid, 'rock', SORIND='CA,CA,graph,CA1')
        for layer, item in (('UWTROC', rock), ('SOUNDG', sounding(1, 4, 'CA,CA,graph,CA1'))):
            with self.subTest(layer), self.assertRaisesRegex(ValueError, 'review'):
                withhold_sources({layer: [item]}, ['CA'])


if __name__ == '__main__':
    unittest.main()
