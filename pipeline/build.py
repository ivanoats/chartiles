#!/usr/bin/env python3
"""Build an explicitly selected, single-scale NOAA ENC inspection bundle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

try:
    from .verify import verify
except ImportError:
    from verify import verify

ROOT = Path(__file__).resolve().parents[1]
CATALOG = 'https://www.charts.noaa.gov/ENCs/ENCProdCat.xml'
ARCHIVE = 'chart.pmtiles'
MANIFEST = 'manifest.json'
# Metres. Only a deeper sounding from an excluded nation goes without review.
WITHHOLD_DEEPER_THAN = 50
# Degrees, about 300 m north to south. Cells chart one boundary at several scales,
# so their lines disagree by slivers. Anything wider than this is not a sliver.
BOUNDARY_TOLERANCE = 0.0027
# Tries per cell before a copy that does not match the catalog stops the build.
DOWNLOAD_TRIES = 4


class RevisionMismatch(ValueError):
    """A downloaded cell is not the edition and update the catalog lists."""


def config_file(path):
    """A config named on the command line: a JSON file inside the repository."""
    resolved = Path(path).resolve()
    if resolved.suffix != '.json' or not resolved.is_relative_to(ROOT) or not resolved.is_file():
        raise SystemExit(f'Config must be a JSON file inside {ROOT}: {path}')
    return resolved


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url, destination):
    request = urllib.request.Request(url, headers={'User-Agent': 'ChartTiles-prototype/0.1'})
    with urllib.request.urlopen(request, timeout=120) as response:
        destination.write_bytes(response.read())


def select_cells(xml, config):
    catalog = ET.fromstring(xml)
    records = {c.findtext('name'): c for c in catalog.findall('cell')}
    selected = []
    for name in config['cells']:
        c = records.get(name)
        if c is None or c.findtext('status') != 'Active':
            raise ValueError(f'{name} is missing or no longer active; review cell selection')
        if int(c.findtext('cscale')) != config.get('cell_scales', {}).get(name, config.get('scale')):
            raise ValueError(f'{name}: source scale changed; review cell selection')
        selected.append({key: c.findtext(key) for key in
                         ('name', 'lname', 'cscale', 'edtn', 'updn', 'isdt', 'zipfile_location')})
    return selected


def extract_zip(archive, destination):
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            target = (destination / member.filename).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise ValueError('Unsafe archive path')
        z.extractall(destination)


def normalize(feature, cell, layer):
    props = feature.setdefault('properties', {})
    props['source_cell'] = cell
    props['source_layer'] = layer
    props['feature_key'] = f"{cell}:{layer}:{props.get('LNAM') or props.get('RCID')}"
    if layer == 'SOUNDG':
        geometry = feature['geometry']
        if geometry['type'] != 'Point' or len(geometry['coordinates']) < 3:
            raise ValueError('Expected split 3D sounding; refusing to lose depth')
        props['depth_m'] = geometry['coordinates'][2]
        props['feature_key'] += ':' + ','.join(map(str, geometry['coordinates']))
    return feature


def zoom_ranges(policy, config):
    """The archive's zooms cut where any band starts: what is drawn changes nowhere else."""
    starts = sorted({config['minzoom']} | {low for runs in policy['spans'].values() for low, _ in runs})
    return [(low, (starts[i + 1] - 1) if i + 1 < len(starts) else config['maxzoom']) for i, low in enumerate(starts)]


def meets(feature, low, high):
    zooms = feature.get('tippecanoe', {})
    return zooms.get('minzoom', low) <= high and low <= zooms.get('maxzoom', high)


def without_zooms(feature):
    if 'tippecanoe' not in feature:
        return feature
    return {k: v for k, v in feature.items() if k != 'tippecanoe'}


def policy_layer_counts(grouped):
    """Count each surviving feature once across all its zoom spans."""
    return {layer: len({f['properties']['feature_key'] for f in features})
            for layer, features in grouped.items()}


def apply_policy(grouped, cells, config):
    """Clips every layer but M_COVR by the coverage policy (coverage_policy.py),
    and returns the clipped layers and the policy's record for the manifest."""
    try:
        from . import coverage_policy
    except ImportError:
        import coverage_policy
    if 'M_COVR' not in grouped:
        raise ValueError('The coverage policy needs the M_COVR layer')
    minzoom, maxzoom = config['minzoom'], config['maxzoom']
    band_zooms = config.get('band_zooms', {})
    coverage = coverage_policy.coverages(grouped['M_COVR'])
    spans, masks = coverage_policy.plan_masks(cells, coverage, minzoom, maxzoom, band_zooms)
    clipped, audit = coverage_policy.select(grouped, coverage, spans, masks, config['bounds'])
    rows = coverage_policy.check(spans, coverage, minzoom, maxzoom, config['bounds'])
    worst = max([max(r['overlap_share'], r['gap_share']) for r in rows] or [0])
    if worst > 1e-6:
        raise ValueError(f'The coverage policy overlaps or leaves a gap: {rows}')
    record = {'band_zooms': band_zooms, 'order': [c['name'] for c in sorted(cells, key=coverage_policy.rank)],
              'spans': {name: [[low, high] for low, high, _ in runs] for name, runs in spans.items()},
              **audit, 'check': rows}
    return clipped, record


def foreign_waters(administrative, cell, nations):
    """A cell's administration areas belonging to `nations`, as M_COVR no-coverage
    (CATCOV 2), so the coverage policy and both audits stop at the boundary NOAA charts."""
    from shapely.geometry import mapping
    areas = [area for area in administrative if area['properties'].get('NATION') in nations]
    # The geometry check_boundary tested, so a repair cannot make the two differ.
    return [{'type': 'Feature', 'geometry': mapping(polygon),
             'properties': {**normalize(area, cell, 'ADMARE')['properties'],
                            'source_layer': 'M_COVR', 'CATCOV': 2}}
            for area, polygon in zip(areas, polygons(areas)) if not polygon.is_empty]


def polygons(features):
    """Each feature's area, repaired, without any points or lines a repair leaves."""
    from shapely import force_2d, get_dimensions, get_parts, make_valid, union_all
    from shapely.geometry import shape
    repaired = [make_valid(force_2d(shape(f['geometry']))) for f in features]
    return [union_all([part for part in get_parts(g) if get_dimensions(part) == 2])
            if g.geom_type == 'GeometryCollection' else g for g in repaired]


def is_sliver(geometry):
    return geometry.buffer(-BOUNDARY_TOLERANCE / 2).is_empty


def claim_unlabelled(administrative, nations):
    """Give an area that names no nation the nation its neighbors chart there.

    NOAA leaves NATION off some areas, including Canadian waters in US4WA1IE and
    US4WA1JE. One lying inside an excluded nation's waters as another cell labels
    them, give or take a sliver, belongs to that nation too. An area only partly
    inside is left for check_boundary to stop. Returns what was claimed, by cell."""
    from shapely import union_all
    claimed = {}
    for nation in nations:
        labelled = union_all(polygons(f for areas in administrative.values() for f in areas
                                      if f['properties'].get('NATION') == nation))
        for name, areas in administrative.items():
            blank = [f for f in areas if not f['properties'].get('NATION')]
            for area, polygon in zip(blank, polygons(blank)):
                mostly = polygon.intersection(labelled).area > polygon.area / 2
                if mostly and is_sliver(polygon.difference(labelled)):
                    area['properties']['NATION'] = nation
                    claimed.setdefault(name, []).append(area['properties'].get('LNAM'))
    return claimed


def check_boundary(administrative, footprints, nations, bounds):
    """Stop if a cell still covers water that another cell gives to an excluded nation."""
    from shapely import box, union_all
    foreign = {name: union_all(polygons(f for f in areas if f['properties'].get('NATION') in nations))
               for name, areas in administrative.items()}
    everywhere = union_all(list(foreign.values())).intersection(box(*bounds))
    for name, footprint in footprints.items():
        covered = union_all(polygons(f for f in footprint if f['properties'].get('CATCOV') == 1))
        excluded = union_all(polygons(f for f in footprint if f['properties'].get('CATCOV') == 2))
        left = covered.intersection(everywhere).difference(excluded).difference(foreign[name])
        if not is_sliver(left):
            raise ValueError(f'{name}: covers excluded waters it does not label, near {left.bounds}; review')


def withhold_sources(grouped, nations):
    """Remove what another nation's chart supplied on our side of the boundary.

    Call after the policy has clipped to our side. Only deep soundings go without
    a person deciding: losing a mark, a hazard or a shallow depth stops the build."""
    kept, withheld = {}, []
    for layer, features in grouped.items():
        if layer == 'M_COVR':  # Footprints, including the excluded waters, are not chart content.
            kept[layer] = features
            continue
        kept[layer] = []
        for feature in features:
            props = feature['properties']
            if (props.get('SORIND') or '').split(',')[0] not in nations:
                kept[layer].append(feature)
                continue
            if layer != 'SOUNDG' or props['depth_m'] <= WITHHOLD_DEEPER_THAN:
                raise ValueError(f"{props['feature_key']}: {props['SORIND']} source inside the boundary; review")
            withheld.append({'feature_key': props['feature_key'], 'source': props['SORIND']})
    unique = {item['feature_key']: item for item in withheld}
    return kept, [unique[key] for key in sorted(unique)]


def unattributed(grouped):
    """Count features whose cell names no source (SORIND), which `withhold_sources`
    cannot judge. NOAA leaves it off most depth areas, contours and land."""
    counts = policy_layer_counts({layer: [f for f in features if not f['properties'].get('SORIND')]
                                  for layer, features in grouped.items() if layer != 'M_COVR'})
    return {layer: count for layer, count in counts.items() if count}


def build_summary(manifest):
    summary = {'bytes': manifest['bytes'], 'seconds': manifest['build_seconds'], 'counts': manifest['counts']}
    reviews = manifest.get('coverage_policy', {}).get('edge_review')
    if reviews is None:
        return summary
    records = [r for r in reviews if r['reason'] == 'ambiguous match']
    located = all(r.get('location_id') for r in records)
    summary['ambiguous_edges'] = {
        'matches': len({(r['location_id'], r['source_layer'], tuple(r['zooms']))
                        for r in records}) if located else None,
        'locations': len({r['location_id'] for r in records}) if located else None,
        'record_count': len(records),
        'records': records,
    }
    return summary


def run(config_path, snapshot=None):
    stage, manifest = build_candidate(config_path, snapshot)
    install(stage, manifest)
    print(json.dumps(build_summary(manifest), indent=2))


def build_candidate(config_path, snapshot=None, catalog=None):
    """Build and validate into a fresh workspace; publish nothing.

    `catalog` is the catalog bytes a release check already read, so the build
    uses the revisions that were compared."""
    started = time.monotonic()
    require_tools()
    config = json.loads(config_path.read_text())
    if config.get('exclude_nations') and not config.get('coverage_policy'):
        raise ValueError('exclude_nations needs coverage_policy, which clips at the boundary')
    work = ROOT / 'build'
    work.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=config['name'] + '-', dir=work))
    print(f'Build workspace: {stage}', flush=True)
    catalog_path = stage / 'catalog.xml'
    if catalog is not None:
        catalog_path.write_bytes(catalog)
    elif snapshot:
        shutil.copyfile(snapshot / 'catalog.xml', catalog_path)
    else:
        download(CATALOG, catalog_path)
    cells = select_cells(catalog_path.read_bytes(), config)
    grouped, counts = extract_cells(stage, cells, config, snapshot)
    policy = None
    if config.get('coverage_policy'):
        grouped, policy = apply_policy(grouped, cells, config)
        if config.get('exclude_nations'):
            grouped, withheld = withhold_sources(grouped, config['exclude_nations'])
            policy.update(excluded_nations=config['exclude_nations'], withheld=withheld,
                          unattributed=unattributed(grouped))
        layer_counts = policy_layer_counts(grouped)
    else:
        layer_counts = {layer: len(features) for layer, features in grouped.items()}
    for required in ('LNDARE', 'COALNE', 'DEPARE', 'SOUNDG'):
        if not grouped[required]:
            raise ValueError(f'Empty required layer: {required}')
    archive = tile(stage, grouped, policy, config)
    deepest = {layer: [f for f in features if f.get('tippecanoe', {}).get('maxzoom', config['maxzoom']) >= config['maxzoom']]
               for layer, features in grouped.items()}
    validation = verify(archive, deepest, config['maxzoom'])
    sha = digest(archive)
    manifest = {
        'label': config.get('label', config['name'].replace('-', ' ').title()), 'validation': validation, 'region': config['name'], 'bounds': config['bounds'],
        'built_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'catalog_sha256': digest(catalog_path), 'sources': cells,
        'pmtiles_url': f'./charts/{sha}.pmtiles', 'sha256': sha,
        'bytes': archive.stat().st_size, 'build_seconds': round(time.monotonic() - started, 2),
        'minzoom': config['minzoom'], 'maxzoom': config['maxzoom'],
        'counts_by_cell': counts, 'counts': layer_counts,
        'tools': {t: subprocess.check_output([t, '--version'], text=True, stderr=subprocess.STDOUT).strip()
                  for t in ('ogr2ogr', 'tippecanoe')},
        'limitations': ['Inspection only; not for navigation', 'No S-52 portrayal or scale-dependent filtering',
                        'Coverage and feature fidelity require manual review; zero counts do not establish absence of hazards']}
    if policy:
        manifest['coverage_policy'] = policy
        manifest['limitations'][1] = 'No S-52 portrayal; cells are selected by usage band and compilation scale, not SCAMIN'
    (stage / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n')
    return stage, manifest


def require_tools():
    for tool in ('ogr2ogr', 'ogrinfo', 'tippecanoe', 'tippecanoe-decode', 'tile-join'):
        if not shutil.which(tool):
            raise FileNotFoundError(f'Missing {tool}. On macOS: brew install gdal tippecanoe')


def verify_revision(source, cell, env):
    """Read the S-57 dataset identification after GDAL applies the updates."""
    output = subprocess.check_output(['ogrinfo', '-ro', '-al', str(source), 'DSID'], env=env, text=True)
    fields = dict(re.findall(r'DSID_(DSNM|EDTN|UPDN) [^=\n]*= (\S+)', output))
    if (fields.get('DSNM') != cell['name'] + '.000'
            or int(fields.get('EDTN', '-1')) != int(cell['edtn'])
            or int(fields.get('UPDN', '-1')) != int(cell['updn'])):
        raise RevisionMismatch(f"{cell['name']}: downloaded edition or applied update differs from catalog: {fields}")


def extract_cells(stage, cells, config, snapshot):
    """Fetch each cell, record its archive digest, and read its layers as GeoJSON."""
    env = dict(os.environ, OGR_S57_OPTIONS='UPDATES=APPLY,SPLIT_MULTIPOINT=ON,ADD_SOUNDG_DEPTH=ON')
    grouped = {layer: [] for layer in config['layers']}
    counts, administrative = {}, {}
    for cell in cells:
        name = cell['name']
        print(f'Downloading and extracting {name}', flush=True)
        source = fetch_current(stage, cell, snapshot, env)
        listing = subprocess.check_output(['ogrinfo', '-ro', '-so', str(source)], env=env, text=True)
        counts[name] = {}
        for layer in config['layers']:
            features = read_layer(stage, name, source, layer, listing, config, env)
            grouped[layer].extend(normalize(f, name, layer) for f in features)
            counts[name][layer] = len(features)
        if config.get('exclude_nations'):
            administrative[name] = read_layer(stage, name, source, 'ADMARE', listing, config, env)
    exclude_waters(stage, grouped, administrative, config)
    return grouped, counts


def exclude_waters(stage, grouped, administrative, config):
    """Turn excluded nations' waters into no coverage once every cell's labels are known."""
    nations = config.get('exclude_nations')
    if not nations:
        return
    claimed = claim_unlabelled(administrative, nations)
    if claimed:
        print(f'Unlabelled areas treated as {"/".join(nations)}: {claimed}', flush=True)
    footprints = {name: [] for name in administrative}
    for feature in grouped['M_COVR']:
        footprints[feature['properties']['source_cell']].append(feature)
    check_boundary(administrative, footprints, nations, config['bounds'])
    for name, areas in administrative.items():
        foreign = foreign_waters(areas, name, nations)
        grouped['M_COVR'].extend(foreign)
        # The depth audit reads each cell's own footprint file. Without one,
        # the coverage policy stops the build and names the cell.
        footprint = stage / f'{name}-M_COVR.json'
        if footprint.exists():
            collection = json.loads(footprint.read_text())
            collection['features'].extend(foreign)
            footprint.write_text(json.dumps(collection))


def fetch_current(stage, cell, snapshot, env):
    """Fetch a cell at the revision the catalog lists, or stop the build.

    NOAA's download cache can serve an outdated copy for hours after an update.
    It ignores query strings and no-cache requests, but keys on the path as
    written, so a retry spells the same address another way."""
    for attempt in range(1, DOWNLOAD_TRIES + 1):
        source = fetch_cell(stage, cell, snapshot, respell=attempt > 1)
        try:
            verify_revision(source, cell, env)
            return source
        except RevisionMismatch as error:
            if snapshot or attempt == DOWNLOAD_TRIES:
                raise
            print(f'{error}; trying again past the download cache', flush=True)
            shutil.rmtree(stage / cell['name'])


def respelled(filename):
    """The same file name in a URL, with a random choice of characters percent-encoded."""
    chosen = secrets.randbelow(2 ** len(filename) - 1) + 1
    return ''.join(f'%{ord(c):02X}' if chosen >> i & 1 else c for i, c in enumerate(filename))


def fetch_cell(stage, cell, snapshot, respell=False):
    name = cell['name']
    # Construct the known NOAA endpoint rather than trusting URLs in the catalog.
    archive = stage / f'{name}.zip'
    if snapshot:
        shutil.copyfile(snapshot / f'{name}.zip', archive)
    else:
        filename = f'{name}.zip'
        download(f'https://www.charts.noaa.gov/ENCs/{respelled(filename) if respell else filename}', archive)
    cell['sha256'] = digest(archive)
    dest = stage / name
    extract_zip(archive, dest)
    sources = list(dest.rglob(f'{name}.000'))
    if len(sources) != 1:
        raise ValueError(f'{name}: expected one base cell')
    return sources[0]


def read_layer(stage, name, source, layer, listing, config, env):
    if f': {layer} ' not in listing and not any(line.endswith(f': {layer}') for line in listing.splitlines()):
        return []
    output = stage / f'{name}-{layer}.json'
    # Keep original geometry dimensions and footprints until policy clipping.
    spatial_filter = ['-spat' if config.get('coverage_policy') else '-clipsrc', *map(str, config['bounds'])]
    full_coverage = config.get('coverage_policy') and layer == 'M_COVR'
    extent = [] if full_coverage else spatial_filter
    subprocess.run(['ogr2ogr', '-f', 'GeoJSON', str(output), str(source), layer,
                    *extent, '-t_srs', 'EPSG:4326'],
                   env=env, check=True)
    return json.loads(output.read_text())['features']


def tile(stage, grouped, policy, config):
    """Run tippecanoe over the features and return the archive."""
    name = f"--name={config.get('label', config['name'])} inspection prototype"
    attribution = '--attribution=NOAA ENC — experimental conversion'
    flags = ['--no-feature-limit', '--no-tile-size-limit', '--no-line-simplification',
             '--no-tiny-polygon-reduction', '--full-detail=16', '--drop-rate=1', '--buffer=8']
    # tippecanoe 2.49 thins a tile's features to one a layer when they carry
    # their own minzoom, so the policy's zoom ranges are cut apart and joined.
    ranges = zoom_ranges(policy, config) if policy else [(config['minzoom'], config['maxzoom'])]
    parts = []
    with (stage / 'tippecanoe.log').open('w') as log:
        for low, high in ranges:
            part = stage / (f'chart.{low}-{high}.pmtiles' if policy else ARCHIVE)
            args = ['tippecanoe', '-o', str(part), '-Z', str(low), '-z', str(high), *flags, name, attribution]
            args += layer_arguments(stage, grouped, policy, low, high)
            subprocess.run(args, check=True, stderr=log)
            parts.append(part)
        if policy:
            subprocess.run(['tile-join', '-f', '-o', str(stage / ARCHIVE), '--no-tile-size-limit',
                            name, attribution, *map(str, parts)],
                           check=True, stderr=log)
    return stage / ARCHIVE


def layer_arguments(stage, grouped, policy, low, high):
    """Write each layer's features for one zoom range and name them to tippecanoe."""
    args = []
    for layer, features in grouped.items():
        # All zooms share the canonical M_COVR.geojson consumed by the audit.
        suffix = f'.{low}-{high}' if policy and layer != 'M_COVR' else ''
        path = stage / f'{layer}{suffix}.geojson'
        inside = [without_zooms(f) for f in features if meets(f, low, high)]
        if inside:
            if not path.exists():
                path.write_text(json.dumps({'type': 'FeatureCollection', 'features': inside}))
            args += ['-L', f'{layer}:{path}']
    return args


def atomic_copy(source, destination):
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        temporary = Path(folder) / destination.name
        shutil.copyfile(source, temporary)
        os.replace(temporary, destination)


def install(stage, manifest, target=ROOT / 'web/public/charts'):
    """Copy a built archive into place, then switch the manifest to it last."""
    target.mkdir(parents=True, exist_ok=True)
    sha = manifest['sha256']
    # Raster and ENC releases are independent. Keep the attachment for this region.
    current = target / MANIFEST
    if current.exists():
        previous = json.loads(current.read_text())
        if previous.get('region') == manifest['region'] and previous.get('raster'):
            manifest.update(schema_version=2, raster=previous['raster'])
    atomic_copy(stage / ARCHIVE, target / f'{sha}.pmtiles')
    if manifest.get('coverage_audit'):
        for suffix in ('json', 'geojson'):
            name = f'{sha}-coverage.{suffix}'
            atomic_copy(stage / name, target / name)
    (stage / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n')
    atomic_copy(stage / MANIFEST, target / f"{manifest['region']}.json")
    atomic_copy(stage / MANIFEST, target / MANIFEST)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'pipeline/shilshole.json')
    parser.add_argument('--snapshot', type=Path, help='Reuse catalog.xml and cell ZIPs from a retained build directory')
    options = parser.parse_args()
    run(config_file(options.config), options.snapshot)
