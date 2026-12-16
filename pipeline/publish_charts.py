"""Validate and upload the current chart bundle to R2; dry-run by default."""

import argparse
from contextlib import contextmanager, nullcontext
import os
import json
from pathlib import Path
import re
import shlex
import subprocess


try:
    from .chart_manifest import archive_file, coverage_files, revisions, validate_version
except ImportError:
    from chart_manifest import archive_file, coverage_files, revisions, validate_version

JSON = 'application/json'
GEOJSON = 'application/geo+json'
BINARY = 'application/octet-stream'


def bucket_name(value):
    # A deliberately narrow name format prevents option prefixes and path injection.
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,61}[a-z0-9]', value):
        raise argparse.ArgumentTypeError(
            'Bucket must be 3–63 lowercase letters, digits or hyphens, with alphanumeric ends')
    return value


@contextmanager
def publication_lock(bucket):
    """One shared R2 lock for manual and scheduled writes. Never steal a live lock."""
    account = os.environ['CLOUDFLARE_ACCOUNT_ID']
    if not re.fullmatch('[a-f0-9]{32}', account):
        raise ValueError('Invalid Cloudflare account ID')
    env = dict(os.environ, AWS_ACCESS_KEY_ID=os.environ['R2_ACCESS_KEY_ID'],
               AWS_SECRET_ACCESS_KEY=os.environ['R2_SECRET_ACCESS_KEY'], AWS_MAX_ATTEMPTS='1')
    env.pop('AWS_SESSION_TOKEN', None)
    args = ['--endpoint-url', f'https://{account}.r2.cloudflarestorage.com', '--region', 'auto',
            '--bucket', bucket_name(bucket), '--key', 'locks/chart-publication']
    subprocess.run(['aws', 's3api', 'put-object', *args, '--if-none-match', '*'], env=env, check=True)
    try:
        yield
    finally:
        subprocess.run(['aws', 's3api', 'delete-object', *args], env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bucket', type=bucket_name, default='chartiles-charts')
    parser.add_argument('--upload', action='store_true', help='Write to remote R2')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    files = validated_files(root)
    with publication_lock(args.bucket) if args.upload else nullcontext():
        for path, content_type in files:
            publish_file(root, args.bucket, path, content_type, args.upload)
    print('Upload complete.' if args.upload else 'Validated dry run. Use --upload to publish.')


def validate_records(manifest, history, status):
    if not history or history[0] != manifest or status['installed_release'] != manifest['sha256']:
        raise ValueError('Release records disagree with the manifest')
    if 'sources' in manifest and status.get('source_revisions') != revisions(manifest['sources']):
        raise ValueError('Status source revisions differ from the manifest')
    previous = history[1]['sha256'] if len(history) > 1 else None
    if status.get('previous_release') != previous:
        raise ValueError('Rollback records disagree')


def retained_files(charts, manifest):
    history_path, status_path = charts / 'releases.json', charts / 'status.json'
    if not history_path.exists() and not status_path.exists():
        return []
    if not history_path.is_file() or not status_path.is_file():
        raise ValueError('Managed history and status must be published together')
    history = json.loads(history_path.read_text())
    validate_records(manifest, history, json.loads(status_path.read_text()))
    seen = {manifest['sha256']}
    files = []
    for item in history[1:]:
        validate_version(item)
        path = archive_file(charts, item)
        if item['sha256'] not in seen:
            files.append((path, BINARY))
            seen.add(item['sha256'])
    return files + [(history_path, JSON), (status_path, JSON)]


def validated_files(root):
    charts = root / 'web/public/charts'
    manifest_path = charts / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    validate_version(manifest)
    digest = manifest['sha256']
    archive = archive_file(charts, manifest)
    files = [(archive, BINARY)]
    if manifest.get('raster'):
        files.append((archive_file(charts, manifest['raster'], raster=True), BINARY))
    coverage = coverage_files(charts, digest)
    if manifest.get('coverage_audit') and not coverage:
        raise ValueError('Missing managed coverage audit')
    for path in coverage:
        files.append((path, GEOJSON if path.suffix == '.geojson' else JSON))
    files.extend(retained_files(charts, manifest))
    # Publish the pointer only after all of its data has uploaded successfully.
    files.append((manifest_path, JSON))
    return files


def publish_file(root, bucket, path, content_type, upload):
    target = f'{bucket}/charts/{path.name}'
    local_file = path.relative_to(root).as_posix()
    filename = r'(?:manifest\.json|releases\.json|status\.json|[a-f0-9]{64}(?:\.pmtiles|-coverage\.(?:json|geojson)))'
    # Validate the complete arguments here, immediately before the CLI boundary.
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,61}[a-z0-9]/charts/' + filename, target):
        raise ValueError('Invalid upload target')
    if not re.fullmatch(r'web/public/charts/' + filename, local_file):
        raise ValueError('Invalid upload file')
    if content_type not in (JSON, GEOJSON, BINARY):
        raise ValueError('Invalid content type')
    cache = 'no-cache' if path.name in ('manifest.json', 'releases.json', 'status.json') else 'public, max-age=31536000, immutable'
    command = ['npx', '--yes', 'wrangler@4.142.0', 'r2', 'object', 'put',
               target, '--remote', '--file', local_file, '--content-type', content_type,
               '--cache-control', cache]
    print(shlex.join(command), flush=True)
    if upload:
        env = {key: value for key, value in os.environ.items() if key not in ('R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY')}
        subprocess.run(command, cwd=root, check=True, env=env)


if __name__ == '__main__':
    main()
