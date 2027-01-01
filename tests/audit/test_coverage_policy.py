import unittest
from shapely.geometry import box, mapping, shape
from pipeline.build import policy_layer_counts
from pipeline.coverage_policy import apply, band_of, check, coverages, plan, rank


def covr(cell, bounds, category=1):
    return {'properties': {'source_cell': cell, 'CATCOV': category}, 'geometry': mapping(box(*bounds))}


def point(cell, x, y, key):
    return {'type': 'Feature', 'properties': {'source_cell': cell, 'feature_key': key},
            'geometry': {'type': 'Point', 'coordinates': [x, y]}}


# A coastal cell under the whole square, an approach cell over its west half,
# and two harbor cells: a 1:12,000 over the approach cell's south-west corner
# and a 1:22,000 overlapping it.
CELLS = [{'name': 'US3TEST', 'cscale': '80000'}, {'name': 'US4TEST', 'cscale': '40000'},
         {'name': 'US5FINE', 'cscale': '12000'}, {'name': 'US5WIDE', 'cscale': '22000'}]
COVERAGE = coverages([covr('US3TEST', [0, 0, 4, 4]), covr('US4TEST', [0, 0, 2, 4]),
                      covr('US5FINE', [0, 0, 1, 1]), covr('US5WIDE', [0.5, 0, 1.5, 1])])
ZOOMS = {'3': 8, '4': 11, '5': 13}


class CoveragePolicyTests(unittest.TestCase):
    def test_band_and_rank(self):
        self.assertEqual(band_of('US5SEAGK'), 5)
        self.assertEqual([c['name'] for c in sorted(CELLS, key=rank)],
                         ['US5FINE', 'US5WIDE', 'US4TEST', 'US3TEST'])
        with self.assertRaises(ValueError):
            band_of('USXTEST')

    def test_selection_is_deterministic(self):
        first = plan(CELLS, COVERAGE, 8, 16, ZOOMS)
        again = plan(list(reversed(CELLS)), COVERAGE, 8, 16, ZOOMS)
        self.assertEqual({n: [(l, h) for l, h, _ in r] for n, r in first.items()},
                         {n: [(l, h) for l, h, _ in r] for n, r in again.items()})
        for name in first:
            for (_, _, a), (_, _, b) in zip(first[name], again[name]):
                self.assertTrue((a is None and b is None) or a.equals(b))

    def test_each_band_starts_at_its_zoom(self):
        spans = plan(CELLS, COVERAGE, 8, 16, ZOOMS)
        self.assertEqual(spans['US3TEST'][0][0], 8)
        self.assertEqual(spans['US4TEST'][0][0], 11)
        self.assertEqual(spans['US5FINE'], [(13, 16, None)])
        # The coastal cell's spans break where the approach and harbor bands start.
        self.assertEqual([(l, h) for l, h, _ in spans['US3TEST']], [(8, 10), (11, 12), (13, 16)])

    def test_no_feature_drawn_twice_in_an_overlap(self):
        spans = plan(CELLS, COVERAGE, 8, 16, ZOOMS)
        # One buoy, charted by every cell, inside the two harbor cells' overlap.
        drawn = {cell['name']: apply(point(cell['name'], 0.75, 0.5, cell['name'] + ':BOYLAT:1'), spans[cell['name']])
                 for cell in CELLS}
        for zoom in range(8, 17):
            at = [n for n, copies in drawn.items()
                  if any(c['tippecanoe']['minzoom'] <= zoom <= c['tippecanoe']['maxzoom'] for c in copies)]
            self.assertEqual(len(at), 1, f'zoom {zoom}: {at}')
        self.assertEqual(drawn['US5WIDE'], [])

    def test_coarser_cell_shows_where_the_finer_ends(self):
        spans = plan(CELLS, COVERAGE, 8, 16, ZOOMS)
        copies = apply(point('US3TEST', 3, 3, 'US3TEST:BOYLAT:2'), spans['US3TEST'])
        self.assertEqual([(c['tippecanoe']['minzoom'], c['tippecanoe']['maxzoom']) for c in copies],
                         [(8, 10), (11, 12), (13, 16)])
        self.assertEqual(policy_layer_counts({'BOYLAT': copies}), {'BOYLAT': 1})

    def test_clipping_keeps_provenance(self):
        spans = plan(CELLS, COVERAGE, 8, 16, ZOOMS)
        area = {'type': 'Feature', 'properties': {'source_cell': 'US4TEST', 'feature_key': 'US4TEST:DEPARE:9', 'DRVAL1': 2},
                'geometry': mapping(box(0, 0, 2, 2))}
        copies = apply(area, spans['US4TEST'])
        self.assertEqual({c['properties']['feature_key'] for c in copies}, {'US4TEST:DEPARE:9'})
        self.assertAlmostEqual(shape(copies[0]['geometry']).area, 4.0)
        self.assertAlmostEqual(shape(copies[-1]['geometry']).area, 4.0 - 1.5)

    def test_a_remnant_too_small_for_any_tile_is_dropped(self):
        def area(width, height=5e-8):
            return {'type': 'Feature', 'geometry': mapping(box(0, 0, width, height)), 'properties': {}}
        corner = [(8, 9, box(0, 0, 1, 1))]
        self.assertEqual(apply(area(1 + 5e-8), corner), [])
        self.assertEqual(len(apply(area(1 + 9e-8), corner)), 1)
        # A source area nothing clipped stays, whatever its size.
        self.assertEqual(len(apply(area(5e-8), [(8, 9, None)])), 1)

    def test_explicit_exclusion_is_not_coverage(self):
        coverage = coverages([covr('US5FINE', [0, 0, 1, 1]), covr('US5FINE', [0, 0, 0.5, 1], 2)])
        self.assertAlmostEqual(coverage['US5FINE'].area, 0.5)

    def test_check_finds_no_overlap_or_gap(self):
        spans = plan(CELLS, COVERAGE, 8, 16, ZOOMS)
        rows = check(spans, COVERAGE, 8, 16)
        self.assertEqual([r['zoom'] for r in rows], list(range(8, 17)))
        for row in rows:
            self.assertLess(row['overlap_share'], 1e-9)
            self.assertLess(row['gap_share'], 1e-9)

    def test_without_band_zooms_overlaps_resolve_at_every_zoom(self):
        spans = plan(CELLS[2:], COVERAGE, 8, 16)
        self.assertEqual(spans['US5FINE'], [(8, 16, None)])
        self.assertAlmostEqual(COVERAGE['US5WIDE'].difference(spans['US5WIDE'][0][2]).area, 0.5)


if __name__ == '__main__':
    unittest.main()
