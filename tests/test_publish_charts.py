import argparse
from contextlib import redirect_stderr
import io
import unittest
from unittest.mock import patch
from pipeline.publish_charts import bucket_name, main

RUN = 'pipeline.publish_charts.subprocess.run'
MANIFEST = 'manifest.json'


class PublishingArgumentsTests(unittest.TestCase):
    def test_accepts_plain_bucket_names(self):
        for name in ('chartiles-charts', 'abc', 'a'*63, '123'):
            self.assertEqual(bucket_name(name), name)

    def test_rejects_options_paths_whitespace_and_shell_tokens(self):
        for name in ('--help', '-x', 'bucket/key', '../bucket', 'a b', 'a\nb',
                     '$(id)', 'a;id', 'ABC', 'ab', 'a'*64, 'abc-', 'abc\n'):
            with self.subTest(name=name), self.assertRaises(argparse.ArgumentTypeError):
                bucket_name(name)

    def test_invalid_upload_target_never_launches_subprocess(self):
        with patch('sys.argv', ['publish_charts.py', '--upload', '--bucket=--help']), \
             patch(RUN) as run, \
             redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
            main()
        self.assertEqual(failure.exception.code, 2)
        run.assert_not_called()

    def test_direct_publish_rejects_unsafe_arguments(self):
        from pathlib import Path
        from pipeline.publish_charts import publish_file
        root = Path('/workspace')
        with patch(RUN) as run:
            for bucket, filename in [('--help', MANIFEST), ('valid-bucket', '--config'), ('valid-bucket', '../secret')]:
                with self.subTest(bucket=bucket, filename=filename), self.assertRaises(ValueError):
                    publish_file(root, bucket, root/'web/public/charts'/filename, 'application/json', True)
            run.assert_not_called()

    def test_release_records_upload_before_the_manifest(self):
        import json
        import tempfile
        from pathlib import Path
        from pipeline.chart_manifest import digest
        from pipeline.publish_charts import validated_files
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            charts = root / 'web/public/charts'
            charts.mkdir(parents=True)
            archive = charts / 'chart.tmp'
            archive.write_bytes(b'PMTiles\x03 test')
            sha = digest(archive)
            archive.rename(charts / f'{sha}.pmtiles')
            manifest = {'sha256': sha, 'bytes': 13, 'pmtiles_url': f'./charts/{sha}.pmtiles'}
            (charts / MANIFEST).write_text(json.dumps(manifest))
            (charts / 'releases.json').write_text(json.dumps([manifest]))
            (charts / 'status.json').write_text(json.dumps({'installed_release': sha}))
            names = [path.name for path, _ in validated_files(root)]
        self.assertEqual(names, [f'{sha}.pmtiles', 'releases.json', 'status.json', MANIFEST])
        with patch(RUN) as run:
            from pipeline.publish_charts import publish_file
            publish_file(root, 'chartiles-charts', root / 'web/public/charts/status.json', 'application/json', True)
        self.assertIn('no-cache', run.call_args[0][0])

    def test_shared_lock_excludes_competing_writer_and_releases_on_failure(self):
        import subprocess
        from pipeline.publish_charts import publication_lock
        env = {'CLOUDFLARE_ACCOUNT_ID': 'a'*32, 'R2_ACCESS_KEY_ID': 'test', 'R2_SECRET_ACCESS_KEY': 'test'}
        with patch.dict('os.environ', env), patch(RUN) as run:
            with self.assertRaises(TimeoutError), publication_lock('chartiles-charts'):
                raise TimeoutError()
            self.assertEqual(run.call_args_list[0].args[0][-2:], ['--if-none-match', '*'])
            self.assertIn('delete-object', run.call_args.args[0])
            run.reset_mock()
            run.side_effect = subprocess.CalledProcessError(1, 'aws')
            with self.assertRaises(subprocess.CalledProcessError), publication_lock('chartiles-charts'):
                self.fail('Competing writer acquired lock')
            run.assert_called_once()

    def test_retained_archives_and_consistent_records_are_required(self):
        import json
        import tempfile
        from pathlib import Path
        from pipeline.chart_manifest import digest
        from pipeline.publish_charts import validated_files
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            charts = root / 'web/public/charts'
            charts.mkdir(parents=True)
            history = []
            for data in (b'new', b'old'):
                path = charts / 'tmp'
                path.write_bytes(data)
                sha = digest(path)
                path.rename(charts / (sha + '.pmtiles'))
                history.append({'sha256': sha, 'bytes': len(data), 'pmtiles_url': f'./charts/{sha}.pmtiles'})
            current, prior = history
            (charts / MANIFEST).write_text(json.dumps(current))
            records = charts / 'releases.json'
            records.write_text(json.dumps(history))
            with self.assertRaises(ValueError):
                validated_files(root)
            status = charts / 'status.json'
            status.write_text(json.dumps({'installed_release': prior['sha256']}))
            with self.assertRaises(ValueError):
                validated_files(root)
            for previous in (prior, current):
                records.write_text(json.dumps([current, previous]))
                status.write_text(json.dumps({'installed_release': current['sha256'],
                                              'previous_release': previous['sha256']}))
                names = [path.name for path, _ in validated_files(root)]
                self.assertEqual(names[:-3], list(dict.fromkeys(
                    m['sha256'] + '.pmtiles' for m in [current, previous])))
