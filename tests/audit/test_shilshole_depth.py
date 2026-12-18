import json
from pathlib import Path
import unittest

from shapely.geometry import Point, shape

from pipeline.build import apply_policy


class ShilsholeDepthTests(unittest.TestCase):
    def test_source_endpoints_survive_selection(self):
        fixture = Path(__file__).parents[1] / 'fixtures' / 'shilshole-depth.json'
        layers = json.loads(fixture.read_text())
        endpoints = layers.pop('endpoints')
        selected, _ = apply_policy(layers, [{'name': 'US5SEAGK', 'cscale': '12000'}],
                                   {'bounds': [-123.15, 47, -122.15, 48.15],
                                    'minzoom': 13, 'maxzoom': 16})
        for layer in ('DEPARE', 'DEPCNT'):
            original = {f['properties']['LNAM']: shape(f['geometry']) for f in layers[layer]}
            self.assertCountEqual(original.keys(), [f['properties']['LNAM'] for f in selected[layer]])
            for f in selected[layer]:
                self.assertTrue(original[f['properties']['LNAM']].equals(shape(f['geometry'])))
        area, = selected['DEPARE']
        boundary = shape(area['geometry']).boundary
        self.assertEqual(len(endpoints), 6)
        for end in endpoints:
            point = Point(end['xy'])
            self.assertTrue(boundary.covers(point))
            touching = [f['properties']['LNAM'] for f in selected['DEPCNT']
                        if shape(f['geometry']).boundary.covers(point)]
            self.assertEqual(touching, [end['contour']])
