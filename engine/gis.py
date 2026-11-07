"""도면(DXF·SHP) 경계 읽기 -> 지도 표시용 좌표(WGS84) + 면적

  DXF : 닫힌 LWPOLYLINE·POLYLINE (블록 안의 것 포함). 좌표계 정보가 없어 사용자가 고른다.
        호(bulge) 구간은 0.001 m 간격으로 펼쳐 면적에 넣는다.
        (비공개 과업 도면 1건으로 확인: 호를 빼면 면적이 약 0.06 % 크게 나오고, 호를 반영하면 과업 CN 표 면적과 0.002 % 차이)
  SHP : zip 안의 .shp·.shx·.dbf·.prj. 좌표계는 .prj 에서 읽는다 (없으면 사용자가 고른 값).
면적은 투영좌표(m)에서 신발끈 공식으로 계산 (지리좌표 SHP 는 측지선 면적).
"""
import io
import os
import tempfile
import zipfile

from pyproj import CRS, Geod, Transformer

# 국내 도면에 흔한 좌표계 (화면 선택 목록)
CRS_CHOICES = {
    '5186': 'GRS80 중부원점 (EPSG:5186)',
    '5187': 'GRS80 동부원점 (EPSG:5187)',
    '5185': 'GRS80 서부원점 (EPSG:5185)',
    '5188': 'GRS80 동해원점 (EPSG:5188)',
    '5179': 'UTM-K (EPSG:5179)',
    '5174': 'Bessel 중부원점 (EPSG:5174)',
    '5176': 'Bessel 동부원점 (EPSG:5176)',
    '5173': 'Bessel 서부원점 (EPSG:5173)',
}
KOREA = (32.5, 39.5, 123.5, 132.5)          # 위도·경도 범위 - 벗어나면 좌표계 확인 경고


class GisError(Exception):
    pass


def _area(pts):
    return 0.5 * abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts))))


def _centroid(pts):
    a = cx = cy = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(a) < 1e-12:
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return cx / (3 * a), cy / (3 * a)


def _poly(pts, to_wgs, area=None):
    lon_lat = [to_wgs.transform(x, y) for x, y in pts]
    c = to_wgs.transform(*_centroid(pts))
    return {'area_m2': round(_area(pts) if area is None else area, 2),
            'coords': [[round(la, 7), round(lo, 7)] for lo, la in lon_lat],
            'center': [round(c[1], 7), round(c[0], 7)]}


def _check_korea(layers):
    bad = [l['name'] for l in layers for p in l['polygons']
           if not (KOREA[0] <= p['center'][0] <= KOREA[1] and KOREA[2] <= p['center'][1] <= KOREA[3])]
    return f'좌표가 우리나라 범위 밖입니다 ({", ".join(sorted(set(bad)))}) - 좌표계를 확인하세요' if bad else ''


# ---------------------------------------------------------------------------
# DXF
# ---------------------------------------------------------------------------

def read_dxf(data, epsg):
    import ezdxf
    from ezdxf import path as dxf_path
    if str(epsg) not in CRS_CHOICES:
        raise GisError(f'좌표계를 고르세요: {", ".join(CRS_CHOICES)}')
    tmp = tempfile.NamedTemporaryFile(suffix='.dxf', delete=False)
    try:
        tmp.write(data)
        tmp.close()
        try:
            doc = ezdxf.readfile(tmp.name)                 # $DWGCODEPAGE(ANSI_949 등)로 한글 레이어 이름 해석
        except (IOError, ezdxf.DXFStructureError) as e:
            raise GisError(f'DXF 파일을 읽지 못했습니다: {e}')
    finally:
        os.unlink(tmp.name)
    to_wgs = Transformer.from_crs(f'EPSG:{epsg}', 'EPSG:4326', always_xy=True)
    layers, open_count = {}, {}

    def walk(entities, depth=0):
        for e in entities:
            t = e.dxftype()
            if t == 'INSERT' and depth < 4:
                walk(e.virtual_entities(), depth + 1)
            elif t in ('LWPOLYLINE', 'POLYLINE'):
                lay = e.dxf.layer
                if t == 'POLYLINE' and not e.is_2d_polyline:
                    continue
                if not e.closed:
                    open_count[lay] = open_count.get(lay, 0) + 1
                    continue
                pts = [(v.x, v.y) for v in dxf_path.make_path(e).flattening(0.001)]
                if len(pts) > 1 and pts[0] == pts[-1]:
                    pts = pts[:-1]
                if len(pts) >= 3:
                    layers.setdefault(lay, []).append(_poly(pts, to_wgs))

    walk(doc.modelspace())
    out = [{'name': k, 'polygons': sorted(v, key=lambda p: -p['area_m2']), 'open': open_count.get(k, 0)}
           for k, v in layers.items()]
    out += [{'name': k, 'polygons': [], 'open': n} for k, n in open_count.items() if k not in layers]
    if not any(l['polygons'] for l in out):
        raise GisError('닫힌 폴리라인이 없습니다. 경계를 닫힌 폴리라인(PLINE + 닫기)으로 그려 주세요.')
    return {'kind': 'dxf', 'crs': CRS_CHOICES[str(epsg)], 'layers': out, 'warn': _check_korea(out)}


# ---------------------------------------------------------------------------
# SHP (zip)
# ---------------------------------------------------------------------------

def read_shp_zip(data, epsg=None):
    import shapefile
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise GisError('SHP 는 .shp·.shx·.dbf·.prj 를 zip 하나로 묶어 올려 주세요.')
    names = {os.path.basename(n).lower(): n for n in z.namelist() if not n.endswith('/')}
    stems = sorted({n[:-4] for n in names if n.endswith('.shp')})
    if not stems:
        raise GisError('zip 안에 .shp 파일이 없습니다.')
    layers, crs_names = [], set()
    for stem in stems:
        def part(ext):
            n = names.get(stem + ext)
            return io.BytesIO(z.read(n)) if n else None
        if part('.shx') is None or part('.dbf') is None:
            raise GisError(f'{stem}: .shx·.dbf 파일도 함께 넣어 주세요.')
        prj = names.get(stem + '.prj')
        if prj:
            crs = CRS.from_wkt(z.read(prj).decode('utf-8', 'replace'))
        elif epsg and str(epsg) in CRS_CHOICES:
            crs = CRS.from_epsg(int(epsg))
        else:
            raise GisError(f'{stem}: .prj(좌표계) 파일이 없습니다. 좌표계를 고르거나 .prj 를 함께 넣어 주세요.')
        crs_names.add(crs.name)
        to_wgs = Transformer.from_crs(crs, 'EPSG:4326', always_xy=True)
        geod = Geod(ellps='GRS80') if crs.is_geographic else None
        r = shapefile.Reader(shp=part('.shp'), shx=part('.shx'), dbf=part('.dbf'), encoding='cp949')
        fields = [f[0] for f in r.fields[1:]]
        polys = []
        for sr in r.iterShapeRecords():
            sh = sr.shape
            if sh.shapeType not in (shapefile.POLYGON, shapefile.POLYGONZ, shapefile.POLYGONM):
                continue
            ends = list(sh.parts[1:]) + [len(sh.points)]
            for i, (a, b) in enumerate(zip(sh.parts, ends)):
                pts = [tuple(p[:2]) for p in sh.points[a:b]]
                if len(pts) > 1 and pts[0] == pts[-1]:
                    pts = pts[:-1]
                if len(pts) < 3:
                    continue
                area = abs(geod.polygon_area_perimeter([p[0] for p in pts], [p[1] for p in pts])[0]) if geod else None
                p = _poly(pts, to_wgs, area)
                p['attrs'] = {k: (str(v) if v is not None else '') for k, v in zip(fields, sr.record)}
                polys.append(p)
        layers.append({'name': stem, 'polygons': sorted(polys, key=lambda p: -p['area_m2']), 'open': 0})
    return {'kind': 'shp', 'crs': ' / '.join(sorted(crs_names)), 'layers': layers, 'warn': _check_korea(layers)}


def read_file(filename, data, epsg=None):
    ext = os.path.splitext(filename.lower())[1]
    if ext == '.dxf':
        return read_dxf(data, epsg)
    if ext == '.zip':
        return read_shp_zip(data, epsg)
    if ext == '.dwg':
        raise GisError('DWG 는 읽을 수 없습니다. CAD 에서 DXF 로 저장(SAVEAS → DXF)해 올려 주세요.')
    raise GisError('DXF 또는 SHP(zip) 파일을 올려 주세요.')
