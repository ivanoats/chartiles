"""Multi-scale coverage policy: which cell draws each place at each zoom.

NOAA publishes the same water in several usage bands (the third character of
a cell name: 3 coastal, 4 approach, 5 harbor, 6 berthing) and, within a band,
at more than one compilation scale. Overlapping cells repeat the same buoys,
soundings and depth areas, so drawing every cell draws them twice.

Cells are ranked: the finer band first, then the finer compilation scale,
then the name. A cell is drawn from its band's start zoom to the archive's
maximum zoom. At each zoom a cell's features are clipped by the coverage
(M_COVR, CATCOV 1 less CATCOV 2) of every cell ranked above it that is drawn
at that zoom. Where two cells overlap only the better one is drawn, and
where the better one ends the other shows. The same inputs give the same
result on every run.

What is drawn changes only at a band's start zoom, so each cell's zooms fall
into a few spans, and each feature is emitted once per span with that span's
zooms. A feature keeps its source cell and feature key: clipping changes
its geometry, never its identity.
"""
from shapely.geometry import mapping, shape
from shapely.ops import unary_union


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
        geometry = shape(feature['geometry'])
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
    name to its coverage geometry. A cell without coverage is drawn unclipped
    and clips nothing.
    """
    band_zooms = band_zooms or {}
    ordered = sorted(cells, key=rank)
    masks = {}
    spans = {}
    for i, cell in enumerate(ordered):
        name = cell['name']
        runs = _runs(name, _above(ordered[:i], coverage.get(name), coverage),
                     band_zooms, minzoom, maxzoom)
        for _, _, over in runs:
            if over and over not in masks:
                masks[over] = unary_union([coverage[a] for a in over])
        spans[name] = [(low, high, masks[over] if over else None) for low, high, over in runs]
    return spans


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


def clip(feature, mask):
    """The feature less the mask, or None when nothing of it is left."""
    if mask is None:
        return feature
    geometry = shape(feature['geometry'])
    if geometry.geom_type in ('Point', 'MultiPoint'):
        left = geometry.difference(mask)
    else:
        if not geometry.is_valid:
            geometry = geometry.buffer(0) if geometry.geom_type.endswith('Polygon') else geometry
        left = geometry.difference(mask)
    if left.is_empty:
        return None
    if left.geom_type == 'GeometryCollection':
        kind = geometry.geom_type.replace('Multi', '')
        kept = [g for g in left.geoms if g.geom_type.replace('Multi', '') == kind]
        if not kept:
            return None
        left = unary_union(kept)
    out = dict(feature)
    out['geometry'] = mapping(left)
    return out


def apply(feature, spans):
    """The feature once for each span that leaves any of it, each copy
    carrying the span's zooms for tippecanoe."""
    out = []
    for low, high, mask in spans:
        kept = clip(feature, mask)
        if kept is None:
            continue
        kept = dict(kept)
        kept['tippecanoe'] = {**feature.get('tippecanoe', {}), 'minzoom': low, 'maxzoom': high}
        out.append(kept)
    return out


def check(spans, coverage, minzoom, maxzoom):
    """At each zoom, the drawn coverages must neither overlap nor leave a
    hole in what the cells drawn there cover. Returns one row a zoom, areas
    in square degrees and shares of the covered area."""
    rows = []
    for zoom in range(minzoom, maxzoom + 1):
        drawn, owns = _drawn_at(spans, coverage, zoom)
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
