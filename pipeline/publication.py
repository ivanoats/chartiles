"""Coordinate chart publishers via conditional writes in the destination bucket."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import socket
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4


LOCK = 'locks/chart-publication'
HELD = 'Chart publication lock is held. Inspect locks/chart-publication before recovery.'


def bucket_name(value):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,61}[a-z0-9]', value):
        raise argparse.ArgumentTypeError(
            'Bucket must be 3–63 lowercase letters, digits or hyphens, with alphanumeric ends')
    return value


def error_code(error):
    match = re.search(r'An error occurred \(([^)]+)\)', error.stderr or '')
    return match[1] if match else None


BASELINE = Path(__file__).resolve().parents[1] / 'build/manual-baseline.json'


def records(charts):
    paths = [charts / name for name in ('manifest.json', 'releases.json', 'status.json')]
    return [json.loads(path.read_text()) if path.exists() else None for path in paths]


def vector_fields(manifest):
    return {k: v for k, v in manifest.items() if k not in ('raster', 'schema_version')}


def preparation_base(charts):
    manifest, history, status = records(charts)
    # A raster import changes the pointer before the managed check reconciles history.
    if manifest and history and vector_fields(manifest) == vector_fields(history[0]):
        manifest = history[0]
    before = [manifest, history, status]
    if BASELINE.is_file():
        plan = json.loads(BASELINE.read_text())
        if plan.get('after', plan.get('retry')) == before:
            return plan['before']
    return before


def failed_preparation(charts):
    return BASELINE.is_file() and json.loads(BASELINE.read_text()).get('retry') == records(charts)


def matches_plan(charts, before):
    if not BASELINE.is_file():
        return False
    return json.loads(BASELINE.read_text()) == dict(before=before, after=records(charts))


def require_conditional_writes():
    version = subprocess.check_output(['aws', '--version'], text=True)
    match = re.match(r'aws-cli/(\d+)\.(\d+)\.(\d+)\b', version)
    if not match or tuple(map(int, match.groups())) < (2, 22, 5):
        raise RuntimeError('Chart publication requires AWS CLI 2.22.5 or later')


class LockChanged(RuntimeError):
    pass


class Bucket:
    def __init__(self, bucket):
        account = os.environ['CLOUDFLARE_ACCOUNT_ID']
        if not re.fullmatch('[a-f0-9]{32}', account):
            raise ValueError('Invalid Cloudflare account ID')
        self.args = ['--endpoint-url', f'https://{account}.r2.cloudflarestorage.com',
                     '--region', 'auto', '--bucket', bucket_name(bucket), '--output', 'json',
                     '--no-cli-pager']
        self.env = dict(os.environ, AWS_ACCESS_KEY_ID=os.environ['R2_ACCESS_KEY_ID'],
                        AWS_SECRET_ACCESS_KEY=os.environ['R2_SECRET_ACCESS_KEY'],
                        AWS_RETRY_MODE='standard')
        self.env.pop('AWS_SESSION_TOKEN', None)

    def request(self, operation, key, *args, attempts='1'):
        try:
            result = subprocess.run(['aws', 's3api', operation, *self.args, '--key', key, *args],
                                    env=dict(self.env, AWS_MAX_ATTEMPTS=attempts),
                                    capture_output=True, text=True, check=True)
        except subprocess.CalledProcessError as error:
            if operation == 'get-object' and error_code(error) == 'NoSuchKey':
                return None
            if error_code(error) in ('412', 'PreconditionFailed'):
                raise LockChanged('Chart publication lock changed ownership') from error
            raise RuntimeError((error.stderr or '').strip() or 'R2 request failed') from error
        etag = json.loads(result.stdout)['ETag']
        if not isinstance(etag, str) or not re.fullmatch(r'"[a-fA-F0-9-]+"', etag):
            raise ValueError('Missing or invalid R2 ETag')
        return etag

    def read(self, key):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'record'
            etag = self.request('get-object', key, str(path))
            if etag is None:
                return None, None
            if key == LOCK and not path.stat().st_size:  # Pre-upgrade publisher
                raise RuntimeError(HELD)
            record = json.loads(path.read_text())
            if not record:
                raise ValueError(f'Empty R2 record at {key}')
            return record, etag

    def write_lock(self, record, etag=None, *, releasing=False):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'lock'
            path.write_text(json.dumps(record))
            condition = ('--if-match', etag) if etag else ('--if-none-match', '*')
            return self.request('put-object', LOCK, '--body', str(path), *condition,
                                attempts='3' if releasing else '1')


@contextmanager
def publication_lock(bucket):
    require_conditional_writes()
    remote = Bucket(bucket)
    prior, etag = remote.read(LOCK)
    if prior is not None and prior.get('state') != 'released':
        raise RuntimeError(HELD)
    owner = dict(state='held', id=uuid4().hex, host=socket.gethostname(), pid=os.getpid(),
                 run=os.getenv('GITHUB_RUN_ID'), acquired=datetime.now(timezone.utc).isoformat())
    # A fresh ID prevents ETag reuse even on the same host and in the same process.
    try:
        token = remote.write_lock(owner, etag)
    except LockChanged as error:
        raise RuntimeError(HELD) from error
    try:
        yield remote
    finally:
        # R2 documents If-Match on PutObject. Never unconditionally delete a successor.
        marker = dict(state='released', id=owner['id'])
        try:
            remote.write_lock(marker, token, releasing=True)
        except LockChanged:
            # A retry after a lost successful response uses the old ETag.
            observed, _ = remote.read(LOCK)
            if observed != marker:
                raise
