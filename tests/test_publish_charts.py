import argparse
from contextlib import redirect_stderr
import io
import unittest
from unittest.mock import patch
from pipeline.publish_charts import bucket_name, main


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
             patch('pipeline.publish_charts.subprocess.run') as run, \
             redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
            main()
        self.assertEqual(failure.exception.code, 2)
        run.assert_not_called()

    def test_direct_publish_rejects_unsafe_arguments(self):
        from pathlib import Path
        from pipeline.publish_charts import publish_file
        root = Path('/workspace')
        with patch('pipeline.publish_charts.subprocess.run') as run:
            for bucket, filename in [('--help', 'manifest.json'), ('valid-bucket', '--config'), ('valid-bucket', '../secret')]:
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
            (charts / 'manifest.json').write_text(json.dumps(manifest))
            (charts / 'releases.json').write_text(json.dumps([manifest]))
            (charts / 'status.json').write_text(json.dumps({'installed_release': sha}))
            names = [path.name for path, _ in validated_files(root)]
        self.assertEqual(names, [f'{sha}.pmtiles', 'releases.json', 'status.json', 'manifest.json'])
        with patch('pipeline.publish_charts.subprocess.run') as run:
            from pipeline.publish_charts import publish_file
            publish_file(root, 'chartiles-charts', root / 'web/public/charts/status.json', 'application/json', True)
        self.assertIn('no-cache', run.call_args[0][0])
