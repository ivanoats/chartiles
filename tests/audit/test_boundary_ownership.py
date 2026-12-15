import unittest

from shapely.geometry import LineString, Point, box, mapping

from pipeline.build import apply_policy, build_summary, normalize


def feature(cell, layer, geometry, identity='buoy', **properties):
    return normalize({'type': 'Feature', 'geometry': mapping(geometry),
                      'properties': {'LNAM': identity, **properties}}, cell, layer)


def build(footprints, features, bounds=(0, 0, 2, 2), exclusions=(), scales=None):
    scales = scales or {}
    cells = [{'name': name, 'cscale': scales.get(name, 12000)} for name in footprints]
    grouped = {'M_COVR': [feature(name, 'M_COVR', area, CATCOV=1)
                          for name, area in footprints.items() if area is not None]}
    grouped['M_COVR'].extend(exclusions)
    for item in features:
        grouped.setdefault(item['properties']['source_layer'], []).append(item)
    return apply_policy(grouped, cells, {'bounds': bounds, 'minzoom': 8, 'maxzoom': 16,
                                         'band_zooms': {'5': 13}})


class BoundaryOwnershipTests(unittest.TestCase):
    def test_ambiguous_hazards_keep_provenance_across_zoom_ranges(self):
        footprints = {'US3WEST': box(0, 0, 1, 2), 'US3EAST': box(1, 0, 2, 2),
                      'US5TEST': box(0, 0, .25, .25)}
        for identities in [('first', 'second'), (None, None), ('first', None)]:
            with self.subTest(identities=identities):
                hazards = [feature(name, layer, Point(1, 1), identity, RCID=42, VALSOU=5.1)
                           for layer in ('UWTROC', 'OBSTRN', 'WRECKS')
                           for name, identity in zip(('US3WEST', 'US3EAST'), identities)]
                layers, audit = build(footprints, hazards)
                summary = build_summary({'bytes': 1, 'build_seconds': 1, 'counts': {}, 'coverage_policy': audit})
                edges = summary['ambiguous_edges']
                self.assertEqual((edges['matches'], edges['record_count'], edges['locations']), (6, 12, 1))
                for hazard in hazards:
                    props = hazard['properties']
                    copies = [f for f in layers[props['source_layer']] if f['properties'] == props]
                    self.assertEqual(len(copies), 2)
                    rows = [r for r in edges['records'] if r['feature_key'] == props['feature_key']]
                    self.assertEqual([r['zooms'] for r in rows], [[8, 12], [13, 16]])
                    for row in rows:
                        self.assertEqual(row['source_cell'], props['source_cell'])
                        self.assertEqual(row['source_layer'], props['source_layer'])
                        self.assertEqual(row['bounds'], [1, 1, 1, 1])

    def test_shared_hazard_identifier_requires_consistent_attributes(self):
        footprints = {'US5LEFT': box(0, 0, 1, 2), 'US5RIGHT': box(1, 0, 2, 2)}
        cases = [
            ('UWTROC', 'VALSOU', 5.4, 5.1),
            ('UWTROC', 'WATLEV', 3, 4),
            ('UWTROC', 'QUASOU', ['6'], ['2']),
            ('OBSTRN', 'CATOBS', 1, 2),
            ('WRECKS', 'CATWRK', 1, 2),
        ]
        for layer, field, value, conflict in cases:
            left = feature('US5LEFT', layer, Point(1, 1), 'hazard', **{field: value})
            for attributes, expected in [({field: value}, 1), ({field: conflict}, 2), ({}, 2)]:
                with self.subTest(layer=layer, field=field, right=attributes):
                    right = feature('US5RIGHT', layer, Point(1, 1), 'hazard', **attributes)
                    layers, audit = build(footprints, [left, right])
                    self.assertEqual(len(layers[layer]), expected)
                    self.assertEqual(audit['edge_duplicates_removed'], 2 - expected)
                    self.assertEqual([row['reason'] for row in audit['edge_review']],
                                     [] if expected == 1 else ['ambiguous match'] * 2)

    def test_shilshole_dimension_loss_preserves_original_point_and_line(self):
        north = 'US5SEAHK'
        edge = 47.7
        footprints = {north: box(-122.475, edge, -122.4, 47.775),
                      'US5SEAGK': box(-122.475, 47.625, -122.4, edge)}
        items = [feature(north, 'DEPARE', box(-122.42, edge, -122.41, 47.71)),
                 feature(north, 'DEPCNT', LineString([(-122.42, edge), (-122.41, 47.71)])),
                 feature(north, 'BOYLAT', Point(-122.42, edge)),
                 feature(north, 'COALNE', LineString([(-122.42, edge), (-122.41, edge)]))]
        layers, audit = build(footprints, items, (-122.43, 47.66, -122.38, edge))
        self.assertEqual(audit['collapsed_by_cell'][north], {'DEPARE': 1, 'DEPCNT': 1})
        self.assertFalse(layers['DEPARE'] or layers['DEPCNT'])
        self.assertEqual(len(layers['BOYLAT']), 1)
        self.assertEqual(len(layers['COALNE']), 1)
        self.assertEqual([r['reason'] for r in audit['edge_review']], ['unexpected owner'] * 2)

    def test_south_and_west_win_even_when_neighbor_ranks_first(self):
        for other, line in [(box(0, 1, 1, 2), LineString([(0, 1), (1, 1)])),
                            (box(1, 0, 2, 1), LineString([(1, 0), (1, 1)]))]:
            footprints = {'US5AAA': other, 'US5ZZZ': box(0, 0, 1, 1)}
            items = [feature(name, 'COALNE', line) for name in footprints]
            layers, audit = build(footprints, items)
            self.assertEqual([f['properties']['source_cell'] for f in layers['COALNE']], ['US5ZZZ'])
            self.assertEqual(audit['edge_duplicates_removed'], 1)

    def test_equal_ownership_prefers_finer_scale_before_name(self):
        footprints = {'US5AAA': box(0, 0, 2, 2), 'US5ZZZ': box(0, 0, 1, 1)}
        items = [feature(name, 'BOYLAT', Point(.5, 0)) for name in footprints]
        layers, audit = build(footprints, items, scales={'US5AAA': 22000, 'US5ZZZ': 12000})
        self.assertEqual([f['properties']['source_cell'] for f in layers['BOYLAT']], ['US5ZZZ'])
        self.assertEqual(audit['edge_duplicates_removed'], 1)

    def test_excluded_southern_strip_cannot_own_northern_buoy(self):
        footprints = {'US5SOUTH': box(0, 0, 1, 1), 'US5NORTH': box(0, 1, 1, 2)}
        strip = feature('US5SOUTH', 'M_COVR', box(0, .9, 1, 1), CATCOV=2)
        buoy = feature('US5NORTH', 'BOYLAT', Point(.5, 1))
        layers, audit = build(footprints, [buoy], exclusions=[strip])
        self.assertEqual(len(layers['BOYLAT']), 1)
        self.assertEqual(audit['edge_review'], [])

    def test_shilshole_buoy_at_simulated_harbor_edge(self):
        buoy = Point(-122.406012, 47.668178)
        footprints = {'US3TEST': box(-122.43, 47.66, -122.38, 47.70),
                      'US5SEAGK': box(-122.43, buoy.y, -122.38, 47.70)}
        bounds = footprints['US3TEST'].bounds
        coarse = feature('US3TEST', 'BOYLAT', buoy, '0226E4F66EDC270F')
        light = feature('US5SEAGK', 'LIGHTS', buoy)
        layers, _ = build(footprints, [coarse, light], bounds)
        self.assertEqual(len(layers['LIGHTS']), 1)
        self.assertEqual([f['tippecanoe']['minzoom'] for f in layers['BOYLAT']], [8, 13])
        for identity, count in [('0226E4F66EDC270F', 1), ('other', 2), (None, 2)]:
            fine = feature('US5SEAGK', 'BOYLAT', buoy, identity)
            layers, audit = build(footprints, [coarse, fine], bounds)
            high = [f for f in layers['BOYLAT'] if f['tippecanoe']['maxzoom'] == 16]
            self.assertEqual(len(high), count)
            self.assertEqual(len(audit['edge_review']), 2 if count == 2 else 0)
            self.assertTrue(any(f['properties']['source_cell'] == 'US5SEAGK' for f in high))

    def test_coastal_buoy_between_two_harbor_cells(self):
        footprints = {'US3TEST': box(0, 0, 2, 2), 'US5LEFT': box(0, 0, 1, 2),
                      'US5RIGHT': box(1, 0, 2, 2)}
        items = [feature('US3TEST', 'BOYLAT', Point(1, 1))]
        layers, _ = build(footprints, items)
        self.assertEqual([f['tippecanoe']['minzoom'] for f in layers['BOYLAT']], [8, 13])

    def test_exclusion_and_missing_original_coverage(self):
        area = box(0, 0, 2, 2)
        exclusion = feature('US5TEST', 'M_COVR', box(.5, .5, 1.5, 1.5), CATCOV=2)
        items = [feature(cell, 'BOYLAT', Point(1, 1)) for cell in ('US3TEST', 'US5TEST')]
        layers, _ = build({'US3TEST': area, 'US5TEST': area}, items, exclusions=[exclusion])
        self.assertEqual({f['properties']['source_cell'] for f in layers['BOYLAT']}, {'US3TEST'})
        for footprint in (None, box(.5, .5, 1.5, 1.5)):
            with self.assertRaisesRegex(ValueError, 'US5TEST'):
                build({'US3TEST': area, 'US5TEST': footprint}, items,
                      exclusions=[exclusion] if footprint is not None else [])
