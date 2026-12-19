import unittest

from shapely.geometry import LineString, Point, box, mapping

from pipeline.build import normalize
from pipeline.depth_audit import analyze, line_ends, summary


def feature(layer, geometry, **props):
    return normalize({'geometry': mapping(geometry), 'properties': props}, 'US5TEST', layer)


def contour(*points, name='line'):
    return feature('DEPCNT', LineString(points), LNAM=name, VALDCO=18.2)


class DepthAuditTests(unittest.TestCase):
    def setUp(self):
        self.layers = {
            'DEPARE': [feature('DEPARE', box(2, 1, 6, 5), LNAM='area', DRVAL1=9.1, DRVAL2=182.8),
                       feature('DEPARE', box(6, 1, 7, 5), LNAM='unknown', DRVAL1=0)],
            'DEPCNT': [contour((2, 3), (12, 3))],
            'SOUNDG': [feature('SOUNDG', Point(x, 2, z)) for x, z in [(2, 1), (3, 45), (4, 60)]]
        }

    def run_audit(self, *lines):
        return analyze(self.layers, {'13-16': lines}, box(0, 0, 10, 10),
                       box(-1, -1, 11, 11), {'13-16': [box(2, 0, 4, 4)]})

    def test_source_precedes_mask_and_soundings_exclude_boundary(self):
        result = self.run_audit(contour((2, 3), (4, 3)))
        area, unknown = result['areas']
        self.assertEqual(area['skipped'], [18.2])
        self.assertEqual((area['span_m'], area['soundings'], area['min_m'], area['max_m']),
                         (173.7, 2, 45, 60))
        self.assertIsNone(unknown['span_m'])
        self.assertIsNone(unknown['min_m'])
        end, = result['source_ends']
        self.assertEqual(end['kind'], 'internal_boundary')
        self.assertEqual(end['retained'], ['13-16'])
        self.assertEqual(end['skipped_by'], [area['key']])
        self.assertEqual(summary(result), [2, 1, 1, 1, 1, 1, 1, 0, 0, 1, 0])

    def test_roundoff_matches_only_the_same_feature(self):
        result = self.run_audit(contour((2 + 1e-12, 3), (10, 3)))
        self.assertEqual(result['source_ends'][0]['retained'], ['13-16'])
        result = self.run_audit(contour((2 + 1e-12, 3), (10, 3), name='other'))
        self.assertEqual(result['source_ends'][0]['retained'], [])

    def test_cut_provenance_and_unexplained_changes(self):
        result = self.run_audit(contour((4, 3), (10, 3)), contour((5, 3), (10, 4)))
        self.assertEqual([e['kind'] for e in result['added_ends']],
                         ['mask_cut', 'archive_cut', 'review', 'review'])
        self.assertEqual(result['source_ends'][0]['retained'], [])

    def test_cell_boundary_and_new_cell_cut(self):
        self.layers['DEPCNT'] = [contour((1, 3), (8, 3))]
        result = analyze(self.layers, {'13-16': [contour((1, 3), (7, 3))]},
                         box(0, 0, 10, 10), box(1, 0, 7, 10), {'13-16': []})
        self.assertEqual(result['source_ends'][0]['kind'], 'cell_edge')
        self.assertEqual(result['added_ends'][0]['kind'], 'cell_cut')

    def test_exposed_junction_is_already_in_source(self):
        self.layers['DEPCNT'].append(contour((2, 3), (1, 3), name='other'))
        result = self.run_audit(contour((2, 3), (10, 3)))
        self.assertEqual(result['source_ends'][0]['kind'], 'connected')
        self.assertEqual(result['source_ends'][0]['retained'], ['13-16'])
        self.assertEqual(len(result['added_ends']), 1)

    def test_rings_and_interior_vertices_are_connected(self):
        _, degree = line_ends([contour((2, 3), (3, 3), (3, 4), (2, 3)),
                               contour((3, 3), (4, 3), name='other')])
        self.assertEqual(degree[(2, 3)], 2)
        self.assertEqual(degree[(3, 3)], 3)

    def test_retained_workspace_and_digest_guard(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pipeline import build, depth_audit

        with TemporaryDirectory() as folder:
            stage = Path(folder)
            archive = stage / 'chart.pmtiles'
            archive.write_bytes(b'fixture')
            name = 'US5TEST'
            manifest = dict(sha256=build.digest(archive), bounds=[0, 0, 10, 10],
                            sources=[dict(name=name, cscale='12000')], minzoom=13, maxzoom=16,
                            coverage_policy=dict(band_zooms={'5': 13}, spans={name: [[13, 16]]}),
                            counts_by_cell={name: {k: len(v) for k, v in self.layers.items()}})
            (stage / 'manifest.json').write_text(json.dumps(manifest))
            self.layers['M_COVR'] = [feature('M_COVR', box(-1, -1, 11, 11), CATCOV=1)]
            for layer, features in self.layers.items():
                (stage / f'{name}-{layer}.json').write_text(json.dumps(dict(features=features)))
            empty = depth_audit.audit(stage)['cells'][name]
            self.assertEqual(empty['source_ends'][0]['retained'], [])
            self.assertEqual(empty['added_ends'], [])
            output = dict(features=[contour((2, 3), (10, 3))])
            (stage / 'DEPCNT.13-16.geojson').write_text(json.dumps(output))
            with self.assertRaisesRegex(ValueError, 'US5TEST: no coverage span for band 13-16'):
                depth_audit.selected_contours(stage, [(13, 16)], {}, {})
            report = depth_audit.audit(stage)
            self.assertEqual(report['cells'][name]['added_ends'][0]['kind'], 'archive_cut')
            (stage / 'DEPCNT.13-16.geojson').write_text('{')
            with self.assertRaises(json.JSONDecodeError):
                depth_audit.audit(stage)
            archive.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'digest'):
                depth_audit.audit(stage)

    def test_builder_omits_empty_contour_bands(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pipeline import build, depth_audit

        names = ['US3TEST', 'US4TEST', 'US5TEST']
        bands = ['8-10', '11-12', '13-16']
        cells = [dict(name=name, cscale=scale) for name, scale in
                 zip(names, ('80000', '40000', '12000'))]
        config = dict(bounds=[0, 0, 10, 10], minzoom=8, maxzoom=16,
                      band_zooms={'3': 8, '4': 11, '5': 13})
        # Each finer footprint completely masks the previous cell. A contour
        # in a cell therefore survives only in its own zoom range.
        for drawn in ((), (2,), (0, 2), (0,), (0, 1, 2)):
            with self.subTest(populated=[bands[i] for i in drawn]), TemporaryDirectory() as folder:
                stage = Path(folder)
                grouped = {layer: [] for layer in
                           ('M_COVR', 'DEPARE', 'DEPCNT', 'SOUNDG', 'LNDARE', 'COALNE')}
                counts = {}
                for i, name in enumerate(names):
                    layers = {
                        'M_COVR': [feature('M_COVR', box(-1, -1, 11, 11), CATCOV=1)],
                        'DEPARE': [feature('DEPARE', box(2, 1, 6, 5), LNAM='area',
                                           DRVAL1=9.1, DRVAL2=182.8)],
                        'DEPCNT': [contour((2, 3), (10.5, 3))] if i in drawn else [],
                        'SOUNDG': [feature('SOUNDG', Point(3, 2, 45), LNAM='sounding')],
                        'LNDARE': [feature('LNDARE', box(0, 0, 1, 1), LNAM='land')],
                        'COALNE': [feature('COALNE', LineString([(0, 1), (1, 1)]), LNAM='coast')],
                    }
                    counts[name] = {layer: len(features) for layer, features in layers.items()}
                    for layer, features in layers.items():
                        for f in features:
                            f['type'] = 'Feature'
                            grouped[layer].append(normalize(f, name, layer))
                        if features:
                            (stage / f'{name}-{layer}.json').write_text(
                                json.dumps(dict(type='FeatureCollection', features=features)))

                selected, policy = build.apply_policy(grouped, cells, config)
                for low, high in build.zoom_ranges(policy, config):
                    build.layer_arguments(stage, selected, policy, low, high)
                self.assertEqual(sorted(p.name for p in stage.glob('DEPCNT.*.geojson')),
                                 sorted(f'DEPCNT.{bands[i]}.geojson' for i in drawn))

                archive = stage / 'chart.pmtiles'
                archive.write_bytes(b'fixture')
                manifest = dict(config, sha256=build.digest(archive), sources=cells,
                                coverage_policy=policy, counts_by_cell=counts)
                (stage / 'manifest.json').write_text(json.dumps(manifest))
                report = depth_audit.audit(stage)
                self.assertEqual(report['archive_sha256'], manifest['sha256'])
                self.assertEqual(list(report['cells']), names)
                for i, name in enumerate(names):
                    cell = report['cells'][name]
                    expected = [bands[i]] if i in drawn else []
                    self.assertEqual([e['retained'] for e in cell['source_ends']],
                                     [expected] if expected else [])
                    self.assertEqual([(e['band'], e['kind']) for e in cell['added_ends']],
                                     [(bands[i], 'archive_cut')] if expected else [])
                    self.assertEqual(summary(cell)[5:7], [int(bool(expected))] * 2)

                archive.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, 'Archive digest differs from manifest'):
                    depth_audit.audit(stage)
