"""Multi-scale coverage policy: which cell draws each place at each zoom.

NOAA publishes the same water in several usage bands (the third character of
a cell name: 3 coastal, 4 approach, 5 harbor, 6 berthing) and, within a band,
at more than one compilation scale. Overlapping cells repeat the same buoys,
soundings and depth areas, so drawing every cell draws them twice.

Cells are ranked: the finer band first, then the finer compilation scale,
then the name. A cell is drawn from its band's start zoom to the archive's
maximum zoom. At each zoom a cell's features are clipped by the coverage
(M_COVR, CATCOV 1 less CATCOV 2) of every cell ranked above it that is drawn
at that zoom. Shared edges preserve distinct point and line features. The same inputs give the same
result on every run.

What is drawn changes only at a band's start zoom, so each cell's zooms fall
into a few spans, and each feature is emitted once per span with that span's
zooms. A feature keeps its source cell and feature key: clipping changes
its geometry, never its identity.
"""
from collections import defaultdict
from hashlib import sha256
from math import cos, radians

from shapely import STRtree, force_2d, get_dimensions
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union


# Degrees of longitude in one step of the deepest tile's grid: zoom 16, 16 bits of
# detail. About 6 mm here. Three cells meeting at a corner can leave a clipped area
# smaller than this from rounding alone. Tiling loses it, which stops the build.
GRID_STEP = 360 / 2 ** 32


def band_of(name):
    """The usage band a NOAA cell name carries in its third character."""
    band = name[2:3]
    if not band.isdigit():
        raise ValueError(f'{name}: no usage band in the cell name')
    return int(band)


def rank(cell):
    """Lower sorts first: the finer band, then the finer scale, then the name."""
    return (-band_of(cell['name']), int(cell['cscale']), cell['name'])


def coverages(covr_features):
    """Each cell's coverage from its M_COVR features: CATCOV 1 less CATCOV 2."""
    parts = {}
    for feature in covr_features:
        p = feature['properties']
        if p.get('CATCOV') not in (1, 2):
            raise ValueError(f"{p.get('source_cell')}: unknown CATCOV {p.get('CATCOV')}")
        if not feature.get('geometry'):
            raise ValueError(f"{p['source_cell']}: missing M_COVR geometry")
        geometry = shape(feature['geometry'])
        if get_dimensions(geometry) != 2:
            raise ValueError(f"{p['source_cell']}: expected polygonal M_COVR")
        if not geometry.is_valid:
            geometry = geometry.buffer(0)
        parts.setdefault(p['source_cell'], {1: [], 2: []})[p['CATCOV']].append(geometry)
    return {name: unary_union(p[1]).difference(unary_union(p[2])) for name, p in parts.items()}


def start_zoom(name, band_zooms, minzoom):
    """The zoom a cell's band starts at: band_zooms[band], or the archive's minzoom."""
    return max(minzoom, int(band_zooms.get(str(band_of(name)), minzoom)))


def plan(cells, coverage, minzoom, maxzoom, band_zooms=None):
    """Each cell's spans: (low zoom, high zoom, mask), the mask the union of
    the coverage above it at those zooms, or None where nothing is above it.

    `cells` are catalog records with name and cscale; `coverage` maps a cell
    name to its coverage geometry. Cells without coverage cannot contribute features.
    """
    spans, _ = plan_masks(cells, coverage, minzoom, maxzoom, band_zooms)
    return spans


def plan_masks(cells, coverage, minzoom, maxzoom, band_zooms):
    """Keep individual masks too, since a union erases internal shared edges."""
    individual = {}
    band_zooms = band_zooms or {}
    ordered = sorted(cells, key=rank)
    masks = {}
    spans = {}
    for i, cell in enumerate(ordered):
        name = cell['name']
        runs = _runs(name, _above(ordered[:i], coverage.get(name), coverage),
                     band_zooms, minzoom, maxzoom)
        individual[name] = {low: [coverage[a] for a in over] for low, _, over in runs}
        for _, _, over in runs:
            if over and over not in masks:
                masks[over] = unary_union([coverage[a] for a in over])
        spans[name] = [(low, high, masks[over] if over else None) for low, high, over in runs]
    return spans, individual


def _above(higher, own, coverage):
    """The names of the higher-ranked cells whose coverage meets this one's."""
    if own is None:
        return []
    return [c['name'] for c in higher
            if coverage.get(c['name']) is not None and coverage[c['name']].intersects(own)]


def _runs(name, above, band_zooms, minzoom, maxzoom):
    """[low, high, cells drawn above] for each range of zooms over which the
    cells drawn above this one stay the same."""
    runs = []
    for zoom in range(start_zoom(name, band_zooms, minzoom), maxzoom + 1):
        over = tuple(a for a in above if start_zoom(a, band_zooms, minzoom) <= zoom)
        if runs and runs[-1][2] == over:
            runs[-1][1] = zoom
        else:
            runs.append([zoom, zoom, over])
    return runs


def same_dimension(geometry, dimension):
    """Discard lower-dimensional remnants, including those inside collections."""
    if geometry.is_empty or get_dimensions(geometry) != dimension:
        return None
    if geometry.geom_type == 'GeometryCollection':
        return unary_union([part for part in geometry.geoms if get_dimensions(part) == dimension])
    return geometry


def clip(feature, mask):
    """Remove the higher-ranked interior while retaining points and lines on its edge."""
    if mask is None:
        return feature
    geometry = shape(feature['geometry'])
    dimension = get_dimensions(geometry)
    left = geometry.difference(mask)
    if dimension < 2:
        edge = same_dimension(geometry.intersection(mask.boundary), dimension)
        if edge is not None:
            left = left.union(edge)
    left = same_dimension(left, dimension)
    if left is None:
        return None
    return {**feature, 'geometry': mapping(left)}


def is_rounding(kept):
    """Whether clipping reduced an area to less than one grid step each way."""
    geometry = shape(kept['geometry'])
    if get_dimensions(geometry) != 2:
        return False
    west, south, east, north = geometry.bounds
    return east - west < GRID_STEP and north - south < GRID_STEP * cos(radians(north))


def apply(feature, spans, individual_masks=None):
    """The feature once for each span that leaves any of it, each copy
    carrying the span's zooms for tippecanoe."""
    out = []
    for low, high, mask in spans:
        kept = feature
        masks = individual_masks[low] if individual_masks is not None else [mask]
        for footprint in masks:
            kept = clip(kept, footprint)
            if kept is None:
                break
        if kept is None or (kept is not feature and is_rounding(kept)):
            continue
        kept = dict(kept)
        kept['tippecanoe'] = {**feature.get('tippecanoe', {}), 'minzoom': low, 'maxzoom': high}
        out.append(kept)
    return out


def check(spans, coverage, minzoom, maxzoom, bounds=None):
    """At each zoom, the drawn coverages must neither overlap nor leave a
    hole in what the cells drawn there cover. Returns one row a zoom, areas
    in square degrees and shares of the covered area."""
    rows = []
    for zoom in range(minzoom, maxzoom + 1):
        drawn, owns = _drawn_at(spans, coverage, zoom)
        if bounds is not None:
            region = box(*bounds)
            drawn = [piece.intersection(region) for piece in drawn]
            owns = [piece.intersection(region) for piece in owns]
        if not drawn:
            continue
        whole = unary_union(owns)
        union = unary_union(drawn)
        total = sum(piece.area for piece in drawn)
        area = whole.area or 1.0
        rows.append({'zoom': zoom, 'cells': len(drawn),
                     'overlap_share': (total - union.area) / area,
                     'gap_share': (whole.area - union.area) / area})
    return rows


def _drawn_at(spans, coverage, zoom):
    """What each cell drawn at the zoom draws, its coverage less its mask,
    and the whole coverage of those cells."""
    drawn = []
    owns = []
    for name, runs in spans.items():
        own = coverage.get(name)
        if own is None:
            continue
        for low, high, mask in runs:
            if low <= zoom <= high:
                drawn.append(own if mask is None else own.difference(mask))
                owns.append(own)
    return drawn, owns


def trim(feature, region, coverage, collapsed):
    props = feature['properties']
    name = props['source_cell']
    layer = props['source_layer']
    geometry = shape(feature['geometry'])
    dimension = get_dimensions(geometry)
    if dimension == 2 and not geometry.is_valid:
        geometry = geometry.buffer(0)
    if not geometry.intersects(region):
        return None
    if layer != 'M_COVR' and (name not in coverage or coverage[name].area <= 0):
        raise ValueError(f'{name}: no usable source M_COVR for {layer}')
    inside = same_dimension(geometry.intersection(region), dimension)
    if inside is None:
        if layer != 'M_COVR':
            collapsed[name][layer] += 1
        return None
    if layer != 'M_COVR':
        inside = same_dimension(inside.intersection(coverage[name]), dimension)
        if inside is None:
            return None
    return {**feature, 'geometry': mapping(inside)}


def excluded_edges(geometry, footprint):
    # S-57 B.1 §2.2 assigns a shared edge to the southern or western cell.
    west, south, _, _ = footprint.bounds
    x1, y1, x2, y2 = geometry.bounds
    return int(x1 == x2 == west) + int(y1 == y2 == south)


def edge_identity(props):
    """Keep conflicting hazard descriptions available for review, even with a shared LNAM."""
    identity = (props.get('LNAM'), props.get('depth_m'))
    if props['source_layer'] in ('UWTROC', 'OBSTRN', 'WRECKS'):
        for field in ('VALSOU', 'WATLEV', 'CATOBS', 'CATWRK', 'QUASOU'):
            value = props.get(field)
            identity += (tuple(value) if isinstance(value, list) else value,)
    return identity


def distinct_edge_copies(copies, priority):
    """Keep the preferred cell for each confirmed identity, including depth."""
    owners = {}
    for feature in sorted(copies, key=lambda f: priority(f['properties']['source_cell'])):
        props = feature['properties']
        name = props['source_cell']
        identity = edge_identity(props)
        if not identity[0] or owners.setdefault(identity, name) == name:
            yield feature


def has_preferred_neighbor(name, geometry, zoom, coverage, spans, priority):
    """Only an active neighbor with usable coverage along this edge can own it."""
    for other, footprint in coverage.items():
        if band_of(other) != band_of(name) or priority(other) >= priority(name):
            continue
        if not any(low <= zoom <= high for low, high, _ in spans[other]):
            continue
        if footprint.touches(coverage[name]) and footprint.boundary.covers(geometry):
            return True
    return False


def review_reason(survivors, geometry, cells, coverage, spans, priority, low):
    sources = {f['properties']['source_cell'] for f in survivors}
    if len(sources) > 1:
        return 'ambiguous match'
    name = survivors[0]['properties']['source_cell']
    if excluded_edges(geometry, cells[name]) and has_preferred_neighbor(
            name, geometry, low, coverage, spans, priority):
        return 'unexpected owner'
    return None


def resolve_edges(candidates, cells, coverage, spans, audit):
    """Compare coincident geometry within one layer and one active zoom range."""
    # plan_masks inserts spans in rank order (band, compilation scale, name).
    rank_order = {name: index for index, name in enumerate(spans)}
    for (low, high, geometry_key), copies in candidates.items():
        geometry = shape(copies[0]['geometry'])

        def priority(name, edge=geometry):
            return (-band_of(name), excluded_edges(edge, cells[name]), rank_order[name])

        survivors = list(distinct_edge_copies(copies, priority))
        audit['edge_duplicates_removed'] += len(copies) - len(survivors)
        audit['edge_features_kept'] += len(survivors)
        reason = review_reason(survivors, geometry, cells, coverage, spans, priority, low)
        if reason:
            location_id = sha256(geometry_key).hexdigest()
            for feature in survivors:
                props = feature['properties']
                audit['edge_review'].append({
                    'feature_key': props['feature_key'], 'source_cell': props['source_cell'],
                    'source_layer': props['source_layer'], 'zooms': [low, high], 'reason': reason,
                    'location_id': location_id, 'bounds': list(geometry.bounds)})
        yield from survivors


def collect_edge_parts(feature, geometry, starts, candidates):
    """Split at band starts even when this cell's own mask never changes."""
    zooms = feature['tippecanoe']
    low, high = zooms['minzoom'], zooms['maxzoom']
    cuts = [low] + [z for z in starts if low < z <= high] + [high + 1]
    key = force_2d(geometry).normalize().wkb
    for first, end in zip(cuts, cuts[1:]):
        part = {**feature, 'tippecanoe': {**zooms, 'minzoom': first, 'maxzoom': end - 1}}
        candidates[first, end - 1, key].append(part)


def select_feature(feature, spans, masks, edges, starts, candidates):
    """Yield ordinary copies immediately and group edge copies for comparison."""
    name = feature['properties']['source_cell']
    original = shape(feature['geometry'])
    touches_edge = get_dimensions(original) < 2 and edges.query(original, predicate='intersects').size
    for copy in apply(feature, spans[name], masks[name] if touches_edge else None):
        if touches_edge:
            geometry = shape(copy['geometry'])
            if edges.query(geometry, predicate='covered_by').size:
                collect_edge_parts(copy, geometry, starts, candidates)
                continue
        yield copy


def select(grouped, coverage, spans, masks, bounds):
    region = box(*bounds)
    # CATCOV=2 holes can change the usable footprint's bounds. Use the entire
    # source cell for the west/south ownership test.
    cell_extents = defaultdict(list)
    for feature in grouped['M_COVR']:
        cell_extents[feature['properties']['source_cell']].append(shape(feature['geometry']).envelope)
    cells = {name: unary_union(parts).envelope for name, parts in cell_extents.items()}
    edges = STRtree([footprint.boundary for footprint in coverage.values()])
    starts = sorted({low for runs in spans.values() for low, _, _ in runs})
    collapsed = defaultdict(lambda: defaultdict(int))
    audit = {'collapsed_by_cell': collapsed, 'features_dropped': {}, 'edge_review': [],
             'edge_features_kept': 0, 'edge_duplicates_removed': 0}
    selected = {}
    for layer, features in grouped.items():
        output = []
        candidates = defaultdict(list)
        for feature in features:
            trimmed = trim(feature, region, coverage, collapsed)
            if trimmed is None:
                continue
            if layer == 'M_COVR':
                output.append(trimmed)
                continue
            output.extend(select_feature(trimmed, spans, masks, edges, starts, candidates))
        output.extend(resolve_edges(candidates, cells, coverage, spans, audit))
        selected[layer] = output
        surviving = {f['properties']['feature_key'] for f in output}
        missing = sum(f['properties']['feature_key'] not in surviving for f in features)
        if missing:
            audit['features_dropped'][layer] = missing
    return selected, audit
