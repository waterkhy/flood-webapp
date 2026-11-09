"""WAMIS 유출곡선지수 Shape(HG 토양군 · L2_CODE 토지피복 중분류) 와 유역 경계 중첩 -> (L2_CODE, HG) 면적

- WAMIS Shape 좌표계 = EPSG:5186 (Korea 2000 Central Belt 2010). 유역 경계 좌표계(기본 EPSG:5187)로 바꿔 중첩한다.
- 파일끼리 범위가 겹치므로 유역마다 한 파일만 쓴다: 유역 중심점이 실제 폴리곤 안에 들어가는 파일.
  여러 파일이면 그 유역과 겹치는 면적이 가장 큰 파일 (2026-11-09 결정).
- 도형 연산은 shapely, 읽기는 pyshp. 큰 파일은 유역 범위(bbox)에 걸치는 도형만 읽는다.
"""
import os

import shapefile
from pyproj import Transformer
from shapely.geometry import Point, Polygon, MultiPolygon, shape as to_shape
from shapely.ops import transform as shp_transform, unary_union

WAMIS_EPSG = 5186


def _reader(path):
    for enc in ('cp949', 'utf-8'):
        try:
            return shapefile.Reader(path, encoding=enc)
        except Exception:  # noqa: BLE001 - 인코딩만 바꿔 다시 시도
            continue
    raise IOError(f'WAMIS Shape 를 읽지 못했습니다: {path}')


def index_files(folder):
    """폴더 아래 HG·L2_CODE 가 있는 .shp -> [{'path', 'bbox'(5186)}]"""
    out = []
    for dp, _dn, fn in os.walk(folder):
        for f in fn:
            if f.lower().endswith('.shp'):
                p = os.path.join(dp, f)
                try:
                    r = _reader(p)
                except IOError:
                    continue
                names = [x[0] for x in r.fields[1:]]
                if 'HG' in names and 'L2_CODE' in names:
                    out.append({'path': p, 'bbox': tuple(r.bbox)})
                r.close()
    return out


def _bbox_hit(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def read_candidates(path, bbox5186):
    """bbox 에 걸치는 폴리곤만 -> [(shapely 도형(5186), L2_CODE, HG)]"""
    r = _reader(path)
    names = [x[0] for x in r.fields[1:]]
    i_l2, i_hg = names.index('L2_CODE'), names.index('HG')
    out = []
    for sr in r.iterShapeRecords(bbox=bbox5186):
        s = sr.shape
        if not s.points or not _bbox_hit(s.bbox, bbox5186):
            continue
        try:
            g = to_shape(s.__geo_interface__)
        except Exception:  # noqa: BLE001 - 깨진 도형은 건너뜀
            continue
        if not g.is_valid:
            g = g.buffer(0)
        out.append((g, str(sr.record[i_l2]).strip(), str(sr.record[i_hg]).strip()))
    r.close()
    return out


def overlay(boundary, files, epsg=5187, margin=1.0):
    """boundary: shapely Polygon/MultiPolygon (epsg 좌표). files: index_files 결과.
    -> {'file', 'areas': {(L2_CODE, HG): ㎡}, 'covered': 중첩 면적 합 ㎡, 'boundary_area': ㎡, 'candidates': [파일별 겹친 면적]}"""
    to_w = Transformer.from_crs(f'EPSG:{epsg}', f'EPSG:{WAMIS_EPSG}', always_xy=True).transform
    to_b = Transformer.from_crs(f'EPSG:{WAMIS_EPSG}', f'EPSG:{epsg}', always_xy=True).transform
    bw = shp_transform(to_w, boundary)
    bb = bw.bounds
    bb = (bb[0] - margin, bb[1] - margin, bb[2] + margin, bb[3] + margin)
    cen = Point(*to_w(*boundary.centroid.coords[0]))
    results = []
    for f in files:
        if not _bbox_hit(f['bbox'], bb):
            continue
        cands = read_candidates(f['path'], bb)
        if not any(g.contains(cen) or g.touches(cen) for g, _l2, _hg in cands):
            results.append({'file': f['path'], 'centroid_in': False})
            continue
        areas = {}
        for g, l2, hg in cands:
            gi = shp_transform(to_b, g).intersection(boundary)       # WAMIS 도형을 경계 좌표계로 바꿔 중첩
            if not gi.is_empty and gi.area > 0:
                areas[(l2, hg)] = areas.get((l2, hg), 0.0) + gi.area
        results.append({'file': f['path'], 'centroid_in': True, 'areas': areas, 'covered': sum(areas.values())})
    hits = [x for x in results if x.get('centroid_in')]
    if not hits:
        return {'file': None, 'areas': {}, 'covered': 0.0, 'boundary_area': boundary.area,
                'candidates': [(os.path.basename(x['file']), x.get('covered')) for x in results]}
    best = max(hits, key=lambda x: x['covered'])
    return {'file': best['file'], 'areas': best['areas'], 'covered': best['covered'], 'boundary_area': boundary.area,
            'candidates': [(os.path.basename(x['file']), round(x['covered'], 1) if x.get('covered') else None) for x in results]}


PADDY = 210                 # 논
PADDY_CN = 79               # 실무지침(2025.04) 해설 (8): 논은 담수심 50 % 조건 CNⅡ=79 를 CNⅢ 로 바꾸지 않고 그대로


def cn3(cn2):
    """AMC-Ⅱ → AMC-Ⅲ (실무지침): CNⅢ = 23·CNⅡ / (10 + 0.13·CNⅡ)"""
    return 23 * cn2 / (10 + 0.13 * cn2) if cn2 else 0.0


def load_cn_table(path=None):
    """engine/data/cn_l2.csv -> {(L2_CODE, 토양군): CNⅡ}"""
    import csv
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'cn_l2.csv')
    with open(path, encoding='utf-8-sig') as f:
        return {(int(r['L2_CODE']), g): float(r[g]) for r in csv.DictReader(f) for g in 'ABCD'}


def composite_cn3(areas, table):
    """(L2_CODE, 토양군) 면적 -> 유역 CNⅢ.
    앱 방식(2026-11-09 확정): 논을 뺀 나머지는 면적가중 합성 CNⅡ 를 CNⅢ 로 바꾸고, 논은 CNⅡ=79 그대로(실무지침 해설 (8)),
    둘을 면적가중. 표에 없는 L2_CODE 는 빼고 (빠진 면적, 코드) 를 함께 돌려준다."""
    np_a = np_s = pad = 0.0
    miss = {}
    for (l2, hg), a in areas.items():
        code = int(l2) if str(l2).isdigit() else None
        if code == PADDY:
            pad += a
            continue
        cn = table.get((code, hg)) if code is not None else None
        if cn is None:
            miss[(l2, hg)] = miss.get((l2, hg), 0.0) + a
            continue
        np_a += a
        np_s += a * cn
    tot = np_a + pad
    if tot <= 0:
        return None, miss
    c = (np_a * cn3(np_s / np_a) if np_a else 0.0) + pad * PADDY_CN
    return c / tot, miss


def union_polygons(polys):
    """닫힌 좌표 목록들 -> 하나의 도형 (유역 하나가 여러 폴리곤으로 그려진 경우)"""
    gs = []
    for pts in polys:
        g = Polygon(pts)
        gs.append(g if g.is_valid else g.buffer(0))
    u = unary_union(gs)
    return u if isinstance(u, (Polygon, MultiPolygon)) else u.buffer(0)
