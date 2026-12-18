"""Validate and upload the current chart bundle to R2; dry-run by default."""

import argparse
from contextlib import nullcontext
import os
import json
from pathlib import Path
import re
import shlex
import subprocess


try:
    from .publication import bucket_name, publication_lock
    from . import publication
    from .chart_manifest import archive_file, coverage_files, revisions, validate_version
except ImportError:
    from publication import bucket_name, publication_lock
    import publication
    from chart_manifest import archive_file, coverage_files, revisions, validate_version

JSON = 'application/json'
GEOJSON = 'application/geo+json'
BINARY = 'application/octet-stream'


def check_baseline(remote, charts):
    """Reject a manual upload based on a different release, even with identical tiles."""
    if publication.failed_preparation(charts):
        raise ValueError('Retry the failed managed check before uploading.')
    current, _ = remote.read('charts/manifest.json')
    history, _ = remote.read('charts/releases.json')
    status, _ = remote.read('charts/status.json')
    if current is None:
        if history is not None or status is not None:
            raise ValueError('Remote release records have no manifest')
        return
    validate_version(current)
    if history is not None or status is not None:
        if not history or not status:
            raise ValueError('Incomplete remote release records')
        validate_records(current, history, status)
    if not matches_destination(charts, current, history, status):
        raise ValueError('Published records changed. Refresh the local history before uploading.')


def matches_destination(charts, current, history, status):
    local, releases, local_status = publication.records(charts)
    if history is None and current in (releases or [local])[:2]:
        return True
    if [current, history, status] == [local, releases, local_status]:
        return True
    if not releases or not publication.matches_plan(charts, [current, history, status]):
        return False
    # A raster import can update the descriptor on a retained vector release.
    vector = publication.vector_fields(current)
    return any(publication.vector_fields(item) == vector for item in releases[:2])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bucket', type=bucket_name, default='chartiles-charts')
    parser.add_argument('--upload', action='store_true', help='Write to remote R2')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    with publication_lock(args.bucket) if args.upload else nullcontext() as remote:
        files = validated_files(root)
        if args.upload:
            check_baseline(remote, root / 'web/public/charts')
        for path, content_type in files:
            publish_file(root, args.bucket, path, content_type, args.upload)
        if args.upload:
            publication.BASELINE.unlink(missing_ok=True)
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
