"""홍수량·통수능 웹앱 서버 (FastAPI)

  GET  /api/example        가상 예제 입력 (tools/make_synthetic_example.py 로 만든 임의 값)
  POST /api/run            {case, section} -> HEC-1 홍수량 산정 + 지점·빈도별 통수능 검토
  POST /api/channel        {section, Q} -> Manning 등류 검토 (HEC-1 없이 즉시)
  POST /api/gis            도면(DXF·SHP zip) -> 레이어별 경계(WGS84)·면적
  GET  /                   대시보드 화면
"""
import hashlib
import json
import os
import sys
import threading
from collections import OrderedDict

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import channel  # noqa: E402
import gis  # noqa: E402
import hec1_engine  # noqa: E402

app = FastAPI(title='홍수량·통수능 검토 웹앱')
STATIC = os.path.join(ROOT, 'app', 'static')
app.mount('/static', StaticFiles(directory=STATIC), name='static')


@app.middleware('http')
async def no_stale_cache(request, call_next):
    """화면 파일을 고친 뒤 브라우저가 예전 파일을 쓰지 않도록 (매번 서버에 변경 여부 확인)"""
    resp = await call_next(request)
    if not request.url.path.startswith('/api/'):
        resp.headers['Cache-Control'] = 'no-cache'
    return resp

_cache = OrderedDict()               # 같은 입력은 다시 돌리지 않음 (시나리오 비교 때 빠르게)
_lock = threading.Lock()
CACHE_MAX = 30


def _section(sec):
    try:
        s = {'shape': sec['shape'], 'n': float(sec['n']), 'slope': float(sec['slope'])}
        if s['shape'] == 'circ':
            s['diameter'] = float(sec['diameter'])
            s['depth_ratio'] = float(sec.get('depth_ratio') or 0.8)
        else:
            s['width'] = float(sec['width'])
            s['height'] = float(sec['height'])
            s['side'] = float(sec.get('side') or 0)
            s['freeboard_mode'] = sec.get('freeboard_mode', 'kds')
            s['freeboard'] = float(sec.get('freeboard') or 0)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(400, f'수로 단면 입력 오류: {e}')
    if s['n'] <= 0 or s['slope'] <= 0:
        raise HTTPException(400, '조도계수와 수로경사는 0보다 커야 합니다.')
    return s


def channel_view(sec, Q):
    r = channel.check(sec, Q)
    r['outline'] = channel.section_outline(sec, r['depth'])
    return r


@app.get('/')
def index():
    return FileResponse(os.path.join(STATIC, 'index.html'))


@app.get('/api/example')
def example():
    with open(os.path.join(ROOT, 'examples', 'example_case.json'), encoding='utf-8') as f:
        return json.load(f)


@app.post('/api/run')
def run(body: dict):
    case = body.get('case') or {}
    key = hashlib.sha1(json.dumps(case, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    with _lock:
        res = _cache.get(key)
    if res is None:
        try:
            res = hec1_engine.run(case, log=lambda *a: None)
        except hec1_engine.InputError as e:
            raise HTTPException(400, str(e))
        except (KeyError, TypeError) as e:
            raise HTTPException(400, f'입력 형식 오류: {e}')
        with _lock:
            _cache[key] = res
            while len(_cache) > CACHE_MAX:
                _cache.popitem(last=False)
        cached = False
    else:
        cached = True
    out = dict(res, cached=cached)
    if body.get('section'):
        sec = _section(body['section'])
        out['channel'] = {p['name']: {str(T): channel.check(sec, v['peak']) for T, v in p['byT'].items()}
                          for p in res['points']}
        out['rating'] = channel.rating_curve(sec)
    return out


@app.post('/api/channel')
def check_channel(body: dict):
    sec = _section(body.get('section') or {})
    try:
        Q = float(body['Q'])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, '설계홍수량 Q 가 필요합니다.')
    return dict(channel_view(sec, Q), rating=channel.rating_curve(sec))


GIS_MAX = 20 * 1024 * 1024


@app.get('/api/config')
def config():
    """화면 설정. 카카오맵 JavaScript 키는 서버 환경변수 KAKAO_JS_KEY (카카오 SDK 는 브라우저가 키로 직접 불러오므로 화면에 전달.
    JavaScript 키는 등록한 사이트 도메인에서만 동작하는 공개용 키)"""
    return {'kakao_js_key': os.environ.get('KAKAO_JS_KEY', '') or _key_file('kakao_key.txt')}


def _key_file(name):
    """프로젝트 폴더의 키 파일 (# 로 시작하는 줄은 설명). 저장소·배포 이미지에는 넣지 않는다(.gitignore·.dockerignore)."""
    try:
        with open(os.path.join(ROOT, name), encoding='utf-8-sig') as f:
            return next((l.strip() for l in f if l.strip() and not l.lstrip().startswith('#')), '')
    except OSError:
        return ''


@app.get('/api/gis/crs')
def gis_crs():
    return gis.CRS_CHOICES


@app.post('/api/gis')
def read_gis(file: UploadFile = File(...), epsg: str = Form('')):
    data = file.file.read(GIS_MAX + 1)
    if len(data) > GIS_MAX:
        raise HTTPException(400, '도면 파일은 20MB 까지 올릴 수 있습니다. 경계 레이어만 남겨 저장해 주세요.')
    try:
        return gis.read_file(file.filename or '', data, epsg or None)
    except gis.GisError as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- 자동 추정 (WAMIS 중첩 · CN · 지역빈도 강우)
import wamis  # noqa: E402
from pyproj import Transformer  # noqa: E402

DATA = os.path.join(ROOT, 'engine', 'data')
COVER_MIN = 95.0                     # 중첩 면적이 유역의 95 % 미만이면 'WAMIS 자료 범위 밖' (2026-11-09 확정)
_wamis_index = {'dir': None, 'files': []}


def wamis_dir():
    """WAMIS 유출곡선지수 Shape 폴더: 환경변수 WAMIS_DIR 또는 wamis_dir.txt (저장소에는 넣지 않음)"""
    return os.environ.get('WAMIS_DIR', '') or _key_file('wamis_dir.txt')


def wamis_files():
    d = wamis_dir()
    if not d or not os.path.isdir(d):
        return []
    if _wamis_index['dir'] != d:
        _wamis_index.update(dir=d, files=wamis.index_files(d))
    return _wamis_index['files']


def cn_names():
    import csv
    with open(os.path.join(DATA, 'cn_l2.csv'), encoding='utf-8-sig') as f:
        return {int(r['L2_CODE']): (r['중분류'], r['대분류']) for r in csv.DictReader(f)}


@app.get('/api/wamis/status')
def wamis_status():
    fs = wamis_files()
    return {'available': bool(fs), 'files': len(fs), 'dir_set': bool(wamis_dir())}


@app.post('/api/wamis/overlay')
def wamis_overlay(body: dict):
    """{polygons: [[[위도, 경도], ...], ...]} (한 지점·단계의 경계) -> (L2_CODE, 토양군) 면적, 덮음 비율"""
    polys = body.get('polygons') or []
    if not polys:
        raise HTTPException(400, '경계 폴리곤이 없습니다.')
    to_m = Transformer.from_crs('EPSG:4326', 'EPSG:5187', always_xy=True).transform
    g = wamis.union_polygons([[to_m(lo, la) for la, lo in p] for p in polys])
    fs = wamis_files()
    if not fs:
        return {'in_range': False, 'cover': 0.0, 'area': g.area, 'rows': [], 'file': None,
                'note': 'WAMIS 자료 폴더가 지정되지 않았습니다 (wamis_dir.txt 또는 환경변수 WAMIS_DIR).'}
    ov = wamis.overlay(g, fs)
    names = cn_names()
    rows = [{'l2': int(l2) if l2.isdigit() else l2, 'name': names.get(int(l2), (l2, ''))[0] if l2.isdigit() else l2,
             'hg': hg, 'area': round(a, 2)} for (l2, hg), a in sorted(ov['areas'].items())]
    cover = ov['covered'] / g.area * 100 if g.area else 0.0
    return {'in_range': cover >= COVER_MIN, 'cover': round(cover, 1), 'area': round(g.area, 1), 'rows': rows,
            'file': os.path.basename(ov['file']) if ov['file'] else None}


@app.get('/api/cn/table')
def cn_table():
    import csv
    with open(os.path.join(DATA, 'cn_l2.csv'), encoding='utf-8-sig') as f:
        return [{'l2': int(r['L2_CODE']), 'name': r['중분류'], 'major': r['대분류'],
                 'cn': {g: float(r[g]) for g in 'ABCD'}} for r in csv.DictReader(f)]


@app.post('/api/cn')
def cn_calc(body: dict):
    """{rows: [{l2, hg, area}]} -> CNⅢ (합성 CNⅡ→CNⅢ, 논은 CNⅡ=79 그대로)"""
    areas = {}
    for r in body.get('rows') or []:
        try:
            a = float(r['area'])
        except (KeyError, TypeError, ValueError):
            continue
        if a > 0:
            k = (str(r['l2']), str(r['hg']))
            areas[k] = areas.get(k, 0.0) + a
    c, miss = wamis.composite_cn3(areas, wamis.load_cn_table())
    if c is None:
        raise HTTPException(400, '면적이 있는 토지피복이 없습니다.')
    return {'cn': round(c, 2), 'missing': [{'l2': k[0], 'hg': k[1], 'area': a} for k, a in miss.items()]}


@app.get('/api/regional')
def regional():
    with open(os.path.join(DATA, 'regional_idf.json'), encoding='utf-8') as f:
        return json.load(f)


@app.get('/api/demo/boundary')
def demo_boundary():
    return FileResponse(os.path.join(ROOT, 'examples', 'demo_daegu.dxf'), filename='demo_daegu.dxf')


# ---------------------------------------------------------------- 시연 사례 (실제 과업 자료, 로컬 전용) · 검증 결과
DEMO_FILE = '시연사례.json'


def demo_path():
    """시연 사례 폴더: 환경변수 DEMO_DIR 또는 demo_dir.txt (저장소·배포 이미지에는 넣지 않음). 과업명·지번은 파일에 없다."""
    d = os.environ.get('DEMO_DIR', '') or _key_file('demo_dir.txt')
    p = os.path.join(d, DEMO_FILE) if d else ''
    return p if p and os.path.isfile(p) else ''


def _demo():
    with open(demo_path(), encoding='utf-8') as f:
        return json.load(f)


@app.get('/api/demo/status')
def demo_status():
    if not demo_path():
        return {'available': False}
    d = _demo()
    return {'available': True, 'title': d['title'], 'basins': list(d['basins'])}


@app.get('/api/demo/case')
def demo_case(basin: str):
    if not demo_path():
        raise HTTPException(404, '시연 사례 파일이 없습니다 (demo_dir.txt 또는 환경변수 DEMO_DIR).')
    d = _demo()
    if basin not in d['basins']:
        raise HTTPException(404, f'시연 사례에 {basin} 이 없습니다.')
    return dict(d['basins'][basin], title=d['title'], station=d['station'], note=d['note'], basin=basin)


@app.get('/api/validation')
def validation():
    """저장소의 익명 요약표 (사례ID·유역 순번·관측소·오차 지표만)"""
    import csv
    out = {}
    for key, name in (('rows', 'summary_anon.csv'), ('decomp', 'decomp_anon.csv')):
        p = os.path.join(ROOT, 'validation', name)
        if os.path.isfile(p):
            with open(p, encoding='utf-8-sig') as f:
                out[key] = list(csv.DictReader(f))
    if 'rows' not in out:
        raise HTTPException(404, '검증 요약표(validation/summary_anon.csv)가 없습니다.')
    return out
