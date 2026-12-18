import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from pipeline import check_updates, publication
from pipeline.publication import LockChanged, publication_lock
from pipeline.publish_charts import check_baseline, main


def failure(code):
    return subprocess.CalledProcessError(1, 'aws', stderr=f'An error occurred ({code})')


class LockTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict('os.environ', CLOUDFLARE_ACCOUNT_ID='a'*32,
                                     R2_ACCESS_KEY_ID='test', R2_SECRET_ACCESS_KEY='test',
                                     GITHUB_RUN_ID='123'))
        self.version = self.enterContext(patch('pipeline.publication.subprocess.check_output',
                                               return_value='aws-cli/2.22.5 Python/3'))
        self.run = self.enterContext(patch('pipeline.publication.subprocess.run'))
        self.writes = []
        self.existing = None

    def aws(self, command, env, **kwargs):
        if command[2] == 'get-object':
            if self.existing is None:
                raise failure('NoSuchKey')
            Path(command[-1]).write_text(self.existing)
            return Mock(stdout='{"ETag":"\\"abc\\""}')
        self.assertEqual(command[2], 'put-object')
        body = Path(command[command.index('--body') + 1])
        self.writes.append((json.loads(body.read_text()), command[-2:], env['AWS_MAX_ATTEMPTS']))
        return Mock(stdout='{"ETag":"\\"def\\""}')

    def test_release_on_failure_uses_own_etag_and_bounded_retries(self):
        self.run.side_effect = self.aws
        with self.assertRaises(TimeoutError), publication_lock('charts'):
            raise TimeoutError()
        (owner, condition, attempts), release = self.writes
        self.assertEqual((condition, attempts), (['--if-none-match', '*'], '1'))
        self.assertEqual(owner['run'], '123')
        for key in ('host', 'pid', 'acquired', 'id'):
            self.assertTrue(owner[key])
        self.assertEqual(release, ({'state': 'released', 'id': owner['id']}, ['--if-match', '"def"'], '3'))
        self.existing = json.dumps(release[0])
        with publication_lock('charts'):
            pass
        self.assertEqual(self.writes[2][1], ['--if-match', '"abc"'])
        self.assertNotEqual(self.writes[2][0]['id'], owner['id'])

    def test_unsupported_cli_fails_before_bucket_access(self):
        for self.version.return_value in ('aws-cli/2.22.4', 'aws-cli/1.40.0', 'unknown'):
            with self.assertRaisesRegex(RuntimeError, 'AWS CLI'), publication_lock('charts'):
                self.fail()
        self.run.assert_not_called()

    def test_stale_owner_cannot_clear_replacement(self):
        self.run.side_effect = [failure('NoSuchKey'), Mock(stdout='{"ETag":"\\"abc\\""}'),
                                failure('PreconditionFailed'), failure('NoSuchKey')]
        with self.assertRaises(LockChanged), publication_lock('charts'):
            pass
        self.assertEqual(self.run.call_count, 4)
        self.assertEqual(self.run.call_args_list[2].args[0][-2:], ['--if-match', '"abc"'])

    def test_release_recovers_only_our_marker_after_lost_response(self):
        for same_owner in (True, False):
            def retry(command, env, **kwargs):
                result = self.aws(command, env, **kwargs)
                if command[-2] == '--if-match':
                    marker = dict(self.writes[-1][0])
                    if not same_owner:
                        marker['id'] = 'other'
                    self.existing = json.dumps(marker)
                    raise failure('412')
                return result

            self.existing = None
            self.run.side_effect = retry
            if same_owner:
                with publication_lock('charts'):
                    pass
            else:
                with self.assertRaises(LockChanged), publication_lock('charts'):
                    pass

    def test_busy_and_legacy_locks_are_never_overwritten(self):
        self.run.side_effect = self.aws
        for self.existing in ('', '{"state":"held"}'):
            with self.assertRaisesRegex(RuntimeError, 'lock is held'), publication_lock('charts'):
                self.fail()
        self.assertFalse(self.writes)

    def test_contention_and_setup_errors(self):
        for code, message in [('412', 'lock is held'), ('PreconditionFailed', 'lock is held'),
                              ('AccessDenied', 'AccessDenied')]:
            self.run.reset_mock()
            self.run.side_effect = [failure('NoSuchKey'), failure(code)]
            with self.assertRaisesRegex(RuntimeError, message), publication_lock('charts'):
                self.fail()
            self.assertEqual(self.run.call_count, 2)


class ManualTests(unittest.TestCase):
    def setUp(self):
        self.charts = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(publication, 'BASELINE', self.charts / 'plan.json'))
        self.enterContext(patch.object(check_updates, 'STORE', self.charts))
        self.current = {'sha256': 'a'*64, 'revision': 2}
        self.previous = dict(self.current, revision=1)
        self.history = [self.current, self.previous]
        self.status = dict(installed_release='a'*64, previous_release='a'*64)
        for name, value in zip(('manifest', 'releases', 'status'),
                               (self.current, self.history, self.status)):
            (self.charts / f'{name}.json').write_text(json.dumps(value))

    def check(self, *records):
        remote = Mock()
        remote.read.side_effect = [(record, None) for record in records]
        check_baseline(remote, self.charts)

    def test_first_upload_predecessor_and_exact_repeat(self):
        self.check(None, None, None)
        self.check(self.previous, None, None)
        with self.assertRaises(ValueError):
            self.check(self.previous, [self.previous], dict(installed_release='a'*64))
        self.check(self.current, self.history, self.status)

    def test_replacement_checks_full_preparation_snapshot(self):
        after = publication.records(self.charts)
        history = [self.previous, dict(self.previous, revision=0)]
        status = dict(self.status, last_attempt={'outcome': 'unchanged'})

        def install(records, store=self.charts):
            for name, value in zip(('manifest', 'releases', 'status'), records):
                check_updates.write(store / f'{name}.json', value)
            return 'released'

        install([self.previous, history, status])
        check_updates.prepare_manual(self.charts, install, records=after)
        self.check(self.previous, history, status)
        for changed in (dict(status, held_revisions={'cell': 1}),
                        dict(status, last_attempt={'outcome': 'held'})):
            with self.assertRaises(ValueError):
                self.check(self.previous, history, changed)
        with self.assertRaises(ValueError):
            self.check(self.previous, [self.previous, self.current], status)
        install([self.current, self.history, dict(self.status, changed=True)])
        with self.assertRaises(ValueError):
            self.check(self.previous, history, status)

    def test_rejects_partial_stale_and_divergent_records(self):
        for records in [(None, self.history, None), (self.previous, [self.previous], None),
                        (dict(self.previous, revision=3), None, None),
                        (self.current, self.history, dict(self.status, held_revisions={}))]:
            with self.assertRaises(ValueError):
                self.check(*records)

    def test_standalone_cannot_replace_existing_release(self):
        (self.charts / 'releases.json').unlink()
        (self.charts / 'status.json').unlink()
        self.check(None, None, None)
        with self.assertRaises(ValueError):
            self.check(self.previous, None, None)

    def test_manual_check_runs_under_lock_before_any_upload(self):
        with patch('sys.argv', ['publish_charts.py', '--upload', '--bucket', 'custom']), \
             patch('pipeline.publish_charts.publication_lock') as lock, \
             patch('pipeline.publish_charts.validated_files', return_value=[('file', 'type')]), \
             patch('pipeline.publish_charts.publish_file') as publish:
            remote = lock.return_value.__enter__.return_value
            remote.read.side_effect = [(self.current, None), (self.history, None), (None, None)]
            with self.assertRaises(ValueError):
                main()
            lock.assert_called_once_with('custom')
            lock.return_value.__exit__.assert_called_once()
            publish.assert_not_called()
