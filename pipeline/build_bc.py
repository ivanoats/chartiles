#!/usr/bin/env python3
"""Build the trial BC layer: survey-grid depths and OpenStreetMap marks.

This is not an official chart and shares no data with the NOAA build. It writes
two archives because the sources carry different licences: depths (Open
Government Licence - Canada) and marks (ODbL). Neither is used to cut the other.
See docs/bc-trial.md for where to download the depth grid.
"""
import argparse
import collections
import concurrent.futures
import gzip
import http.client
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request

from shapely import make_valid, set_precision
from shapely.geometry import Polygon, box, mapping, shape
from shapely.ops import unary_union

try:
    from .build import ROOT, config_file, digest, download, extract_zip
except ImportError:
    from build import ROOT, config_file, digest, download, extract_zip

SEAMAP = 'https://tiles.openwaters.io/seamap'
SEAMAP_ZOOM = 14
LONLAT = 'EPSG:4326'
# Outside web/public, which every site build copies whole: the trial must stay out of dist.
TARGET = ROOT / 'web/bc-trial-data'
DEPTH_SOURCE = 'https://open.canada.ca/data/en/dataset/e6e11b99-f0cc-44f7-f5eb-3b995fb1637e'
DEPTH_CREDITS = [
    ('Geological Survey of Canada, Open File 8963', DEPTH_SOURCE),
    ('Contains information licensed under the Open Government Licence – Canada',
     'https://open.canada.ca/en/open-government-licence-canada')]
MARK_CREDITS = [
    ('© OpenStreetMap contributors (ODbL)', 'https://www.openstreetmap.org/copyright'),
    ('Adapted from © Open Waters: Seamap', 'https://openwaters.io/charts/seamap'),
    ('CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/')]
LIMITATIONS = [
    'Not an official chart and not for navigation',
    'Marks and hazards are crowd-sourced: a missing mark or rock does not mean clear water',
    'Depths come from a 10 m regional grid, parts of it interpolated from sparse data; it can miss rocks and shoals',
]
MARKS = {'buoy': 'buoy', 'beacon': 'beacon', 'daymark': 'beacon', 'light': 'light',
         'rock': 'rock', 'wreck': 'wreck', 'obstruction': 'obstruction'}
DOCKS = ('pontoon', 'shoreline_construction')
OSM_TYPES = {1: 'node', 2: 'way', 3: 'relation'}


def attribution(credits):
    return ' · '.join(f'<a href="{url}">{text}</a>' for text, url in credits)


def osm_key(feature_id):
    """Name the OSM element. Nodes, ways and relations can share a number, so
    Seamap puts the element type in the high bits of its feature id."""
    return f'{OSM_TYPES[feature_id >> 44]}/{feature_id & (1 << 44) - 1}'


def lonlat_tile(lon, lat, zoom=SEAMAP_ZOOM):
    n = 2 ** zoom
    return (int((lon + 180) / 360 * n),
            int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n))


def tile_lonlat(x, y, zoom=SEAMAP_ZOOM):
    n = 2 ** zoom
    return x / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))


def mark_kind(props):
    """The simplified symbol for an OpenStreetMap seamark, or None to leave it out."""
    kind = props.get('type', '')
    if kind == 'landmark':
        return 'light' if props.get('light') else None
    return MARKS.get(kind) or MARKS.get(kind.split('_')[0])


def mark_properties(props, kind, osm_id):
    """Keep only what OpenStreetMap says. Seamap also attaches depths it read
    from other grids, which carry other licences and must not pass for OSM data."""
    kept = {k: v for k, v in props.items() if k.startswith('seamark:')}
    for key in ('name', 'type', 'category', 'color', 'light'):
        if props.get(key) not in (None, ''):
            kept[key] = props[key]
    return {**kept, 'kind': kind, 'osm_id': osm_id}


def band(high, levels):
    """Depth range in metres for a contour polygon whose shallowest elevation is `high`.

    Only the upper end is read: GDAL 3.8 writes 0, not the grid's minimum, as the
    lower end of the deepest polygon. The open ends stay null, so no band claims
    a limit the grid was not cut at."""
    shallow = round(-high, 6)
    if shallow not in levels:
        if shallow < levels[0]:
            return None, levels[0]
        raise ValueError(f'{shallow} m is not one of the depth levels')
    deeper = levels[levels.index(shallow) + 1:]
    return shallow, deeper[0] if deeper else None


def download_tile(url, path, attempts=4):
    """Save a tile, retrying dropped connections. A 404 is an empty tile."""
    for attempt in range(1, attempts + 1):
        try:
            return download(url, path)
        except (OSError, http.client.HTTPException) as error:  # HTTP errors and truncated bodies
            if getattr(error, 'code', None) == 404:
                return path.write_bytes(b'')
            if attempt == attempts:
                raise
        time.sleep(2 * attempt - 1)


def fetch_tile(x, y, folder):
    path = folder / f'{x}-{y}.pbf'
    if not path.exists():
        download_tile(f'{SEAMAP}/{SEAMAP_ZOOM}/{x}/{y}.pbf', path)
    data = path.read_bytes()
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    import mapbox_vector_tile  # Only the build needs it; the tests do not.
    return x, y, mapbox_vector_tile.decode(data, default_options={'y_coord_down': True}) if data else {}


def seamap_features(tiles, layer):
    for x, y, layers in tiles:
        content = layers.get(layer, {'features': []})
        for item in content['features']:
            yield to_lonlat(item, x, y, content['extent']), item['properties'], item.get('id')


def release_folder(cache, release):
    """Tiles from two Seamap releases must not mix, so each release has its own folder."""
    return cache / re.sub(r'[^a-z0-9]+', '-', release.lower()).strip('-')


def read_seamap(bounds, folder, side):
    """Return land, and the marks and docks inside `side`, in lon/lat."""
    folder.mkdir(parents=True, exist_ok=True)
    x0, y0 = lonlat_tile(bounds[0], bounds[3])
    x1, y1 = lonlat_tile(bounds[2], bounds[1])
    wanted = [(x, y, folder) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        tiles = list(pool.map(lambda item: fetch_tile(*item), wanted))
    land = unary_union([make_valid(geometry) for geometry, _, _ in seamap_features(tiles, 'land')])
    # A feature that crosses tiles arrives in pieces, so join them before clipping.
    points, pieces, docks, properties = {}, collections.defaultdict(list), collections.defaultdict(list), {}
    for geometry, props, feature_id in seamap_features(tiles, 'seamark'):
        kind = mark_kind(props)
        if kind:
            key = osm_key(feature_id)
            properties.setdefault(key, mark_properties(props, kind, key))
            if geometry.geom_type == 'Point':
                points.setdefault(key, geometry)
            else:
                pieces[key].append(make_valid(geometry))
        elif props.get('type') in DOCKS and geometry.geom_type != 'Point':
            docks[osm_key(feature_id)].append(make_valid(geometry))
    # Some areas also come with a point; that point wins. Any other area gets one inside `side`.
    places = {key: unary_union(found).intersection(side).representative_point() for key, found in pieces.items()}
    places.update(points)
    marks = [(place, properties[key]) for key, place in places.items() if not place.is_empty and side.covers(place)]
    docks = [(unary_union(found).intersection(side), {'kind': 'dock', 'osm_id': key}) for key, found in docks.items()]
    return land, marks, [(geometry, props) for geometry, props in docks if not geometry.is_empty]


def without_lakes(land):
    """Fill inland water: the depth grid has no lake depths, only the height of the ground."""
    return unary_union([Polygon(piece.exterior) for piece in getattr(land, 'geoms', [land]) if piece.geom_type == 'Polygon'])


def to_lonlat(feature, x, y, extent):
    def walk(value):
        if isinstance(value[0], (int, float)):
            return tile_lonlat(x + value[0] / extent, y + value[1] / extent)
        return [walk(v) for v in value]
    geometry = feature['geometry']
    return shape({'type': geometry['type'], 'coordinates': walk(geometry['coordinates'])})


def canadian_side(stage, config):
    """The mapped box less the US waters that NOAA charts, so the layers meet at the boundary."""
    cell = config['boundary_cell']
    archive = stage / f'{cell}.zip'
    download(f'https://www.charts.noaa.gov/ENCs/{cell}.zip', archive)
    extract_zip(archive, stage / cell)
    source, = (stage / cell).rglob(f'{cell}.000')
    output = stage / 'admare.geojson'
    subprocess.run(['ogr2ogr', '-f', 'GeoJSON', output, source, 'ADMARE', '-t_srs', LONLAT], check=True)
    areas = json.loads(output.read_text())['features']
    american = [make_valid(shape(a['geometry'])) for a in areas if a['properties'].get('NATION') == 'US']
    if not american:
        raise ValueError(f'{cell}: no US administration area to cut at')
    return box(*config['bounds']).difference(unary_union(american))


def read_depths(stage, dem, config, side):
    """Cut the grid at fixed depths: filled bands, and the lines between them."""
    grid = stage / 'grid.tif'
    # The Albers grid is tilted against lon/lat, so read past the box and let `side` trim it.
    west, south, east, north = box(*config['bounds']).buffer(0.03).bounds
    subprocess.run(['gdalwarp', '-q', '-t_srs', 'EPSG:3005', '-tr', '10', '10', '-tap', '-r', 'near',
                    '-te', str(west), str(south), str(east), str(north), '-te_srs', LONLAT,
                    '-ot', 'Float32', '-dstnodata', '-99999', '-co', 'COMPRESS=DEFLATE', dem, grid], check=True)
    levels = config['depth_levels']
    cuts = [str(-level) for level in reversed(levels)]
    bands, lines = stage / 'bands.geojsonl', stage / 'lines.geojsonl'
    for output, flags in ((bands, ['-p', '-amin', 'low', '-amax', 'high']), (lines, ['-a', 'elevation'])):
        raw = output.with_suffix('.gpkg')
        subprocess.run(['gdal_contour', '-q', *flags, '-fl', *cuts, '-f', 'GPKG', grid, raw], check=True)
        subprocess.run(['ogr2ogr', '-f', 'GeoJSONSeq', '-t_srs', LONLAT, output, raw], check=True)
    areas = []
    for props, geometry in clipped(bands, side, 'Polygon'):
        shallow, deep = band(props['high'], levels)
        areas.append((geometry, {'kind': 'depth-area', 'shallow_m': shallow, 'deep_m': deep}))
    contours = [(geometry, {'kind': 'depth-contour', 'depth_m': abs(round(props['elevation'], 2))})
                for props, geometry in clipped(lines, side, 'LineString')]
    return grid, areas, contours


def clipped(path, side, family):
    for line in filter(None, (text.strip('\x1e') for text in path.read_text().split('\n'))):
        feature = json.loads(line)
        geometry = parts(make_valid(shape(feature['geometry'])).intersection(side), family)
        if geometry is not None:
            yield feature['properties'], geometry


def parts(geometry, family):
    """Clipping can leave stray points or lines; keep the pieces of one family."""
    pieces = [g for g in getattr(geometry, 'geoms', [geometry]) if g.geom_type.endswith(family) and not g.is_empty]
    return unary_union(pieces) if pieces else None


def feature(geometry, props):
    return {'type': 'Feature', 'geometry': mapping(geometry),
            'properties': {k: v for k, v in props.items() if v is not None}}


def tile(stage, name, layers, config, credits):
    archive = stage / f'{name}.pmtiles'
    args = ['tippecanoe', '-q', '-o', archive, '-Z', str(config['minzoom']), '-z', str(config['maxzoom']),
            '--no-feature-limit', '--no-tile-size-limit', '--no-tiny-polygon-reduction', '--drop-rate=1',
            '--simplify-only-low-zooms', f"--name={config['label']}: {name}", f'--attribution={attribution(credits)}']
    for layer, items in layers.items():
        path = stage / f'{layer}.geojson'
        path.write_text(json.dumps({'type': 'FeatureCollection', 'features': [feature(g, p) for g, p in items]}))
        args += ['-L', f'{layer}:{path}']
    subprocess.run(args, check=True)
    return archive


def verify_marks(archive, marks, zoom):
    """Every mark must survive tiling."""
    decoded = subprocess.check_output(['tippecanoe-decode', '-c', '-Z', str(zoom), '-z', str(zoom), '-l', 'marks', archive], text=True)
    found = {json.loads(line.rstrip(','))['properties']['osm_id'] for line in decoded.splitlines() if '"osm_id"' in line}
    missing = {p['osm_id'] for _, p in marks} - found
    if missing:
        raise ValueError(f'Marks lost while tiling: {sorted(missing)}')
    return len(found)


def run(config_path, dem, cache):
    started = time.monotonic()
    for tool in ('gdalwarp', 'gdal_contour', 'ogr2ogr', 'tippecanoe', 'tippecanoe-decode'):
        if not shutil.which(tool):
            raise FileNotFoundError(f'Missing {tool}. On macOS: brew install gdal tippecanoe')
    config = json.loads(config_path.read_text())
    (ROOT / 'build').mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=config['name'] + '-', dir=ROOT / 'build'))
    print(f'Build workspace: {stage}', flush=True)
    side = canadian_side(stage, config)
    with urllib.request.urlopen(urllib.request.Request(
            f'{SEAMAP}/tiles.json', headers={'User-Agent': 'ChartTiles-prototype/0.1'}), timeout=60) as response:
        release = json.load(response)['description']
    land, marks, docks = read_seamap(config['bounds'], release_folder(cache or stage / 'seamap', release), side)
    land = without_lakes(set_precision(land, 1e-7)).intersection(side)
    coast = land.boundary.difference(side.boundary.buffer(1e-5))
    _, areas, contours = read_depths(stage, dem, config, side)
    depth_file = tile(stage, 'depths', {'depth_areas': areas, 'depth_contours': contours}, config, DEPTH_CREDITS)
    marks_file = tile(stage, 'marks', {'land': [(land, {'kind': 'land'})], 'coastline': [(coast, {'kind': 'coastline'})],
                                       'docks': docks, 'marks': marks}, config, MARK_CREDITS)
    manifest = {
        'region': config['name'], 'label': config['label'], 'official': False, 'limitations': LIMITATIONS,
        'bounds': config['bounds'], 'minzoom': config['minzoom'], 'maxzoom': config['maxzoom'],
        'built_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'build_seconds': round(time.monotonic() - started, 1),
        'archives': {
            'depths': {'licence': 'Open Government Licence – Canada', 'attribution': attribution(DEPTH_CREDITS), 'credits': DEPTH_CREDITS,
                       'datum': 'CHS Chart Datum (lowest low water, large tide)', 'levels_m': config['depth_levels'],
                       'source': DEPTH_SOURCE},
            'marks': {'licence': 'ODbL 1.0 (data); CC BY 4.0 (source tiles)', 'attribution': attribution(MARK_CREDITS),
                      'credits': MARK_CREDITS, 'source': SEAMAP, 'release': release,
                      'checked_marks': verify_marks(marks_file, marks, config['maxzoom']),
                      'counts': dict(sorted(collections.Counter(p['kind'] for _, p in marks).items()))}}}
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, path in (('depths', depth_file), ('marks', marks_file)):
        sha = digest(path)
        manifest['archives'][name].update(sha256=sha, bytes=path.stat().st_size, pmtiles_url=f'./{sha}.pmtiles')
        shutil.copyfile(path, TARGET / f'{sha}.pmtiles')
    (TARGET / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'pipeline/gulf-islands-trial.json')
    parser.add_argument('--dem', required=True, help='The depth grid, as any path or name GDAL opens')
    parser.add_argument('--seamap-cache', type=Path, help='Keep and reuse downloaded Seamap tiles here')
    options = parser.parse_args()
    run(config_file(options.config), options.dem, options.seamap_cache)
