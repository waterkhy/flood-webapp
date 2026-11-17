"""HEC-1 홍수량 산정 엔진 (입력값 직접 지정 방식)

실무 프로그램(재해영향평가 도구상자 flood_runner.py)의 실행 흐름을 그대로 쓴다.
    DATA.DAT 작성 -> YR-Text.exe -> clark-scs.exe -> HEC1.EXE (빈도 x 24시간 파일) -> result.exe
    -> 임계지속기간 동률 정밀검토 -> 빈도별 임계지속기간 단일 산정(HEC-1, 수문곡선 전체 출력)

Windows 에서는 exe 를 바로, 그 밖(리눅스 서버)에서는 wine 으로 실행한다.
계산간격 Δt 는 10분(기본) 또는 5분. clark-scs 는 4분 이하에서 멈춘다(2026-11-07 시험).
Clark 제한조건(Tc ≥ 1.03Δt, K ≥ 0.52Δt)을 만족하지 않아도 계산은 하고 결과에 경고로 남긴다.
"""
import os
import re
import shutil
import subprocess
import tempfile
import time

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin')
CLARK_EXES = {'2020': 'clark-scs.exe', '2025': 'clark-scs-2025.exe'}
HOURS = list(range(1, 25))          # 시간 파일 01~24 (파일당 지속기간 60/Δt 개)
DT = 10                              # 기본 계산간격(분)
DT_CHOICES = (10, 5)
AREA_ND = 6                          # DATA.DAT 면적 소수 자리 (㎢)
TC_METHODS = {1: 'Kirpich', 2: 'Rziha', 3: 'Kraven(I)', 4: 'Kraven(II)', 5: '연속형 Kraven'}
R_METHODS = {1: 'Sabol', 2: 'ALPHA', 3: 'Linsley'}
SPECIFIC_RANGE = (25.0, 35.0)        # 실무지침 Ⅲ-4.2.2 라. 해설(5) 비홍수량 적정범위 (㎥/s/㎢)
CLARK_TC_MIN, CLARK_K_MIN = 1.03, 0.52   # 실무지침 Ⅲ-4.2.2 다. 해설(3) Tc ≥ 1.03Δt, K ≥ 0.52Δt


class InputError(Exception):
    pass


# ---------------------------------------------------------------------------
# 입력 검사
# ---------------------------------------------------------------------------

def _f(v, what, lo=None, hi=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f'{what}: 숫자가 아닙니다 ({v!r})')
    if lo is not None and x < lo or hi is not None and x > hi:
        raise InputError(f'{what}: {lo}~{hi} 범위를 벗어났습니다 ({x:g})')
    return x


def normalize(case):
    """웹 입력(JSON) -> 엔진 cfg. 잘못된 값은 InputError"""
    freqs = sorted({int(_f(T, '재현기간', 1, 999)) for T in case['freqs']})
    if not freqs:
        raise InputError('재현기간을 하나 이상 고르세요.')
    base = int(case.get('base') or (50 if 50 in freqs else freqs[-1]))
    if base not in freqs:
        raise InputError(f'기준빈도 {base}년이 재현기간 목록에 없습니다.')
    idf = case['idf']
    kind = idf.get('kind', 'general')
    split = idf.get('split') or None
    if split is not None:
        split = int(_f(split, '구분기간(분)', 60, 1440))
        if split % 60:
            raise InputError('구분기간은 60분 단위입니다 (clark-scs 가 시간 단위로 읽음).')
    rows = {}
    for T in freqs:
        r = idf['rows'].get(str(T)) or idf['rows'].get(T)
        if not r:
            raise InputError(f'강우강도식에 {T}년 계수가 없습니다.')
        if kind == 'poly':
            c = [_f(x, f'{T}년 계수') for x in r['short']]
            rows[T] = {'short': c + [0.0] * (7 - len(c)), 'long': None}
        else:
            s = [_f(x, f'{T}년 단기 계수') for x in r['short']]
            lg = [_f(x, f'{T}년 장기 계수') for x in r['long']] if split and r.get('long') else None
            if split and lg is None:
                raise InputError(f'{T}년 장기 계수가 없습니다 (구분기간식).')
            rows[T] = {'short': s, 'long': lg}
    huff = case['huff']
    q = int(_f(huff.get('quartile') or HUFF_DEFAULT_Q, 'Huff 분위', 1, 4))      # 비어 있으면 3분위 (실무지침 기본)
    coeffs = [[_f(x, f'Huff {i + 1}분위 계수') for x in c] for i, c in enumerate(huff['coeffs'])]
    if len(coeffs) != 4 or any(len(c) != 7 for c in coeffs):
        raise InputError('Huff 계수는 4개 분위 x 7개 (6차 다항식) 입니다.')
    bad = huff_curve_check(coeffs[q - 1])
    if bad:
        raise InputError(f'Huff {q}분위 누가곡선 이상: {bad}. 계수 자릿수(반올림)를 확인하세요.')
    pts = []
    for i, p in enumerate(case['points']):
        nm = str(p.get('name') or f'지점{i + 1}')
        pts.append({'name': nm, 'id4': f'P{i + 1:02d}', 'id6': f'PNT{i + 1:03d}',
                    'cn': _f(p['cn'], f'{nm} CN', 30, 100),
                    'area': _f(p['area'], f'{nm} 면적(㎢)', 1e-5, 9999),
                    'slope': _f(p['slope'], f'{nm} 등가경사', 1e-5, 10),
                    'length': _f(p['length'], f'{nm} 유로연장(km)', 1e-3, 999),
                    'inflow': int(round(_f(p.get('inflow', 0) or 0, f'{nm} 유입시간', 0, 600))),
                    'tc': int(p.get('tc', 5)), 'rm': int(p.get('rm', 1))})
        if pts[-1]['tc'] not in TC_METHODS or pts[-1]['rm'] not in R_METHODS:
            raise InputError(f'{nm}: 도달시간 공식 1~5, 저류상수 공식 1~3')
    if not 1 <= len(pts) <= 6:
        raise InputError('산정지점은 1~6개입니다.')
    clark = str(case.get('clark', 'auto'))
    if clark == 'auto':
        neg = [p for p in pts if p['rm'] == 1 and sabol_negative(p)]
        clark = '2025' if neg else '2020'
    if clark not in CLARK_EXES:
        raise InputError(f'clark-scs 버전: auto / 2020 / 2025 ({clark})')
    dt = int(_f(case.get('dt', DT), '계산간격(분)'))
    if dt not in DT_CHOICES:
        raise InputError(f'계산간격은 10분 또는 5분입니다 ({dt}분). clark-scs 는 4분 이하에서 실행되지 않습니다.')
    return {'title': str(case.get('title') or 'WebApp')[:30], 'freqs': freqs, 'base': base, 'dt': dt,
            'ttac': bool(case.get('ttac')),
            'idf': {'kind': kind, 'split': split, 'rows': rows},
            'huff': {'quartile': q, 'coeffs': coeffs}, 'points': pts, 'clark': clark}


def sabol_negative(p):
    """Sabol 저류상수 분모 1.46 - 0.0867 L²/A <= 0 (발산) 이면 True"""
    A, L = round(p['area'], AREA_ND), round(p['length'], 3)
    return 1.46 - 0.0867 * L * L / A <= 0


# ---------------------------------------------------------------------------
# DATA.DAT (flood_runner.build_data_dat 과 같은 양식)
# ---------------------------------------------------------------------------

HUFF_DEFAULT_Q = 3


def huff_curve_check(c, lo=-5.0, hi=105.0, tol=3.0):
    """Huff 6차 회귀식(오름차순 계수, x·y 는 %) 누가곡선이 lo~hi % 안이고 감소 구간이 tol %p 이하인지.
    과업 DATA.DAT 에서 고차 계수를 고정 소수 9자리로 써서 곡선이 400 % 를 넘은 사례가 있었다 (2026-11-09 확인).
    허용치는 내가 정함: WAMIS 공식 지역 계수(7개 관측소 지역 × 4분위)도 회귀식 특성상 최소 −4.6 %, 최대 101.3 %,
    감소 2.3 %p 까지 나와서 그보다 조금 넓게. 문제 없으면 '' , 있으면 설명"""
    v = [sum(ci * x ** k for k, ci in enumerate(c)) for x in range(101)]
    msgs = []
    if min(v) < lo or max(v) > hi:
        msgs.append(f'값 범위 {min(v):.1f}~{max(v):.1f} %')
    drop = max([v[k] - v[k + 1] for k in range(100)] + [0.0])
    if drop > tol:
        msgs.append(f'감소 구간 {drop:.1f} %p')
    return ', '.join(msgs)


def _line(text, comment, width=86):
    pad = width - len(text.encode('cp949', 'replace'))
    return text + ' ' * max(pad, 1) + '!' + comment


def _g(v):
    """계수 표기. 유효숫자 10자리로 원래 값이 그대로 나오면 그 표기(예전과 같음),
    아니면 반올림 없이 원래 값을 되살리는 가장 짧은 표기(repr)"""
    s = f'{v:.10G}'
    return s if float(s) == v else repr(float(v)).upper()


def data_area(a):
    return f'{a:10.{AREA_ND}f}' if a < 1000 else f'{a:10.3f}'


def ba_field(a):
    """HEC-1 BA 칸(6자리)에 들어가는 가장 정밀한 표기 (0.001558 -> '.00156')"""
    for nd in range(5, -1, -1):
        s = f'{a:.{nd}f}'
        if s.startswith('0.'):
            s = s[1:]
        if len(s) <= 6:
            return s.rjust(6)
    return f'{a:6.0f}'


def build_data_dat(cfg):
    pts, idf = cfg['points'], cfg['idf']
    L = [_line(f'{cfg["title"]}', '사업명'),
         _line(str(len(pts)), '산정지점 갯수'),
         _line('1', '1=Clark, 2=S.C.S'),
         _line(str(cfg['dt']), '계산간격(DT,분)'),
         _line(str(len(cfg['freqs'])), '산정빈도수'),
         _line(' '.join(f'{T:03d}' for T in cfg['freqs']), '산정빈도'),
         _line(str(cfg['freqs'].index(cfg['base']) + 1), '기준빈도'),
         _line(''.join(f'{p["cn"]:10.2f}' for p in pts), 'CN(Ⅲ)값'),
         _line(''.join(data_area(p['area']) for p in pts), '유역면적(km^2)'),
         _line(''.join(f'{p["slope"]:10.4f}' for p in pts), '등가경사'),
         _line(''.join(f'{p["length"]:10.3f}' for p in pts), '유로장(km)'),
         _line(''.join(f'{p["inflow"]:10d}' for p in pts), '유입시간(min)'),
         _line(''.join(f'{p["tc"]:10d}' for p in pts),
               'Kirpich-1, Rziha-2, Kraven(I)-3, Kraven(II)-4, 연속형Kraven-5'),
         _line(''.join(f'{p["rm"]:10d}' for p in pts), '저류상수 Sabol-1, ALPHA-2, Linsley-3'),
         _line(''.join('    ' + f'{p["id4"][:4]:<4}' for p in pts), '산정지점명'),
         _line(str(cfg['huff']['quartile']), 'Huff 분위'),
         'Huff 회귀곡선 계수']
    for q, c in enumerate(cfg['huff']['coeffs'], 1):
        L.append(','.join(_g(x) for x in c) + f'      !{q}분위')
    split_hr = int(idf['split'] // 60) if idf['split'] else 24
    L.append(f'{split_hr}              \t: 단,장기 구분시간')
    typ = 6 if idf['kind'] == 'poly' else 4
    for part in ('short', 'long'):
        for T in cfg['freqs']:
            r = idf['rows'][T]
            v = r[part] if r[part] is not None else r['short']
            v = list(v) + [0.0] * (7 - len(v))
            L.append(' '.join(f'{x:10.5f}' if typ == 4 else f'{_g(x):>16}' for x in v) + f'   {typ}')
    L.append('  '.join(f'{h:02d}' for h in HOURS))
    return '\r\n'.join(L) + '\r\n'


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


def _exec(exe, folder, *args, timeout=120):
    cmd = [os.path.join(folder, exe), *args]
    env = None
    if os.name != 'nt':                         # 리눅스 서버: wine 으로 32비트 Windows 콘솔 프로그램 실행
        cmd = ['wine', exe, *args]
        env = dict(os.environ, WINEDEBUG='-all')
    r = subprocess.run(cmd, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout, creationflags=_NO_WINDOW, env=env)
    return r.returncode, r.stdout.decode('cp949', 'replace')


def _copy(folder, names):
    for dst, src in names:
        shutil.copyfile(os.path.join(BIN, src), os.path.join(folder, dst))


def _check_out(path):
    try:
        with open(path, encoding='cp949', errors='replace') as f:
            txt = f.read()
    except OSError:
        return False
    return 'RUNOFF SUMMARY' in txt and '*** ERROR' not in txt.upper()


_BA_RE = re.compile(r'^BA[^\r\n]*', re.M)


def patch_ba(folder, runs, pts):
    """clark-scs 는 BA 를 소수 3자리로만 쓴다 -> 지점별 실제 면적을 6자리 최대 정밀도로"""
    for r in runs:
        p = os.path.join(folder, r)
        with open(p, encoding='cp949', errors='replace', newline='') as f:
            src = f.read()
        n = len(_BA_RE.findall(src))
        if not n or n % len(pts):
            raise InputError(f'{r}: BA 줄 수({n})가 산정지점 수({len(pts)})의 배수가 아닙니다.')
        per = n // len(pts)
        it = iter(range(n))
        src = _BA_RE.sub(lambda m: 'BA' + ba_field(pts[next(it) // per]['area']), src)
        with open(p, 'w', encoding='cp949', errors='replace', newline='') as f:
            f.write(src)


_UC_RE = re.compile(r'^UC(\s*)([\d.]+)(\s+)([\d.]+)', re.M)
TTAC_ADD = 10 / 60     # 실무지침 Ⅲ-4.2.2 다. 해설 (10) Ttac = Tc + 10/60 (hr), PDF 155쪽 수식 확인


def patch_ttac(folder, runs):
    """시간-면적 곡선용 조정 도달시간: UC 카드 Tc 에 10분을 더한다. 저류상수 K 는 clark-scs 값 그대로"""
    for r in runs:
        p = os.path.join(folder, r)
        with open(p, encoding='cp949', errors='replace', newline='') as f:
            src = f.read()
        src = _UC_RE.sub(lambda m: 'UC' + f'{float(m.group(2)) + TTAC_ADD:6.3f}' + m.group(3) + m.group(4), src)
        with open(p, 'w', encoding='cp949', errors='replace', newline='') as f:
            f.write(src)


def parse_final_output(path, n, nf):
    """Final_output.DAT -> {'peak': [지점][빈도], 'dur': [..], 'table': [{지속기간: [빈도별]}]}"""
    with open(path, encoding='cp949', errors='replace') as f:
        lines = [l.rstrip() for l in f]
    num = re.compile(r'-?\d+\.?\d*')
    head, i = [], 1
    while i < len(lines) and not lines[i].strip().startswith('='):
        if lines[i].strip():
            head.append(lines[i])
        i += 1
    if len(head) < 2 * n:
        raise InputError('Final_output.DAT 형식 오류')
    peak = [[float(x) for x in num.findall(head[2 * k])[-nf:]] for k in range(n)]
    dur = [[int(float(x)) for x in num.findall(head[2 * k + 1])[-nf:]] for k in range(n)]
    tables, cur = [], None
    for l in lines[i:]:
        if 'Basin name' in l:
            cur = {}
            tables.append(cur)
            continue
        vals = num.findall(l)
        if cur is not None and len(vals) == nf + 1 and re.match(r'^\s*\d+\s', l):
            cur[int(vals[0])] = [float(x) for x in vals[1:]]
    if len(tables) != n:
        raise InputError('Final_output.DAT 지점 수가 입력과 다릅니다.')
    return {'peak': peak, 'dur': dur, 'table': tables}


def _summary_peaks(out_path):
    with open(out_path, encoding='cp949', errors='replace') as f:
        txt = f.read()
    i = txt.find('RUNOFF SUMMARY')
    if i < 0:
        return None
    L = txt[i:].splitlines()
    res = []
    for j, l in enumerate(L[:-1]):
        if 'HYDROGRAPH AT' in l:
            nums = re.findall(r'-?\d*\.\d+|-?\d+\.', L[j + 1])
            res.append(float(nums[-6]))
    return res


def resolve_ties(cfg, folder, res):
    """첨두홍수량이 0.01㎥/s 단위로 같은 지속기간이 여럿이면 BA 를 키워 HEC-1 재산정 -> 진짜 최대 채택
    (flood_runner.resolve_ties 와 같은 방법. 같으면 긴 지속기간)"""
    pts, freqs = cfg['points'], cfg['freqs']
    need = {}
    for k, tab in enumerate(res['table']):
        for j in range(len(freqs)):
            mx = max(v[j] for v in tab.values())
            ties = [d for d in sorted(tab) if abs(tab[d][j] - mx) < 1e-9]
            if len(ties) > 1:
                need[(k, j)] = ties
    res['ties'] = []
    if not need:
        return
    area = max(p['area'] for p in pts)
    scale = next(s for s in (1000, 100, 10, 1) if area * s <= 9999)
    work = os.path.join(folder, 'ties')
    os.makedirs(work, exist_ok=True)
    _copy(work, [('HEC1.EXE', 'HEC1.EXE')])
    dt = cfg['dt']
    per = 60 // dt
    files = {(freqs[j], _slot(d, dt)[0]) for (k, j), ds in need.items() for d in ds}
    peaks = {}
    for T, h in sorted(files):
        name = f'{T:03d}-{h:02d}'
        with open(os.path.join(folder, name + '.dat'), encoding='cp949', errors='replace') as f:
            src = f.read()
        sc = re.sub(r'^BA\s*([\d.]+)', lambda m: 'BA' + ba_field(float(m.group(1)) * scale), src, flags=re.M)
        with open(os.path.join(work, name + '.dat'), 'w', encoding='cp949', newline='') as f:
            f.write(sc)
        _exec('HEC1.EXE', work, name + '.dat')
        pk = _summary_peaks(os.path.join(work, name + '.OUT'))
        if not pk or len(pk) < len(pts) * per:
            return
        peaks[(T, h)] = [v / scale for v in pk]
    for (k, j), ds in sorted(need.items()):
        T = freqs[j]
        vals = {}
        for d in ds:
            h, g = _slot(d, dt)
            vals[d] = peaks[(T, h)][k * per + g - 1]
        best = max(vals.values())
        pick = max(d for d in ds if best - vals[d] <= best * 1e-7)
        res['ties'].append({'point': pts[k]['name'], 'T': T, 'old': res['dur'][k][j], 'pick': pick})
        res['dur'][k][j] = pick


def _slot(d, dt):
    """지속기간 d(분) -> (시간 파일 번호 h, 그 파일 안의 순번 g). 파일 하나에 지속기간 60/Δt 개"""
    h = (d - 1) // 60 + 1
    return h, (d - (h - 1) * 60) // dt


def _parse_run_dat(path):
    with open(path, encoding='cp949', errors='replace') as f:
        lines = [l.rstrip('\r\n') for l in f]
    it = next(l for l in lines if l.startswith('IT'))
    gauges, blocks = {}, []
    cur_g = blk = None
    for l in lines:
        if l.startswith('PG'):
            cur_g = int(float(l[4:8]))
            gauges[cur_g] = [l]
        elif l.startswith('PC') and cur_g is not None:
            gauges[cur_g].append(l)
        elif l.startswith('KK'):
            cur_g = None
            blk = [l]
            blocks.append(blk)
        elif blk is not None and l[:2] in ('BA', 'LS', 'UC', 'UD', 'PT', 'PR', 'PW'):
            blk.append(l)
        else:
            cur_g = None if not l.startswith('PC') else cur_g
    return it, gauges, blocks


def build_single_dat(cfg, folder, T, durs):
    """지점별 임계지속기간으로 HEC-1 단일 산정 (VS/VV: 수문곡선 표 출력). flood_runner.build_single_dat 와 같음"""
    pts = cfg['points']
    names = [f'{p["id6"][:6]:>6}' for p in pts]
    L = [f'ID Project  {cfg["title"]} {T}yr', 'IM', 'IO     1       1']
    pgs, kks, it = [], [], None
    per = 60 // cfg['dt']
    for k, d in enumerate(durs):
        h, g = _slot(d, cfg['dt'])
        it, gauges, blocks = _parse_run_dat(os.path.join(folder, f'{T:03d}-{h:02d}.dat'))
        pg = gauges[g]
        pgs += ['PG' + names[k] + pg[0][8:]] + pg[1:]
        kk = ['*', 'KK' + names[k]]
        for l in blocks[k * per][1:]:
            kk.append(l[:2] + names[k] if l.startswith(('PT', 'PR')) else l)
        kks += kk
    L.append(it)
    L.append('VS' + names[0] + ''.join(f'{x.strip():>8}' for x in names[1:]))
    L.append('VV' + '  2.11' + '    2.11' * (len(pts) - 1))
    L += pgs + kks + ['*', 'ZZ']
    return '\r\n'.join(L) + '\r\n'


def read_hydrograph(out_path, npts, dt=DT):
    """HEC-1 OUT 의 VS 표 -> (시간[분], [지점별 유량]). flood_graphs.read_hydrograph 와 같은 시간축"""
    rows = {}
    pat = re.compile(r'^\s*(\d+)\s+\d+\s+[A-Z]{3}\s+\d{4}((?:\s+-?\d*\.\d+){%d})\s*$' % npts)
    on = False
    with open(out_path, encoding='cp949', errors='replace') as f:
        for line in f:
            if 'TABLE 1' in line and 'STATION' in line and line.startswith('1'):
                on = True
                continue
            m = pat.match(line) if on else None
            if m:
                rows[int(m.group(1))] = [float(x) for x in m.group(2).split()]
    if not rows:
        raise InputError(f'수문곡선 표를 찾지 못했습니다: {os.path.basename(out_path)}')
    pers = sorted(rows)
    times = [dt] + [(p + 1) * dt for p in pers]
    return times, [[0.0] + [rows[p][k] for p in pers] for k in range(npts)]


def read_uc(folder, T, npts, dt=DT):
    """지점별 (Tc, K) 시간 - clark-scs 가 쓴 UC 카드"""
    per = 60 // dt
    _it, _g, blocks = _parse_run_dat(os.path.join(folder, f'{T:03d}-01.dat'))
    res = []
    for k in range(npts):
        uc = next((l for l in blocks[k * per] if l.startswith('UC')), None)
        v = [float(x) for x in uc[2:].split()] if uc else [None, None]
        res.append((v[0], v[1] if len(v) > 1 else None))
    return res


def rain_series(folder, T, d, k, dt=DT):
    """임계지속기간 강우 주상도(Δt 강우량, mm) - 단일 산정 dat 의 PC 카드는 누가우량"""
    h, g = _slot(d, dt)
    _it, gauges, _b = _parse_run_dat(os.path.join(folder, f'{T:03d}-{h:02d}.dat'))
    pg = gauges[g]
    total = float(pg[0].split()[-1])                    # PG 카드 끝 = 총우량(mm)
    cum = []
    for l in pg[1:]:
        cum += [float(x) for x in re.findall(r'-?\d*\.\d+|-?\d+', l[2:])]
    if total and cum and cum[-1] <= 1.0 + 1e-6:          # 무차원 누가곡선이면 총우량을 곱함
        cum = [c * total for c in cum]
    inc = [round(c - (cum[i - 1] if i else 0.0), 3) for i, c in enumerate(cum)]
    return total, inc


def run(case, keep_dir=None, log=print):
    """case(웹 입력) -> 결과 dict. keep_dir 를 주면 그 폴더에 실행 파일을 남긴다."""
    t0 = time.time()
    cfg = normalize(case)
    pts, freqs = cfg['points'], cfg['freqs']
    folder = keep_dir or tempfile.mkdtemp(prefix='hec1_')
    os.makedirs(folder, exist_ok=True)
    try:
        _copy(folder, [('YR-Text.exe', 'YR-Text.exe'), ('clark-scs.exe', CLARK_EXES[cfg['clark']]),
                       ('HEC1.EXE', 'HEC1.EXE'), ('result.exe', 'result.exe')])
        with open(os.path.join(folder, 'DATA.DAT'), 'wb') as f:
            f.write(build_data_dat(cfg).encode('cp949', 'replace'))
        for exe in ('YR-Text.exe', 'clark-scs.exe'):
            rc, out = _exec(exe, folder)
            if rc:
                raise InputError(f'{exe} 실행 오류 (코드 {rc})\n{out[-500:]}')
        runs = [f'{T:03d}-{h:02d}.dat' for T in freqs for h in HOURS]
        miss = [r for r in runs if not os.path.isfile(os.path.join(folder, r))]
        if miss:
            raise InputError(f'clark-scs 가 HEC-1 입력파일을 만들지 못했습니다 ({len(miss)}개, 예: {miss[0]})')
        patch_ba(folder, runs, pts)
        uc_raw = read_uc(folder, freqs[0], len(pts), cfg['dt'])
        if cfg['ttac']:
            patch_ttac(folder, runs)
        log(f'HEC-1 {len(runs)}회 실행 (빈도 {len(freqs)} x 24시간 파일, 파일당 지속기간 {60 // cfg["dt"]}개)')
        bad = []
        for r in runs:
            _exec('HEC1.EXE', folder, r)
            if not _check_out(os.path.join(folder, r[:-4] + '.OUT')):
                bad.append(r)
        if bad:
            raise InputError(f'HEC-1 결과 오류 {len(bad)}개 (예: {bad[0]})')
        rc, out = _exec('result.exe', folder)
        fo = os.path.join(folder, 'Final_output.DAT')
        if rc or not os.path.isfile(fo):
            raise InputError(f'result.exe 실행 오류 (코드 {rc})')
        res = parse_final_output(fo, len(pts), len(freqs))
        resolve_ties(cfg, folder, res)
        uc = read_uc(folder, freqs[0], len(pts), cfg['dt'])
        hydro, rain = {}, {}
        sd = os.path.join(folder, 'single')
        os.makedirs(sd, exist_ok=True)
        _copy(sd, [('HEC1.EXE', 'HEC1.EXE')])
        for j, T in enumerate(freqs):
            durs = [res['dur'][k][j] for k in range(len(pts))]
            fn = f'S{T:03d}.dat'
            with open(os.path.join(sd, fn), 'wb') as f:
                f.write(build_single_dat(cfg, folder, T, durs).encode('cp949', 'replace'))
            _exec('HEC1.EXE', sd, fn)
            t, q = read_hydrograph(os.path.join(sd, f'S{T:03d}.OUT'), len(pts), cfg['dt'])
            hydro[T] = {'t': t, 'q': q}
            rain[T] = [dict(zip(('total', 'inc'), rain_series(folder, T, d, k, cfg['dt']))) for k, d in enumerate(durs)]
        return summarize(cfg, res, uc, hydro, rain, time.time() - t0, uc_raw)
    finally:
        if not keep_dir:
            shutil.rmtree(folder, ignore_errors=True)


def summarize(cfg, res, uc, hydro, rain, sec, uc_raw=None):
    pts, freqs, dt = cfg['points'], cfg['freqs'], cfg['dt']
    out_pts, warnings = [], []
    for k, p in enumerate(pts):
        tc, kk = uc[k]                                # HEC-1 에 넣은 값 (ttac 이면 Tc + 10분)
        tc0 = uc_raw[k][0] if uc_raw else tc          # clark-scs 가 산정한 도달시간
        byT = {}
        for j, T in enumerate(freqs):
            q, d = res['peak'][k][j], res['dur'][k][j]
            qs = hydro[T]['q'][k]
            ip = max(range(len(qs)), key=qs.__getitem__)
            vol = sum(qs) * dt * 60                           # 유출총량 ㎥ (임계지속기간 수문곡선)
            byT[T] = {'peak': q, 'dur': d, 'tpeak': hydro[T]['t'][ip], 'volume': round(vol, 1),
                      'specific': round(q / p['area'], 2), 'rain_total': rain[T][k]['total']}
        checks = {'tc': tc is not None and tc * 60 >= CLARK_TC_MIN * dt,
                  'k': kk is not None and kk * 60 >= CLARK_K_MIN * dt}
        # 실무지침 p.146 Clark 제한조건 - 계산은 그대로 하고 경고만 남긴다 (2026-11-07 사용자 결정)
        if not checks['tc']:
            hint = ' 또는 '.join(x for x, on in (('Δt 5분', dt > 5), ('조정 도달시간 T_tac 적용', not cfg['ttac'])) if on)
            warnings.append(f'{p["name"]}: Tc {tc * 60:.1f}분 < 1.03Δt ({CLARK_TC_MIN * dt:.1f}분) - Clark 제한조건 미충족'
                            + (f' ({hint} 검토)' if hint else ''))
        if not checks['k']:
            warnings.append(f'{p["name"]}: K {kk * 60:.1f}분 < 0.52Δt ({CLARK_K_MIN * dt:.1f}분) - Clark 제한조건 미충족')
        out_pts.append({'name': p['name'], 'area': p['area'], 'cn': p['cn'], 'length': p['length'],
                        'slope': p['slope'], 'tc_hr': tc, 'tc_raw_hr': tc0, 'k_hr': kk,
                        'velocity': round(p['length'] * 1000 / (tc0 * 3600), 3) if tc0 else None,
                        'byT': byT, 'checks': checks,
                        'crit_curve': {T: [res['table'][k][d][j] for d in sorted(res['table'][k])]
                                       for j, T in enumerate(freqs)}})
    durs = sorted(res['table'][0])
    return {'freqs': freqs, 'base': cfg['base'], 'clark': cfg['clark'], 'ttac': cfg['ttac'], 'dt': dt,
            'warnings': warnings, 'durations': durs,
            'points': out_pts, 'hydro': {T: hydro[T] for T in freqs},
            'rain': {T: [r['inc'] for r in rain[T]] for T in freqs},
            'ties': res.get('ties', []), 'elapsed': round(sec, 1),
            'range': SPECIFIC_RANGE}
