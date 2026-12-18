"""Inspect a retained multi-band build with python -m pipeline.depth_audit STAGE."""
import argparse
from collections import Counter, defaultdict
import json
from math import dist
from pathlib import Path

from shapely import STRtree, get_parts
from shapely.geometry import Point, box, shape

from . import build, coverage_policy

# Pre-tiling coordinates share one grid. Allow GEOS roundoff only (degrees).
EPS = 1e-9


def line_ends(features):
    """Count incident segments, including interior vertices and closed rings."""
    degree = Counter()
    ends = {}
    for feature in features:
        props = feature['properties']
        for line in get_parts(shape(feature['geometry'])):
            coords = [xy[:2] for xy in line.coords]
            for xy in coords:
                degree[xy] += 2
            for xy in (coords[0], coords[-1]):
                degree[xy] -= 1
                ends[props['feature_key'], xy] = props.get('VALDCO')
    return ends, degree


def area_index(areas, contours, soundings, region):
    levels = sorted({f['properties']['VALDCO'] for f in contours
                     if f['properties'].get('VALDCO') is not None})
    points = STRtree([shape(f['geometry']) for f in soundings])
    records, boundaries = [], []
    for feature in areas:
        props = feature['properties']
        polygon = shape(feature['geometry'])
        if not polygon.intersects(region):
            continue
        low, high = props.get('DRVAL1'), props.get('DRVAL2')
        record = dict(key=props['feature_key'], low=low, high=high, span_m=None, skipped=[])
        if low is not None and high is not None:
            record.update(span_m=round(high - low, 6), skipped=[v for v in levels if low < v < high])
        depths = [soundings[i]['properties']['depth_m']
                  for i in points.query(polygon, predicate='contains')]
        record.update(soundings=len(depths), min_m=min(depths, default=None),
                      max_m=max(depths, default=None))
        boundaries.append(polygon.boundary)
        records.append(record)
    return records, STRtree(boundaries)


def source_kind(point, degree, footprint, adjacent):
    if degree != 1:
        return 'connected'
    if footprint.boundary.distance(point) <= EPS:
        return 'cell_edge'
    if adjacent and footprint.contains(point):
        return 'internal_boundary'
    return 'review'


def new_kind(point, original, region, footprint, masks):
    if original is None or original.distance(point) > EPS:
        return 'review'
    if region.boundary.distance(point) <= EPS:
        return 'archive_cut'
    if footprint.boundary.distance(point) <= EPS:
        return 'cell_cut'
    if any(mask.boundary.distance(point) <= EPS for mask in masks):
        return 'mask_cut'
    return 'review'


def analyze(layers, selected, region, footprint, masks):
    contours = layers['DEPCNT']
    areas, index = area_index(layers['DEPARE'], contours, layers['SOUNDG'], region)
    originals = {f['properties']['feature_key']: shape(f['geometry']) for f in contours}
    ends, degree = line_ends(contours)
    by_key = {a['key']: a for a in areas}
    source = {}
    for (key, xy), depth in ends.items():
        point = Point(xy)
        if not region.covers(point):
            continue
        adjacent = sorted(areas[i]['key'] for i in index.query(point, predicate='intersects'))
        kind = source_kind(point, degree[xy], footprint, adjacent)
        skipped = [area for area in adjacent if depth in by_key[area]['skipped']]
        source[key, xy] = dict(key=key, xy=xy, depth=depth, kind=kind, areas=adjacent,
                               skipped_by=skipped, retained=[])

    by_feature = defaultdict(list)
    for key, xy in source:
        by_feature[key].append(xy)
    added = []
    for band, features in selected.items():
        output, incidence = line_ends(features)
        for (key, xy), depth in output.items():
            if incidence[xy] != 1:
                continue
            match = source.get((key, xy))
            if match is None:
                nearby = [pt for pt in by_feature[key] if dist(pt, xy) <= EPS]
                if len(nearby) == 1:
                    match = source[key, nearby[0]]
            if match is not None:
                match['retained'].append(band)
                continue
            kind = new_kind(Point(xy), originals.get(key), region, footprint, masks[band])
            added.append(dict(key=key, xy=xy, depth=depth, kind=kind, band=band))
    return dict(areas=areas, source_ends=list(source.values()), added_ends=added)


def read(path):
    return json.loads(path.read_text())['features']


def load_cell(stage, manifest, name):
    layers = {}
    for layer in ('DEPARE', 'DEPCNT', 'SOUNDG'):
        path = stage / f'{name}-{layer}.json'
        count = manifest['counts_by_cell'][name][layer]
        features = read(path) if count else []
        if len(features) != count:
            raise ValueError(f'{name} {layer} count differs from manifest')
        layers[layer] = [build.normalize(f, name, layer) for f in features]
    return layers


def selected_contours(stage, ranges, spans, masks):
    selected = defaultdict(dict)
    active = defaultdict(dict)
    for low, high in ranges:
        band = f'{low}-{high}'
        path = stage / f'DEPCNT.{band}.geojson'
        # layer_arguments omits empty layers.
        if not path.exists():
            continue
        for f in read(path):
            name = f['properties']['source_cell']
            selected[name].setdefault(band, []).append(f)
        for name in selected:
            if band in selected[name]:
                start = next((a for a, b, _ in spans.get(name, ()) if a <= low <= b), None)
                if start is None:
                    raise ValueError(f'{name}: no coverage span for band {band}')
                active[name][band] = masks[name][start]
    return selected, active


def audit(stage):
    manifest = json.loads((stage / 'manifest.json').read_text())
    if build.digest(stage / 'chart.pmtiles') != manifest['sha256']:
        raise ValueError('Archive digest differs from manifest')
    policy = manifest['coverage_policy']
    region = box(*manifest['bounds'])
    # The staged M_COVR.geojson is already trimmed to the archive rectangle.
    coverage = coverage_policy.coverages([
        build.normalize(f, cell['name'], 'M_COVR') for cell in manifest['sources']
        for f in read(stage / (cell['name'] + '-M_COVR.json'))
    ])
    spans, masks = coverage_policy.plan_masks(manifest['sources'], coverage, manifest['minzoom'],
                                               manifest['maxzoom'], policy['band_zooms'])
    selected, active = selected_contours(stage, build.zoom_ranges(policy, manifest), spans, masks)
    cells = {}
    for cell in manifest['sources']:
        name = cell['name']
        cells[name] = analyze(load_cell(stage, manifest, name), selected[name],
                              region, coverage[name], active[name])
    return dict(archive_sha256=manifest['sha256'], cells=cells)


def summary(cell):
    areas = cell['areas']
    wide = {a['key'] for a in areas if a['span_m'] is not None and a['span_m'] >= 100}
    skipped = {a['key'] for a in areas if a['skipped']}
    internal = [e for e in cell['source_ends'] if e['kind'] == 'internal_boundary' and e['skipped_by']]
    added = Counter(e['kind'] for e in cell['added_ends'])
    return [len(areas), sum(a['span_m'] is not None for a in areas), len(wide), len(skipped),
            len(wide & skipped), len(internal), sum(bool(e['retained']) for e in internal),
            added['archive_cut'], added['cell_cut'], added['mask_cut'], added['review']]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', type=Path)
    stage = parser.parse_args().stage
    report = audit(stage)
    path = stage / (report['archive_sha256'] + '-depth.json')
    path.write_text(json.dumps(report, indent=2) + '\n')
    print('cell,areas,complete,wide,skipped,both,skipped_ends,retained,archive_cut,cell_cut,mask_cut,review')
    for name, cell in report['cells'].items():
        print(name, *summary(cell), sep=',')


if __name__ == '__main__':
    main()
