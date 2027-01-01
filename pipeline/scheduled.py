"""Run from the repository root with python3 -m pipeline.scheduled."""
import argparse
import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .chart_manifest import archive_file, digest, validate_version
from .check_updates import (CURRENT, MANIFEST, RELEASES, ROOT, STATUS, STORE,
                            config_file, load, release, rollback, write)
from .publish_charts import JSON, publication_lock, publish_file, validate_records, validated_files


CHARTS_URL = 'https://chartiles-data.ivanstorck.workers.dev/charts'
ROLLED_BACK = 'rolled back'


def chart_request(url):
    return Request(url, headers={'User-Agent': 'ChartTiles-prototype/0.1'})


def record(url, name, bootstrap=False, uploading=False):
    if not re.fullmatch(r'(?:manifest|releases|status)\.json|[a-f0-9]{64}-coverage\.(?:geo)?json', name):
        raise ValueError('Unexpected chart record name')
    try:
        with urlopen(chart_request(f'{url}/{name}'), timeout=60) as response:
            if name == MANIFEST and uploading and response.headers.get('X-Chart-Records') != '1':
                raise ValueError('Deploy the Worker with managed record support before uploading')
            value = json.load(response)
            if not value:
                raise ValueError(f'Empty record: {name}')
            return value
    except HTTPError as error:
        error.close()
        if bootstrap and name in (RELEASES, STATUS) and error.code == 404:
            return None
        raise


def records(url, bootstrap=False, uploading=False):
    """Only an explicit first run may start with a standalone manifest."""
    installed = record(url, MANIFEST, uploading=uploading)
    validate_version(installed)
    history = record(url, RELEASES, bootstrap)
    status = record(url, STATUS, bootstrap)
    if bootstrap:
        if history is not None or status is not None:
            raise ValueError('Bootstrap requires both managed records to be absent')
        history = [installed]
    else:
        validate_records(installed, history, status)
    return history, status or {}


def restore(url, store, bootstrap=False):
    history, status = records(url, bootstrap)
    store.mkdir(parents=True, exist_ok=True)
    write(store / MANIFEST, history[0])
    write(store / RELEASES, history)
    write(store / STATUS, status)
    return history, status


def fetch_archive(url, store, item, raster=False):
    sha = item['sha256']
    if not re.fullmatch('[a-f0-9]{64}', sha):
        raise ValueError('Invalid archive digest')
    path = store / f'{sha}.pmtiles'
    if not path.exists():
        with TemporaryDirectory(dir=store) as folder:
            temporary = Path(folder) / path.name
            with urlopen(chart_request(f'{url}/{path.name}'), timeout=180) as response, temporary.open('wb') as output:
                shutil.copyfileobj(response, output)
            archive_file(temporary.parent, item, raster=raster)
            temporary.replace(path)
    else:
        archive_file(store, item, raster=raster)
    return path


def prepare(url, config, store, bootstrap=False, undo=False, change_coverage=False):
    history, status = restore(url, store, bootstrap)
    if undo:
        if len(history) < 2:
            raise ValueError('No prior release')
        previous = fetch_archive(url, store, history[1])
        if history[1].get('coverage_audit'):
            sha = digest(previous)
            for suffix in ('json', 'geojson'):
                name = f'{sha}-coverage.{suffix}'
                write(store / name, record(url, name))
        rollback(store)
        outcome = ROLLED_BACK
    else:
        outcome = release(config, store, change_coverage=change_coverage)
    print(json.dumps(load(store / STATUS)['last_attempt'], indent=2))
    if outcome in ('released', ROLLED_BACK):
        # Keep a usable rollback target in the artifact, even on the first update.
        fetch_archive(url, store, history[0])
        raster = load(store / MANIFEST).get('raster')
        if raster:
            fetch_archive(url, store, raster, raster=True)
    return outcome, [history, status]


def publish(root, bootstrap=False, upload=False):
    store = root / 'web/public/charts'
    outcome = load(store / STATUS)['last_attempt']['outcome']
    if outcome in ('released', ROLLED_BACK):
        files = validated_files(root)
        # The raster is already immutable in this bucket. Validate it locally
        # but don't transfer it back to R2 with every vector revision.
        current = load(store / MANIFEST)['sha256'] + '.pmtiles'
        files = [(p, t) for p, t in files if p.suffix != '.pmtiles' or p.name == current]
    elif outcome in ('unchanged', 'held'):
        files = [(store / STATUS, JSON)]
        if bootstrap:
            files.insert(0, (store / RELEASES, JSON))
    else:
        raise ValueError(f'Cannot publish: {outcome}')
    for path, content_type in files:
        publish_file(root, 'chartiles-charts', path, content_type, upload)


def fingerprints():
    return {name: digest(STORE / name) for name in (MANIFEST, RELEASES, STATUS)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--bootstrap', action='store_true')
    parser.add_argument('--publish-prepared', action='store_true')
    parser.add_argument('--rollback', action='store_true')
    parser.add_argument('--change-coverage', action='store_true',
                        help='Replace the published region with the configured one')
    args = parser.parse_args()
    if args.rollback and args.change_coverage:
        parser.error('--change-coverage cannot be combined with --rollback')
    if args.url.rstrip('/') != CHARTS_URL:
        raise ValueError('Check the source URL against the chartiles-charts bucket')
    url = CHARTS_URL
    baseline = ROOT / 'build/scheduled-baseline.json'
    if args.publish_prepared:
        plan = load(baseline)
        if not plan or plan['url'] != url or plan['bootstrap'] != args.bootstrap or plan['rollback'] != args.rollback:
            raise ValueError('Prepare a matching dry run before publishing')
        with publication_lock('chartiles-charts'):
            if list(records(url, args.bootstrap, uploading=True)) != plan['before']:
                raise ValueError('Published records changed during this run')
            if fingerprints() != plan['after']:
                raise ValueError('Prepared records changed after validation')
            publish(ROOT, bootstrap=args.bootstrap, upload=True)
        return
    baseline.unlink(missing_ok=True)
    outcome, before = prepare(url, config_file(args.config), STORE, bootstrap=args.bootstrap, undo=args.rollback,
                              change_coverage=args.change_coverage)
    if outcome not in CURRENT and outcome != ROLLED_BACK:
        raise SystemExit(1)
    publish(ROOT, bootstrap=args.bootstrap)
    baseline.parent.mkdir(exist_ok=True)
    write(baseline, {'url': url, 'bootstrap': args.bootstrap, 'rollback': args.rollback,
                     'before': before, 'after': fingerprints()})


if __name__ == '__main__':
    main()
