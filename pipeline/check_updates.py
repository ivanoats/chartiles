"""Compare NOAA catalog revisions with a retained build, and run verified chart releases.

    check_updates.py build/puget-sound-ID [--verify-downloads]   compare one retained build
    check_updates.py --release pipeline/puget-sound-bands.json         one scheduled release run
    check_updates.py --rollback                                  return to the prior release
    check_updates.py --status                                    what is installed, and when it was checked
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
try:
    from . import publication
    from .build import ARCHIVE, CATALOG, MANIFEST, ROOT, config_file, download, digest
    from .chart_manifest import REVISION_FIELDS, archive_file, coverage_files, revisions, validate_version
except ImportError:
    import publication
    from build import ARCHIVE, CATALOG, MANIFEST, ROOT, config_file, download, digest
    from chart_manifest import REVISION_FIELDS, archive_file, coverage_files, revisions, validate_version

STORE = ROOT / 'web/public/charts'
RELEASES = 'releases.json'
STATUS = 'status.json'
# Releases retained: the installed one and the one a rollback returns to.
KEEP = 2
# A catalog listing fewer than this share of the last complete one's cells is truncated.
SHRINK = 0.9
# Outcomes after which the installed release is the one the catalog calls current.
CURRENT = ('unchanged', 'released', 'held')


class IncompleteCatalog(ValueError):
    """The catalog cannot be trusted to say what changed."""


def compare_catalog(sources, xml):
    records = {c.findtext('name'): c for c in ET.fromstring(xml).findall('cell')}
    changed, unavailable = [], []
    for old in sources:
        cell = records.get(old['name'])
        if cell is None or cell.findtext('status') != 'Active':
            unavailable.append(old['name'])
            continue
        differences = {key: {'before': old.get(key), 'after': cell.findtext(key)}
                       for key in REVISION_FIELDS if old.get(key) != cell.findtext(key)}
        if differences:
            changed.append({'cell': old['name'], 'fields': differences})
    return changed, unavailable


def payloads(path):
    # Ignore ZIP packaging metadata. Retain member paths and hashes of actual bytes.
    with zipfile.ZipFile(path) as z:
        return {item.filename: hashlib.sha256(z.read(item)).hexdigest()
                for item in z.infolist() if not item.is_dir()}


def check(snapshot, verify_downloads=False):
    manifest = json.loads((snapshot / MANIFEST).read_text())
    output = Path(tempfile.mkdtemp(prefix='update-check-', dir=snapshot.parent))
    catalog = output / 'catalog.xml'
    download(CATALOG, catalog)
    changes, unavailable = compare_catalog(manifest['sources'], catalog.read_bytes())
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'region': manifest['region'],
              'baseline_archive_sha256': manifest['sha256'], 'baseline_build': manifest['built_at'],
              'current_catalog_sha256': digest(catalog), 'cells_checked': len(manifest['sources']),
              'catalog_changes': changes, 'unavailable_cells': unavailable,
              'full_archive_bytes': manifest['bytes'], 'download_verification': None,
              'pmtiles_delta_bytes': None,
              'limitation': 'Source changes are not PMTiles deltas. Archive delta size requires a second build with identical settings.'}
    if verify_downloads:
        if unavailable:
            raise ValueError('Review unavailable or cancelled cells before downloading')
        def compare(source):
            name = source['name']
            previous = snapshot / f'{name}.zip'
            if digest(previous) != source['sha256']:
                raise ValueError(f'Baseline ZIP does not match recorded hash: {name}')
            current = output / f'{name}.zip'
            download(f'https://www.charts.noaa.gov/ENCs/{name}.zip', current)
            before, after = payloads(previous), payloads(current)
            changed_members = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
            return {'cell': name, 'bytes': current.stat().st_size,
                    'zip_changed': digest(current) != source['sha256'], 'changed_members': changed_members}
        with ThreadPoolExecutor(max_workers=4) as pool:
            comparisons = list(pool.map(compare, manifest['sources']))
        report['download_verification'] = {
            'downloaded_bytes': sum(c['bytes'] for c in comparisons),
            'changed_zip_count': sum(c['zip_changed'] for c in comparisons),
            'changed_payload_cells': [c for c in comparisons if c['changed_members']],
            'comparisons': comparisons}
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Report: {output / "report.json"}')
    print(json.dumps({k: v for k, v in report.items() if k != 'download_verification'}, indent=2))
    if report['download_verification']:
        print(json.dumps({k: v for k, v in report['download_verification'].items() if k != 'comparisons'}, indent=2))


# -- Verified releases ----------------------------------------------------------
#
# Each run compares the catalog with the installed release, not with the last
# run, so any number of missed runs is one comparison. A candidate is built in
# its own workspace and validated before anything in the store changes; the
# archive is copied first and the manifest switched last.

def catalog_cells(xml, previous_count=0):
    try:
        cells = ET.fromstring(xml).findall('cell')
    except ET.ParseError as error:
        raise IncompleteCatalog(f'Catalog does not parse: {error}') from error
    if not cells or len(cells) < SHRINK * previous_count:
        raise IncompleteCatalog(f'Catalog lists {len(cells)} cells; the last complete one listed {previous_count}')
    return cells


def catalog_footprint(cell):
    """Assemble the catalog exterior panels, excluding interior rings."""
    from shapely import Polygon, make_valid, union_all

    exterior, interior = [], []
    for panel in cell.iter('panel'):
        points = [(float(v.findtext('long')), float(v.findtext('lat'))) for v in panel.iter('vertex')]
        if len(points) < 3:
            continue
        polygon = Polygon(points)
        if not polygon.is_valid:
            polygon = make_valid(polygon)
        rings = interior if panel.findtext('type') == 'I' else exterior
        rings.append(polygon)
    return union_all(exterior).difference(union_all(interior))


def classify_unselected(cells, config):
    """Separate positive-area overlap from shared edges and corners."""
    from shapely import box

    selected = set(config['cells'])
    bands = {name[2] for name in selected}
    region = box(*config['bounds'])
    overlapping, adjacent = set(), set()
    for cell in cells:
        name = cell.findtext('name') or ''
        if name in selected or cell.findtext('status') != 'Active' or name[2:3] not in bands:
            continue
        common = catalog_footprint(cell).intersection(region)
        if common.area > 0:
            overlapping.add(name)
        elif not common.is_empty:
            adjacent.add(name)
    return sorted(overlapping), sorted(adjacent - overlapping)


def record_candidates(status, attempt, cells, config):
    overlaps, adjacent = classify_unselected(cells, config)
    attempt['newly_relevant'] = sorted(set(overlaps).difference(status.get('relevant_unselected', [])))
    attempt['newly_adjacent'] = sorted(set(adjacent).difference(status.get('adjacent_unselected', [])))
    status['relevant_unselected'] = overlaps
    status['adjacent_unselected'] = adjacent


def catalog_revisions(cells, names):
    records = {c.findtext('name'): c for c in cells}
    return {name: {key: records[name].findtext(key) for key in REVISION_FIELDS}
            for name in names if name in records}


def load(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def write(path, data):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    os.replace(temporary, path)


def validate_candidate(stage, manifest, config, xml):
    validate_version(manifest)
    if manifest.get('coverage_audit') and not coverage_files(stage, manifest['sha256']):
        raise ValueError('Missing candidate coverage audit')
    archive = stage / ARCHIVE
    if archive.stat().st_size != manifest['bytes'] or digest(archive) != manifest['sha256']:
        raise ValueError('Candidate archive does not match its manifest')
    if [s['name'] for s in manifest['sources']] != list(config['cells']):
        raise ValueError('Candidate sources differ from the configured cells')
    if compare_catalog(manifest['sources'], xml) != ([], []):
        raise ValueError('Candidate was not built from the checked catalog')
    if not manifest.get('validation', {}).get('features_checked'):
        raise ValueError('Candidate carries no tiling validation')


def installed_status(manifest, previous):
    return {'installed_release': manifest['sha256'], 'built_at': manifest['built_at'],
            'source_revisions': revisions(manifest['sources']),
            'coverage': {'region': manifest['region'], 'bounds': manifest['bounds'],
                         'cells': len(manifest['sources'])},
            'download_bytes': manifest['bytes'],
            'previous_release': previous['sha256'] if previous else None}


def archive_delta(previous, candidate):
    # Source cells and archive bytes change separately: a revision can leave the archive identical.
    return {'previous_sha256': previous['sha256'] if previous else None, 'sha256': candidate['sha256'],
            'previous_bytes': previous['bytes'] if previous else None, 'bytes': candidate['bytes'],
            'identical': bool(previous) and previous['sha256'] == candidate['sha256']}


def same_vector(left, right):
    return all(left.get(key) == right.get(key) for key in
               ('sha256', 'region', 'bounds', 'sources', 'built_at'))


def reconcile(store, installed, keep):
    history = load(store / RELEASES, [])
    if not installed:
        return []
    if history and history[0] == installed:
        return history
    if history and same_vector(history[0], installed):
        history = history[1:]
    history = [installed] + history[:keep-1]
    write(store / RELEASES, history)
    return history


def promote(store, stage, candidate, keep):
    try:
        from .build import install
    except ImportError:
        from build import install
    installed = load(store / MANIFEST)
    history = reconcile(store, installed, keep)
    install(stage, candidate, store)
    history = [candidate] + history
    write(store / RELEASES, history[:keep])
    retained = {m['sha256'] for m in history[:keep]}
    for dropped in history[keep:]:
        if dropped['sha256'] not in retained:
            sha = dropped['sha256']
            if len(sha) == 64 and all(c in '0123456789abcdef' for c in sha):
                for suffix in ('.pmtiles', '-coverage.json', '-coverage.geojson'):
                    (store / (sha + suffix)).unlink(missing_ok=True)


def fetch_catalog():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'catalog.xml'
        download(CATALOG, path)
        return path.read_bytes()


def build_from(config_path, xml):
    try:
        from .build import build_candidate
    except ImportError:
        from build import build_candidate
    stage, candidate = build_candidate(Path(config_path), catalog=xml)
    audit_candidate(stage, candidate)
    return stage, candidate


def audit_candidate(stage, candidate):
    try:
        from .coverage import write_audit
    except ImportError:
        from coverage import write_audit
    write_audit(stage, candidate, stage)
    candidate['coverage_audit'] = True


def against_installed(installed, config, xml):
    """The installed release's changed cells, the configured cells withdrawn, and
    whether the configured cells or layers differ from the installed ones."""
    if installed is None:
        changed, selection_changed = [], False
    else:
        changed = compare_catalog(installed['sources'], xml)[0]
        selection_changed = [s['name'] for s in installed['sources']] != list(config['cells'])
        # The build counts every configured layer, empty ones included.
        if 'counts' in installed and 'layers' in config:
            selection_changed = selection_changed or set(installed['counts']) != set(config['layers'])
    # A coverage change may drop a cell because NOAA withdrew it, so only configured cells count.
    withdrawn = compare_catalog([{'name': name} for name in config['cells']], xml)[1]
    return changed, sorted(withdrawn), selection_changed


def validate_revisions(cells, selected):
    for cell in cells:
        name = cell.findtext('name')
        if name not in selected or cell.findtext('status') != 'Active':
            continue
        for key in REVISION_FIELDS:
            if not (cell.findtext(key) or '').strip():
                raise IncompleteCatalog(f'{name}: missing {key}')


def is_held(status, cells, config):
    """Whether every configured cell is still at a revision that was rolled back from.
    The held release may have covered more cells than the configured region."""
    held = status.get('held_revisions') or {}
    current = catalog_revisions(cells, config['cells'])
    return bool(current) and all(held.get(name) == revision for name, revision in current.items())


def previous_release(store):
    history = load(store / RELEASES, [])
    return history[1] if len(history) > 1 else None


def keep_raster(candidate, installed):
    """Carry the raster chart over, including to a new region."""
    if installed and installed.get('raster'):
        candidate.update(schema_version=2, raster=installed['raster'])


def matches_coverage(installed, config):
    return (installed['region'] == config['name'] and installed['bounds'] == config['bounds']
            and [s['name'] for s in installed['sources']] == list(config['cells']))


def release(config_path, store=STORE, keep=KEEP, build=build_from, catalog=None, now=None,
            change_coverage=False):
    """One run: check the catalog and, when the selected sources changed, build,
    validate and publish a release. Returns the outcome recorded in status.json.

    `change_coverage` lets a person replace the installed region with the configured one."""
    config = json.loads(Path(config_path).read_text())
    now = now or datetime.now(timezone.utc).isoformat(timespec='seconds')
    store.mkdir(parents=True, exist_ok=True)
    status = load(store / STATUS, {})
    installed = load(store / MANIFEST)
    attempt = status['last_attempt'] = {'at': now}

    def finish(outcome, **details):
        attempt.update(outcome=outcome, **details)
        if outcome in CURRENT:
            status['last_successful_check'] = now
        write(store / STATUS, status)
        return outcome

    moved = bool(installed) and not matches_coverage(installed, config)
    if moved and not change_coverage:
        return finish('review: coverage mismatch', detail='Check the region, bounds and selected cells')

    if installed:
        reconcile(store, installed, keep)
        status.update(installed_status(installed, previous_release(store)))
    try:
        xml = fetch_catalog() if catalog is None else catalog
        cells = catalog_cells(xml, status.get('catalog_cells', 0))
        validate_revisions(cells, config['cells'])
        record_candidates(status, attempt, cells, config)
    except (ValueError, TypeError, OSError, HTTPException) as error:
        return finish('incomplete catalog', detail=str(error))
    status['catalog_cells'] = len(cells)
    changed, withdrawn, selection_changed = against_installed(installed, config, xml)
    attempt.update(changed_cells=changed, withdrawn=withdrawn, selection_changed=selection_changed)
    if withdrawn:
        return finish('review: withdrawn cells')
    if installed and not moved and not changed and not selection_changed:
        return finish('unchanged')
    if is_held(status, cells, config):
        return finish('held', detail='These are the sources of the release rolled back from')

    try:
        stage, candidate = build(config_path, xml)
        validate_candidate(stage, candidate, config, xml)
        keep_raster(candidate, installed)
        promote(store, stage, candidate, keep)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile,
            HTTPException, ImportError) as error:
        return finish('build failed', detail=str(error))
    status.update(installed_status(candidate, previous_release(store)))
    status.pop('held_revisions', None)
    return finish('released', release=candidate['sha256'], archive=archive_delta(installed, candidate))


def rollback(store=STORE, now=None):
    """Return the store to the retained prior release, and hold its sources until NOAA revises them."""
    history = load(store / RELEASES, [])
    if len(history) < 2:
        raise ValueError('No prior release is retained to roll back to')
    current, prior = load(store / MANIFEST), dict(history[1])
    if not current or not same_vector(current, history[0]):
        raise ValueError('Installed vector differs from history. Run a managed check before rollback')
    prior.pop('raster', None)
    archive_file(store, prior)
    # Raster and ENC releases are independent, so the installed raster stays, as in release().
    keep_raster(prior, current)
    write(store / MANIFEST, prior)
    write(store / RELEASES, [prior, current] + history[2:])
    status = load(store / STATUS, {})
    status.update(installed_status(prior, current), held_revisions=revisions(current['sources']))
    status['last_attempt'] = {'at': now or datetime.now(timezone.utc).isoformat(timespec='seconds'),
                              'outcome': 'rolled back', 'release': prior['sha256'], 'from': current['sha256']}
    write(store / STATUS, status)
    return prior


def prepare_manual(store, operation, **kwargs):
    if store.resolve() != STORE.resolve():
        return operation(store=store, **kwargs)
    path = publication.BASELINE
    path.parent.mkdir(parents=True, exist_ok=True)
    before = publication.preparation_base(store)
    # Invalidate upload authorization before any mutation, retaining retry context.
    write(path, dict(before=before, retry=publication.records(store)))
    key = 'retry'
    try:
        result = operation(store=store, **kwargs)
        if operation is rollback or result in CURRENT:
            key = 'after'
        return result
    finally:
        write(path, {'before': before, key: publication.records(store)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('snapshot', type=Path, nargs='?')
    parser.add_argument('--verify-downloads', action='store_true', help='Download every selected cell and compare uncompressed ZIP members')
    parser.add_argument('--release', type=Path, metavar='CONFIG', help='Check, and build, validate and publish a release when sources changed')
    parser.add_argument('--change-coverage', action='store_true', help='With --release: replace the installed region with the configured one')
    parser.add_argument('--rollback', action='store_true', help='Return to the retained prior release')
    parser.add_argument('--status', action='store_true', help='Print the installed release and the last check')
    parser.add_argument('--store', type=Path, default=STORE, help='Release directory (default: web/public/charts)')
    parser.add_argument('--keep', type=int, default=KEEP, help='Releases retained, the installed one included')
    args = parser.parse_args()
    if args.change_coverage and not args.release:
        parser.error('--change-coverage needs --release')
    if args.release:
        outcome = prepare_manual(args.store, release, config_path=config_file(args.release), keep=max(2, args.keep),
                                 change_coverage=args.change_coverage)
        print(json.dumps(load(args.store / STATUS), indent=2))
        sys.exit(0 if outcome in CURRENT else 1)
    elif args.rollback:
        print(f"Rolled back to {prepare_manual(args.store, rollback)['sha256']}")
    elif args.status:
        print(json.dumps(load(args.store / STATUS, {}), indent=2))
    elif args.snapshot:
        check(args.snapshot, args.verify_downloads)
    else:
        parser.error('Give a retained build, or --release, --rollback or --status')
