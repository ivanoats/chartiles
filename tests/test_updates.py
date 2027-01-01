import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pipeline.build import ARCHIVE, ROOT, config_file
from pipeline.chart_manifest import archive_file, digest
from pipeline.check_updates import classify_unselected, compare_catalog, payloads, release, rollback


class UpdateTests(unittest.TestCase):
    def test_a_command_line_config_is_a_json_file_in_the_repository(self):
        self.assertEqual(config_file('pipeline/shilshole.json'), ROOT / 'pipeline/shilshole.json')
        outside = Path(tempfile.mkdtemp()) / 'test.json'
        outside.write_text('{}')
        for path in (outside, ROOT / 'README.md', ROOT / 'pipeline/missing.json', 'pipeline/../../x.json'):
            with self.assertRaises(SystemExit):
                config_file(path)

    def test_revision_change_and_cancellation(self):
        source = {'name': 'US5TEST', 'edtn': '1', 'updn': '2', 'isdt': '2026-09-01', 'cscale': '12000'}
        xml = '<EncProductCatalog><cell><name>US5TEST</name><status>Active</status><edtn>1</edtn><updn>3</updn><isdt>2026-09-01</isdt><cscale>12000</cscale></cell></EncProductCatalog>'
        changes, unavailable = compare_catalog([source], xml)
        self.assertEqual(changes[0]['fields'], {'updn': {'before': '2', 'after': '3'}})
        self.assertFalse(unavailable)
        self.assertEqual(compare_catalog([source], xml.replace('Active', 'Cancelled'))[1], ['US5TEST'])
        self.assertEqual(compare_catalog([source], xml.replace('<updn>3', '<updn>2')), ([], []))

    def test_zip_timestamps_are_not_data_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder)/f'{i}.zip' for i in range(3)]
            for i, path in enumerate(paths):
                with zipfile.ZipFile(path, 'w') as archive:
                    info = zipfile.ZipInfo('CELL.000', (2026, 9, 20+i, 0, 0, 0))
                    archive.writestr(info, b'chart' if i < 2 else b'changed chart')
            self.assertNotEqual(paths[0].read_bytes(), paths[1].read_bytes())
            self.assertEqual(payloads(paths[0]), payloads(paths[1]))
            self.assertNotEqual(payloads(paths[1]), payloads(paths[2]))


CELLS = ('US5AAAAA', 'US5AAAAB')
NOW = '2026-12-15T09:00:00+00:00'
BOUNDS = [-122.5, 47.5, -122.0, 48.0]


def catalog(updn=None, status=None, extra=(), drop=()):
    """A catalog of the selected cells, inside BOUNDS, plus `extra` (name, west, south)."""
    updn, status = updn or {}, status or {}
    def cell(name, west=-122.4, south=47.6):
        square = ''.join(f'<vertex><lat>{lat}</lat><long>{lon}</long></vertex>'
                         for lat, lon in ((south, west), (south + .1, west), (south + .1, west + .1)))
        return (f'<cell><name>{name}</name><status>{status.get(name, "Active")}</status><edtn>1</edtn>'
                f'<updn>{updn.get(name, 0)}</updn><isdt>2026-12-01</isdt><cscale>12000</cscale>'
                f'<cov><panel>{square}</panel></cov></cell>')
    cells = [cell(n) for n in CELLS if n not in drop] + [cell(*e) for e in extra]
    return ('<EncProductCatalog>' + ''.join(cells) + '</EncProductCatalog>').encode()


class Builds:
    """Stands in for build_candidate: an archive whose bytes follow the sources'
    revisions unless `same_bytes`, and a manifest like build.py's."""

    def __init__(self, folder, same_bytes=False, fail=False):
        self.folder, self.same_bytes, self.fail, self.calls = Path(folder), same_bytes, fail, []

    def __call__(self, config_path, xml):
        self.calls.append(xml)
        if self.fail:
            raise ValueError('tippecanoe exited 1')
        records = {c.findtext('name'): c for c in ET.fromstring(xml).findall('cell')}
        sources = [{key: records[name].findtext(key) for key in ('name', 'cscale', 'edtn', 'updn', 'isdt')}
                   for name in json.loads(Path(config_path).read_text())['cells']]
        stage = Path(tempfile.mkdtemp(dir=self.folder))
        body = b'PMTiles\x03' + (b'same' if self.same_bytes else json.dumps(sources).encode())
        (stage / ARCHIVE).write_bytes(body)
        sha = digest(stage / ARCHIVE)
        config = json.loads(Path(config_path).read_text())
        return stage, {'region': config['name'], 'label': 'Test', 'bounds': config['bounds'], 'built_at': f'build {len(self.calls)}',
                       'sources': sources, 'sha256': sha, 'bytes': len(body),
                       'pmtiles_url': f'./charts/{sha}.pmtiles', 'validation': {'features_checked': 3}}


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.store = self.folder / 'charts'
        self.releases = self.store / 'releases.json'
        self.config = self.folder / 'test.json'
        self.config.write_text(json.dumps({'name': 'test', 'bounds': BOUNDS, 'cells': list(CELLS)}))
        self.builds = Builds(self.folder)

    def run_release(self, xml, now=NOW, builds=None):
        return release(self.config, self.store, build=builds or self.builds, catalog=xml, now=now)

    def status(self):
        return json.loads((self.store / 'status.json').read_text())

    def manifest_bytes(self):
        return (self.store / 'manifest.json').read_bytes()

    def test_first_managed_release_retains_standalone_manifest(self):
        self.run_release(catalog())
        before = json.loads(self.manifest_bytes())
        self.releases.unlink()
        (self.store / 'status.json').unlink()
        self.assertEqual(self.run_release(catalog(updn={CELLS[0]: 1})), 'released')
        self.assertEqual(rollback(self.store), before)

    def test_unchanged_inputs_are_a_no_op(self):
        self.assertEqual(self.run_release(catalog()), 'released')
        before = self.manifest_bytes(), self.releases.read_bytes(), sorted(self.store.iterdir())
        self.assertEqual(self.run_release(catalog(), now='2026-12-16T09:00:00+00:00'), 'unchanged')
        self.assertEqual(len(self.builds.calls), 1)
        self.assertEqual(before, (self.manifest_bytes(), self.releases.read_bytes(),
                                  sorted(self.store.iterdir())))
        self.assertEqual(self.status()['last_successful_check'], '2026-12-16T09:00:00+00:00')

    def test_added_layers_release_without_a_noaa_change(self):
        def build(config_path, xml):
            stage, manifest = self.builds(config_path, xml)
            layers = json.loads(Path(config_path).read_text())['layers']
            return stage, {**manifest, 'counts': {layer: 0 for layer in layers}}
        def configure(layers):
            config = {'name': 'test', 'bounds': BOUNDS, 'cells': list(CELLS), 'layers': layers}
            self.config.write_text(json.dumps(config))
        configure(['DEPARE'])
        self.assertEqual(self.run_release(catalog(), builds=build), 'released')
        self.assertEqual(self.run_release(catalog(), builds=build), 'unchanged')
        configure(['DEPARE', 'TSSLPT'])
        self.assertEqual(self.run_release(catalog(), builds=build), 'released')
        self.assertTrue(self.status()['last_attempt']['selection_changed'])
        self.assertEqual(self.run_release(catalog(), builds=build), 'unchanged')

    def test_missed_runs_catch_up_in_one_build(self):
        self.run_release(catalog())
        # Two NOAA updates while no run happened: one build, from the newest.
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAA': 2})), 'released')
        self.assertEqual(len(self.builds.calls), 2)
        self.assertEqual(self.status()['source_revisions']['US5AAAAA']['updn'], '2')
        changed = self.status()['last_attempt']['changed_cells']
        self.assertEqual(changed, [{'cell': 'US5AAAAA', 'fields': {'updn': {'before': '0', 'after': '2'}}}])

    def test_an_incomplete_catalog_never_replaces_the_release(self):
        self.run_release(catalog())
        before = self.manifest_bytes()
        for broken in (catalog(updn={'US5AAAAA': 1})[:-40], b'<EncProductCatalog></EncProductCatalog>'):
            with self.subTest(broken=broken[-30:]):
                self.assertEqual(self.run_release(broken, now='2026-12-17T09:00:00+00:00'), 'incomplete catalog')
                self.assertEqual(self.manifest_bytes(), before)
                self.assertEqual(self.status()['last_successful_check'], NOW)
        self.assertEqual(len(self.builds.calls), 1)

    def test_a_catalog_that_lost_most_of_its_cells_is_incomplete(self):
        unrelated = [(f'US5ZZ{i:03d}', -120.0, 40.0) for i in range(20)]
        self.run_release(catalog(extra=unrelated))
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAA': 1}, extra=unrelated[:5])), 'incomplete catalog')
        self.assertEqual(len(self.builds.calls), 1)

    def test_a_failed_or_invalid_build_never_replaces_the_release(self):
        self.run_release(catalog())
        before, files = self.manifest_bytes(), sorted(p.name for p in self.store.iterdir())
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAA': 1}), builds=Builds(self.folder, fail=True)),
                         'build failed')
        # Built from another catalog than the one checked: not published either.
        def from_old_catalog(config_path, xml):
            return Builds(self.folder)(config_path, catalog())
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAA': 1}), builds=from_old_catalog), 'build failed')
        self.assertEqual(self.manifest_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.store.iterdir()), files)
        self.assertIn('not built from the checked catalog', self.status()['last_attempt']['detail'])

    def test_rollback_returns_to_the_prior_release_and_holds_its_sources(self):
        self.run_release(catalog())
        first = json.loads(self.manifest_bytes())
        self.run_release(catalog(updn={'US5AAAAA': 1}))
        second = json.loads(self.manifest_bytes())
        self.assertNotEqual(first['sha256'], second['sha256'])
        rollback(self.store, now='2026-12-15T10:00:00+00:00')
        installed = json.loads(self.manifest_bytes())
        self.assertEqual(installed['sha256'], first['sha256'])
        self.assertEqual(archive_file(self.store, installed).name, f"{first['sha256']}.pmtiles")
        self.assertEqual(self.status()['installed_release'], first['sha256'])
        # The sources rolled back from are not rebuilt; NOAA's next revision is.
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAA': 1})), 'held')
        self.assertEqual(len(self.builds.calls), 2)
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAA': 2})), 'released')
        kept = [m['sha256'] for m in json.loads(self.releases.read_text())]
        self.assertEqual(kept[1], first['sha256'])
        self.assertFalse((self.store / f"{second['sha256']}.pmtiles").exists())

    def test_manual_recheck_and_raster_preserve_the_published_baseline(self):
        from pipeline import check_updates, publication
        from pipeline.publish_charts import check_baseline
        self.run_release(catalog())
        before = publication.records(self.store)
        self.enterContext(patch.object(check_updates, 'STORE', self.store))
        self.enterContext(patch.object(publication, 'BASELINE', self.folder / 'plan.json'))

        def prepare(xml, outcome):
            result = check_updates.prepare_manual(self.store, release, config_path=self.config,
                                                  catalog=xml, build=self.builds)
            self.assertEqual(result, outcome)
            remote = Mock()
            remote.read.side_effect = [(record, None) for record in before]
            check_baseline(remote, self.store)

        prepare(catalog(), 'unchanged')
        check_updates.write(self.store / 'manifest.json', dict(before[0], raster={'date': 'new'}))
        prepare(catalog(), 'unchanged')
        self.assertEqual(publication.records(self.store)[0]['raster'], {'date': 'new'})
        check_updates.write(self.store / 'manifest.json', before[0])
        check_updates.write(self.releases, before[1])
        check_updates.write(self.store / 'status.json', before[2])
        updated = catalog(updn={'US5AAAAA': 1})
        prepare(updated, 'released')
        prepare(updated, 'unchanged')
        with patch('pipeline.check_updates.archive_file', side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):
                check_updates.prepare_manual(self.store, rollback)
        self.assertTrue(publication.failed_preparation(self.store))
        prepare(updated, 'unchanged')
        check_updates.prepare_manual(self.store, release, config_path=self.config, catalog=b'broken')
        self.assertFalse(publication.matches_plan(self.store, before))
        prepare(updated, 'unchanged')

    def test_bootstrap_retries_after_failure_and_raster_import(self):
        from pipeline import check_updates, publication
        from pipeline.publish_charts import check_baseline
        self.run_release(catalog())
        self.releases.unlink()
        (self.store / 'status.json').unlink()
        before = publication.records(self.store)
        self.enterContext(patch.object(check_updates, 'STORE', self.store))
        self.enterContext(patch.object(publication, 'BASELINE', self.folder / 'plan.json'))

        def prepare(xml):
            return check_updates.prepare_manual(self.store, release, config_path=self.config,
                                                catalog=xml, build=self.builds)

        self.assertEqual(prepare(b'broken'), 'incomplete catalog')
        self.assertFalse(publication.matches_plan(self.store, before))
        with self.assertRaisesRegex(ValueError, 'Retry'):
            check_baseline(Mock(), self.store)
        self.assertEqual(prepare(catalog()), 'unchanged')
        check_updates.write(self.store / 'manifest.json', dict(before[0], raster={'date': 'new'}))
        self.assertEqual(prepare(catalog()), 'unchanged')
        remote = Mock()
        remote.read.side_effect = [(record, None) for record in before]
        check_baseline(remote, self.store)

    def test_manual_rollback_matches_original_history_and_status(self):
        from pipeline import check_updates, publication
        from pipeline.publish_charts import check_baseline
        self.run_release(catalog())
        self.run_release(catalog(updn={'US5AAAAA': 1}))
        remote = Mock()
        remote.read.side_effect = [(record, None) for record in publication.records(self.store)]
        with patch.object(check_updates, 'STORE', self.store), \
             patch.object(publication, 'BASELINE', self.folder / 'plan.json'):
            check_updates.prepare_manual(self.store, rollback)
            check_baseline(remote, self.store)

    def test_two_releases_are_kept_and_the_oldest_archive_goes(self):
        shas = []
        for updn in range(3):
            self.run_release(catalog(updn={'US5AAAAA': updn}))
            shas.append(json.loads(self.manifest_bytes())['sha256'])
        kept = [m['sha256'] for m in json.loads(self.releases.read_text())]
        self.assertEqual(kept, [shas[2], shas[1]])
        self.assertFalse((self.store / f'{shas[0]}.pmtiles').exists())
        self.assertTrue((self.store / f'{shas[1]}.pmtiles').exists())

    def test_changed_source_cells_are_told_apart_from_archive_bytes(self):
        same = Builds(self.folder, same_bytes=True)
        self.run_release(catalog(), builds=same)
        self.assertEqual(self.run_release(catalog(updn={'US5AAAAB': 1}), builds=same), 'released')
        attempt = self.status()['last_attempt']
        self.assertEqual([c['cell'] for c in attempt['changed_cells']], ['US5AAAAB'])
        self.assertTrue(attempt['archive']['identical'])
        self.assertEqual(self.status()['source_revisions']['US5AAAAB']['updn'], '1')

    def test_withdrawn_cells_are_flagged_and_block_the_build(self):
        # The rest of the catalog, so one cell gone is a withdrawal and not a truncation.
        rest = [(f'US5ZZ{i:03d}', -120.0, 40.0) for i in range(20)]
        self.run_release(catalog(extra=rest))
        before = self.manifest_bytes()
        for xml in (catalog(status={'US5AAAAB': 'Cancelled'}, extra=rest), catalog(drop=('US5AAAAB',), extra=rest)):
            with self.subTest():
                self.assertEqual(self.run_release(xml), 'review: withdrawn cells')
                self.assertEqual(self.status()['last_attempt']['withdrawn'], ['US5AAAAB'])
        self.assertEqual(self.manifest_bytes(), before)
        self.assertEqual(len(self.builds.calls), 1)

    def test_newly_relevant_cells_are_flagged_once(self):
        outside = ('US5FARAWY', -100.0, 30.0)
        coastal = ('US3BIGONE', -122.4, 47.6)   # another usage band
        self.run_release(catalog(extra=[outside, coastal]))
        self.assertEqual(self.status()['last_attempt']['newly_relevant'], [])
        new = ('US5AAAAC', -122.3, 47.7)
        self.assertEqual(self.run_release(catalog(extra=[outside, coastal, new])), 'unchanged')
        self.assertEqual(self.status()['last_attempt']['newly_relevant'], ['US5AAAAC'])
        self.run_release(catalog(extra=[outside, coastal, new]))
        self.assertEqual(self.status()['last_attempt']['newly_relevant'], [])

    def test_adjacent_cells_migrate_from_legacy_status_and_do_not_trigger_builds(self):
        self.run_release(catalog())
        names = ['US5SEAN' + letter for letter in 'FGHIJ']
        status = self.status()
        status.pop('adjacent_unselected')
        status['relevant_unselected'] = names
        (self.store / 'status.json').write_text(json.dumps(status))
        touching = catalog(extra=[(name, -122.4, 48.0) for name in names])
        self.assertEqual(self.run_release(touching), 'unchanged')
        status = self.status()
        self.assertEqual(status['adjacent_unselected'], names)
        self.assertEqual(status['relevant_unselected'], [])
        self.assertEqual(status['last_attempt']['newly_adjacent'], names)
        self.assertEqual(status['last_attempt']['newly_relevant'], [])
        self.run_release(touching)
        self.assertEqual(self.status()['last_attempt']['newly_adjacent'], [])
        shifted = catalog(extra=[(name, -122.4, 47.99999) for name in names])
        self.assertEqual(self.run_release(shifted), 'unchanged')
        self.assertEqual(self.status()['last_attempt']['newly_relevant'], names)
        self.assertEqual(self.status()['adjacent_unselected'], [])
        self.assertEqual(len(self.builds.calls), 1)

    def test_catalog_geometry_distinguishes_contact_overlap_and_disjoint_panels(self):
        def panel(points, kind='E'):
            vertices = ''.join(f'<vertex><long>{x}</long><lat>{y}</lat></vertex>' for x, y in points)
            return f'<panel><type>{kind}</type>{vertices}</panel>'

        def entry(name, panels):
            return ET.fromstring(f'<cell><name>{name}</name><status>Active</status><cov>{panels}</cov></cell>')

        config = {'bounds': [0, 0, 1, 1], 'cells': ['US5BASE']}
        west = panel([(-2, 0), (-1, 0), (-1, 1)])
        east = panel([(2, 0), (3, 0), (2, 1)])
        corner = panel([(1, 1), (2, 1), (1, 2)])
        edge = panel([(0, 1), (1, 1), (0, 2)])
        crossing = panel([(0, .99999), (1, 1), (0, 2)])
        surround = panel([(-2, -2), (3, -2), (3, 3), (-2, 3)])
        hole = panel([(-1, -1), (2, -1), (2, 2), (-1, 2)], 'I')
        cells = [entry('US5CORNER', corner), entry('US5EDGE', edge),
                 entry('US5CROSS', edge + crossing), entry('US5SPLIT', west + east),
                 entry('US5HOLE', surround + hole), entry('US5BASE', crossing),
                 entry('US5DIAG', panel([(.9, 2), (2, .9), (2, 2)]))]
        self.assertEqual(classify_unselected(cells, config), (['US5CROSS'], ['US5CORNER', 'US5EDGE']))

    def test_status_says_what_is_installed(self):
        self.run_release(catalog())
        status = self.status()
        manifest = json.loads(self.manifest_bytes())
        self.assertEqual(status['installed_release'], manifest['sha256'])
        self.assertEqual(status['download_bytes'], manifest['bytes'])
        self.assertEqual(status['coverage'], {'region': 'test', 'bounds': BOUNDS, 'cells': 2})
        self.assertEqual(set(status['source_revisions']), set(CELLS))
        self.assertEqual(status['last_successful_check'], NOW)


    def test_unchanged_check_reconciles_standalone_install(self):
        self.run_release(catalog())
        self.releases.unlink()
        self.assertEqual(self.run_release(catalog()), 'unchanged')
        first = json.loads(self.manifest_bytes())
        self.assertEqual(json.loads(self.releases.read_text()), [first])
        from pipeline.build import install
        xml = catalog(updn={CELLS[0]: 1})
        stage, second = self.builds(self.config, xml)
        install(stage, second, self.store)
        self.assertEqual(self.run_release(xml), 'unchanged')
        self.assertEqual(json.loads(self.releases.read_text()), [second, first])

    def test_same_archive_preserves_revisions_and_survives_copy_failure(self):
        builds = Builds(self.folder, same_bytes=True)
        self.run_release(catalog(), builds=builds)
        original = json.loads(self.manifest_bytes())
        xml = catalog(updn={CELLS[0]: 1})
        def interrupt(source, target):
            target.write_bytes(b'partial')
            raise OSError('disk full')
        with patch('pipeline.build.shutil.copyfile', side_effect=interrupt):
            self.assertEqual(self.run_release(xml, builds=builds), 'build failed')
        archive_file(self.store, original)
        self.assertEqual(self.run_release(xml, builds=builds), 'released')
        self.assertEqual(rollback(self.store), original)
        self.assertEqual(self.run_release(xml, builds=builds), 'held')

    def test_rollback_rejects_stale_vector_and_uses_installed_raster(self):
        self.run_release(catalog())
        self.run_release(catalog(updn={CELLS[0]: 1}))
        current = json.loads(self.manifest_bytes())
        path = self.store / 'manifest.json'
        path.write_text(json.dumps(dict(current, sha256='a'*64)))
        with self.assertRaisesRegex(ValueError, 'Installed vector'):
            rollback(self.store)
        path.write_text(json.dumps(dict(current, schema_version=2, raster={'date': 'new'})))
        self.assertEqual(rollback(self.store)['raster'], {'date': 'new'})

    def test_rollback_across_regions_keeps_a_raster_imported_since(self):
        self.run_release(catalog())
        self.run_release(catalog(updn={CELLS[0]: 1}))
        path = self.store / 'manifest.json'
        history = json.loads((self.store / 'releases.json').read_text())
        current = dict(json.loads(path.read_text()), region='larger')
        history[0] = dict(history[0], region='larger')
        (self.store / 'releases.json').write_text(json.dumps(history))
        path.write_text(json.dumps(dict(current, schema_version=2, raster={'date': 'new'})))
        restored = rollback(self.store)
        self.assertEqual((restored['region'], restored['raster']), (history[1]['region'], {'date': 'new'}))

    def configure(self, name, cells):
        self.config.write_text(json.dumps({'name': name, 'bounds': BOUNDS, 'cells': list(cells)}))

    def test_a_coverage_change_can_drop_a_withdrawn_cell(self):
        self.run_release(catalog())
        xml = catalog(status={CELLS[1]: 'Cancelled'})
        self.assertEqual(self.run_release(xml), 'review: withdrawn cells')
        self.configure('smaller', CELLS[:1])
        self.assertEqual(self.run_release(xml), 'review: coverage mismatch')
        self.assertEqual(release(self.config, self.store, build=self.builds, catalog=xml, now=NOW,
                                 change_coverage=True), 'released')

    def test_rollback_to_a_smaller_region_holds_the_cells_they_share(self):
        self.configure('smaller', CELLS[:1])
        self.run_release(catalog())
        self.configure('larger', CELLS)
        xml = catalog(updn={CELLS[0]: 1})
        self.assertEqual(release(self.config, self.store, build=self.builds, catalog=xml, now=NOW,
                                 change_coverage=True), 'released')
        rollback(self.store)
        self.configure('smaller', CELLS[:1])
        self.assertEqual(self.run_release(xml), 'held')
        self.assertEqual(self.run_release(catalog(updn={CELLS[0]: 2})), 'released')

    def test_incomplete_revisions_and_expected_failures_are_recorded(self):
        from http.client import IncompleteRead
        for tag in ('edtn', 'updn', 'isdt', 'cscale'):
            xml = catalog().replace(f'<{tag}>'.encode(), f'<{tag}/><other>'.encode(), 1)
            xml = xml.replace(f'</{tag}>'.encode(), b'</other>', 1)
            self.assertEqual(self.run_release(xml), 'incomplete catalog')
        self.assertFalse(self.builds.calls)
        with patch('pipeline.check_updates.fetch_catalog', side_effect=IncompleteRead(b'')):
            self.assertEqual(self.run_release(None), 'incomplete catalog')
        for error in (zipfile.BadZipFile(), IncompleteRead(b''), FileNotFoundError('missing tool')):
            self.assertEqual(self.run_release(catalog(), builds=Mock(side_effect=error)), 'build failed')
            self.assertEqual(self.status()['last_attempt']['outcome'], 'build failed')


class ScheduledTests(unittest.TestCase):
    def setUp(self):
        from io import BytesIO
        from urllib.error import HTTPError

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / 'region.json'
        self.config.write_text(json.dumps({'name': 'test', 'bounds': BOUNDS, 'cells': list(CELLS)}))
        self.builds = Builds(self.root)
        stage, installed = self.builds(self.config, catalog())
        raster = bytearray(127)
        raster[:8] = b'PMTiles\x03'
        raster[99] = 2
        import struct
        struct.pack_into('<iiii', raster, 102, *[int(n*1e7) for n in BOUNDS])
        sha = hashlib.sha256(raster).hexdigest()
        self.raster = sha + '.pmtiles'
        installed.update(schema_version=2, raster=dict(
            sha256=sha, pmtiles_url='./charts/' + self.raster, bytes=len(raster), bounds=BOUNDS,
            minzoom=0, maxzoom=0, tile_size=256, tile_type='png', attribution='Test'))
        self.initial = installed['sha256']
        self.remote = {'manifest.json': json.dumps(installed).encode(), self.raster: bytes(raster),
                       self.initial + '.pmtiles': (stage / ARCHIVE).read_bytes()}
        self.sent = []

        def fetch(request, timeout):
            url = request.full_url
            name = url.split('/')[-1]
            if name not in self.remote:
                raise HTTPError(url, 404, 'missing', {}, None)
            response = BytesIO(self.remote[name])
            response.headers = {'X-Chart-Records': '1'} if getattr(self, 'worker', False) else {}
            return response

        def send(root, bucket, path, content_type, upload):
            self.sent.append(path.name)
            if upload:
                self.remote[path.name] = path.read_bytes()

        self.enterContext(patch('pipeline.scheduled.urlopen', side_effect=fetch))
        self.enterContext(patch('pipeline.scheduled.publish_file', side_effect=send))
        def audit(stage, candidate):
            name = candidate['sha256'] + '-coverage.'
            (stage / (name + 'json')).write_text(json.dumps({'archive_sha256': candidate['sha256']}))
            (stage / (name + 'geojson')).write_text(json.dumps({'type': 'FeatureCollection', 'features': []}))
            candidate['coverage_audit'] = True

        self.enterContext(patch('pipeline.check_updates.audit_candidate', side_effect=audit))
        self.enterContext(patch('pipeline.scheduled.publication_lock'))
        self.enterContext(patch('pipeline.build.build_candidate',
                                side_effect=lambda path, catalog: self.builds(path, catalog)))

    def run_job(self, xml, bootstrap=False, undo=False, change_coverage=False):
        from pipeline.scheduled import prepare, publish
        runner = Path(tempfile.mkdtemp(dir=self.root))
        self.sent.clear()
        with patch('pipeline.check_updates.fetch_catalog', return_value=xml):
            result, _ = prepare('https://example.test/charts', self.config, runner / 'web/public/charts',
                             bootstrap=bootstrap, undo=undo, change_coverage=change_coverage)
        if result in ('unchanged', 'released', 'held', 'rolled back'):
            publish(runner, bootstrap, upload=True)
        return result

    def test_fresh_runners_keep_raster_status_and_verified_rollback(self):
        extra = [('US5AAAAC', -122.3, 47.7)]
        self.assertEqual(self.run_job(catalog(extra=extra), bootstrap=True), 'unchanged')
        self.assertEqual(self.sent, ['releases.json', 'status.json'])
        self.assertEqual(self.run_job(catalog(extra=extra)), 'unchanged')
        self.assertEqual(self.sent, ['status.json'])
        status = json.loads(self.remote['status.json'])
        self.assertEqual(status['installed_release'], self.initial)
        self.assertEqual(status['last_attempt']['newly_relevant'], [])
        changed = catalog(updn={CELLS[0]: 1}, extra=extra)
        self.assertEqual(self.run_job(changed), 'released')
        self.assertEqual(self.sent[-3:], ['releases.json', 'status.json', 'manifest.json'])
        self.assertNotIn(self.raster, self.sent)
        sha = json.loads(self.remote['manifest.json'])['sha256']
        self.assertIn(sha + '-coverage.json', self.sent)
        self.assertIn(sha + '-coverage.geojson', self.sent)
        self.assertEqual(self.run_job(None, undo=True), 'rolled back')
        self.assertEqual(json.loads(self.remote['manifest.json'])['sha256'], self.initial)
        self.assertEqual(self.run_job(changed), 'held')
        self.assertEqual(self.sent, ['status.json'])

    def test_mismatch_or_missing_records_stop_publication(self):
        from urllib.error import HTTPError
        xml = catalog()
        with self.assertRaises(HTTPError):
            self.run_job(xml)
        with patch('pipeline.scheduled.urlopen', side_effect=TimeoutError), self.assertRaises(TimeoutError):
            self.run_job(xml, bootstrap=True)
        for field, value in [('name', 'other'), ('cells', list(CELLS[:1])), ('bounds', [0, 0, 1, 1])]:
            config = {'name': 'test', 'bounds': BOUNDS, 'cells': list(CELLS)}
            config[field] = value
            self.config.write_text(json.dumps(config))
            self.assertEqual(self.run_job(catalog(), bootstrap=True), 'review: coverage mismatch')
        self.assertFalse(self.sent)
        self.assertEqual(len(self.builds.calls), 1)

    def test_a_region_change_keeps_the_raster_and_can_be_rolled_back(self):
        original = json.loads(self.remote['manifest.json'])
        self.config.write_text(json.dumps({'name': 'larger', 'bounds': [-123, 47, -122, 49], 'cells': list(CELLS)}))
        self.assertEqual(self.run_job(catalog(), bootstrap=True), 'review: coverage mismatch')
        self.assertFalse(self.sent)
        self.assertEqual(self.run_job(catalog(), bootstrap=True, change_coverage=True), 'released')
        published = json.loads(self.remote['manifest.json'])
        self.assertEqual((published['region'], published['bounds']), ('larger', [-123, 47, -122, 49]))
        self.assertEqual(published['raster'], original['raster'])
        self.assertNotIn(self.raster, self.sent)
        self.assertEqual(self.sent[-1], 'manifest.json')
        self.assertEqual(self.run_job(catalog()), 'unchanged')
        self.assertEqual(self.run_job(None, undo=True), 'rolled back')
        self.assertEqual(json.loads(self.remote['manifest.json']), original)
        self.assertEqual(self.run_job(catalog()), 'review: coverage mismatch')

    def test_rollback_refuses_a_coverage_change(self):
        from pipeline.scheduled import main
        args = ['scheduled', '--url', 'https://example.test/charts', '--config', 'x', '--rollback', '--change-coverage']
        with patch('sys.argv', args), patch('sys.stderr') as stderr, self.assertRaises(SystemExit) as stop:
            main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn('--change-coverage', ''.join(c.args[0] for c in stderr.write.call_args_list))

    def test_corrupt_raster_or_prior_archive_stops_first_update(self):
        for name in [self.raster, self.initial + '.pmtiles']:
            original = self.remote[name]
            self.remote[name] = b'broken'
            changed = catalog(updn={CELLS[0]: 1})
            with self.assertRaises(ValueError):
                self.run_job(changed, bootstrap=True)
            self.assertFalse(self.sent)
            self.remote[name] = original

    def test_upload_requires_worker_support_and_unchanged_records(self):
        from pipeline import scheduled
        root = self.root
        store = root / 'web/public/charts'
        args = ['scheduled', '--url', 'https://chartiles-data.ivanstorck.workers.dev/charts',
                '--config', str(self.config), '--bootstrap']
        self.enterContext(patch.object(scheduled, 'ROOT', root))
        self.enterContext(patch.object(scheduled, 'STORE', store))
        self.enterContext(patch.object(scheduled, 'config_file', return_value=self.config))
        self.enterContext(patch('pipeline.check_updates.fetch_catalog', return_value=catalog()))
        self.enterContext(patch('sys.argv', args))
        scheduled.main()
        self.assertNotIn('status.json', self.remote)
        args.append('--publish-prepared')
        with self.assertRaisesRegex(ValueError, 'Deploy the Worker'):
            scheduled.main()
        self.worker = True
        original = self.remote['manifest.json']
        self.remote['manifest.json'] = json.dumps(dict(json.loads(original), label='changed')).encode()
        with self.assertRaisesRegex(ValueError, 'Published records changed'):
            scheduled.main()
        self.remote['manifest.json'] = original
        scheduled.main()
        self.assertIn('status.json', self.remote)

    def test_missing_tools_and_invalid_record_names_fail_before_publication(self):
        from pipeline.build import require_tools
        from pipeline.scheduled import record
        with patch('pipeline.build.shutil.which', return_value=None), self.assertRaises(FileNotFoundError):
            require_tools()
        with self.assertRaises(ValueError):
            record('https://example.test', '../private.json')

    def test_interrupted_download_can_retry_in_the_same_store(self):
        from pipeline.scheduled import fetch_archive
        manifest = json.loads(self.remote['manifest.json'])
        with patch('pipeline.scheduled.shutil.copyfileobj', side_effect=TimeoutError), self.assertRaises(TimeoutError):
            fetch_archive('https://example.test', self.root, manifest)
        self.assertFalse((self.root / (self.initial + '.pmtiles')).exists())
        self.assertTrue(fetch_archive('https://example.test', self.root, manifest).is_file())
