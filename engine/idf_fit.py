"""강우강도식 회귀·형상 검토·자동 선택 - 사용자 실무 프로그램 idf_maker.py(재해영향평가 도구상자)에서 옮김 (2026-11-09)

옮긴 범위: 기본 수치 함수, General(구분기간 없음/120·180분)·전대수 4~6차 회귀, evaluate(형상 검토), recommend(자동 선택).
계산은 원본과 같다 (한 줄도 바꾸지 않음). 원본 45~389행.
"""
import math
import re

# ---------------------------------------------------------------------------
# 기본 수치 함수 (순수 파이썬)
# ---------------------------------------------------------------------------

def linreg(x, y):
    """단순선형회귀 y = s*x + i. (기울기, 절편) 반환"""
    n = len(x)
    mx = sum(x) / n
    my = sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    s = sxy / sxx
    return s, my - s * mx


def lstsq(A, y):
    """Householder QR 최소제곱해 (다항식 회귀용, 수치안정)"""
    m, n = len(A), len(A[0])
    R = [row[:] for row in A]
    b = y[:]
    for k in range(n):
        norm = math.sqrt(sum(R[i][k] ** 2 for i in range(k, m)))
        if norm == 0:
            continue
        alpha = -norm if R[k][k] >= 0 else norm
        v = [0.0] * m
        v[k] = R[k][k] - alpha
        for i in range(k + 1, m):
            v[i] = R[i][k]
        vv = sum(vi * vi for vi in v[k:])
        if vv == 0:
            continue
        for j in range(k, n):
            f = 2 * sum(v[i] * R[i][j] for i in range(k, m)) / vv
            for i in range(k, m):
                R[i][j] -= f * v[i]
        f = 2 * sum(v[i] * b[i] for i in range(k, m)) / vv
        for i in range(k, m):
            b[i] -= f * v[i]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (b[i] - sum(R[i][j] * x[j] for j in range(i + 1, n))) / R[i][i]
    return x


def r2_adj(obs, fit, p=1):
    """결정계수. IDFCurve 와 동일하게 수정결정계수(설명변수 p개) 사용"""
    m = sum(obs) / len(obs)
    sst = sum((o - m) ** 2 for o in obs)
    sse = sum((o - f) ** 2 for o, f in zip(obs, fit))
    r2 = 1 - sse / sst
    n = len(obs)
    if n - p - 1 <= 0:
        return r2
    return 1 - (1 - r2) * (n - 1) / (n - p - 1)


# ---------------------------------------------------------------------------
# 강우강도식 정의 (t: 분, 전대수다항식만 t: 시간)
# ---------------------------------------------------------------------------

class Formula:
    """개별 재현기간에 대한 회귀식 하나"""

    def __init__(self, kind, params, lo=None, hi=None):
        self.kind = kind          # 'general' 또는 'poly'
        self.p = params           # dict
        self.lo, self.hi = lo, hi  # 적용 지속기간 범위(분) - 정보용

    def __call__(self, t):
        p = self.p
        k = self.kind
        if k == 'general':
            return p['a'] / (t ** p['n'] + p['b'])
        if k == 'poly':
            x = math.log(t / 60.0)
            return math.exp(sum(c * x ** i for i, c in enumerate(p['c'])))
        raise ValueError(k)


def _fit_rational(t, I, n, anchor=None):
    """I = a/(t^n + b)  ->  I*t^n = a - b*I  (IDFCurve 와 동일한 선형화)
    anchor=(t0, I0) 이면 직선이 그 점을 지나도록 제약 (식이 (t0, I0) 를 정확히 지남)"""
    X = [x ** n for x in t]
    Y = [v * x for v, x in zip(I, X)]
    if anchor is None:
        s, i = linreg(I, Y)
        return {'a': i, 'b': -s, 'n': n}
    t0, I0 = anchor
    Y0 = I0 * t0 ** n
    dI = [v - I0 for v in I]
    sxx = sum(d * d for d in dI)
    s = sum(d * (y - Y0) for d, y in zip(dI, Y)) / sxx if sxx else 0.0
    return {'a': Y0 - s * I0, 'b': -s, 'n': n}


def _sse(f, t, I):
    return sum((f(x) - v) ** 2 for x, v in zip(t, I))


# 화면 선택창은 이 순서대로 나오며 첫 항목이 기본 (2026-10-23 사용자 요청: idfcurve 먼저).
# 함수·명령줄 기본값(general_method='sse')은 그대로.
GENERAL_METHODS = {
    'idfcurve': 'n: 인접 지속기간 양대수 기울기 최대값 (HySim IDFCurve 방식)',
    'sse': 'n: 강우강도 오차제곱합 최소 (1차원 탐색)',
}


def idfcurve_n(t, I):
    """HySim IDFCurve 의 General n : 인접한 두 지속기간 사이 양대수 기울기 ln(Ik/Ik+1)/ln(tk+1/tk) 중 최대값
    (IDFCurve 결과 .rlt 78개 폴더 1127개 계수로 재현 확인 - 내부 코드는 미확인)"""
    return max(math.log(I[k] / I[k + 1]) / math.log(t[k + 1] / t[k]) for k in range(len(t) - 1))


def fit_general(t, I, n_fixed=None, n_lo=0.3, n_hi=1.3, anchor=None, method='sse'):
    """anchor=(t0, I0): 구분기간식에서 경계 확률강우강도를 정확히 지나도록 제약
    method='idfcurve': n = 인접 양대수 기울기 최대값, a·b 는 같은 선형화 회귀 (IDFCurve 와 동일, 경계 제약 없음)"""
    if n_fixed is not None:
        return Formula('general', _fit_rational(t, I, n_fixed, anchor))
    if method == 'idfcurve':
        return Formula('general', _fit_rational(t, I, idfcurve_n(t, I), None))

    def cost(n):
        f = Formula('general', _fit_rational(t, I, n, anchor))
        # 분모가 0 이하가 되는 해는 배제
        if any(x ** n + f.p['b'] <= 0 for x in t):
            return float('inf')
        return _sse(f, t, I)

    # 1차 격자탐색 후 황금분할 정밀화
    grid = [n_lo + k * 0.005 for k in range(int((n_hi - n_lo) / 0.005) + 1)]
    n0 = min(grid, key=cost)
    a, b = max(n_lo, n0 - 0.005), min(n_hi, n0 + 0.005)
    g = (math.sqrt(5) - 1) / 2
    c, d = b - g * (b - a), a + g * (b - a)
    for _ in range(60):
        if cost(c) < cost(d):
            b = d
        else:
            a = c
        c, d = b - g * (b - a), a + g * (b - a)
    return Formula('general', _fit_rational(t, I, round((a + b) / 2, 5), anchor))


def fit_poly(t, I, deg):
    """전대수다항식 ln(I) = ΣCi·ln(t)^i  (t: 시간) - 엑셀 LINEST 와 동일"""
    xs = [math.log(x / 60.0) for x in t]
    A = [[x ** k for k in range(deg + 1)] for x in xs]
    c = lstsq(A, [math.log(v) for v in I])
    return Formula('poly', {'c': c, 'deg': deg})


class Model:
    """재현기간별 Formula 묶음 (+ 구분기간이면 단기/장기 2개)"""

    def __init__(self, key, label, n_param):
        self.key, self.label, self.n_param = key, label, n_param
        self.by_T = {}        # T -> Formula  또는 (short, long)
        self.split = None     # 구분기간(분)
        self.method = None    # General 계수 산정 방식 (GENERAL_METHODS)

    def I(self, T, t):
        f = self.by_T[T]
        if self.split is not None:
            short, long_ = f
            return short(t) if t <= self.split else long_(t)
        return f(t)


MODEL_LABELS = {
    'general': 'General 구분기간 없음',
    'poly4': '전대수 4차',
    'poly5': '전대수 5차',
    'poly6': '전대수 6차',
}


DEFAULT_SPLITS = (120, 180)    # General 구분기간(분) - 구분기간 없음과 함께 한 번에 산정


def parse_splits(v):
    """구분기간 지정: 120 / '120,180' / [120, 180] -> (120.0, 180.0)"""
    if v is None or v == '':
        return tuple(float(x) for x in DEFAULT_SPLITS)
    if isinstance(v, (int, float)):
        return (float(v),)
    if isinstance(v, str):
        v = [x for x in re.split(r'[,\s]+', v.strip()) if x]
    return tuple(sorted({float(x) for x in v}))


def build_models(data, splits=DEFAULT_SPLITS, general_n=None, method='sse'):
    """method: General 계수 산정 방식 - 'sse'(기본, 오차제곱합 최소 + 구분기간 경계 제약) | 'idfcurve'"""
    if method not in GENERAL_METHODS:
        raise SystemExit(f'General 산정 방식 "{method}" 없음. 선택 가능: {", ".join(GENERAL_METHODS)}')
    t = data['t']
    models = {}
    m = Model('general', MODEL_LABELS['general'], 1)
    m.method = method
    for T, I in data['I'].items():
        m.by_T[T] = fit_general(t, I, general_n, method=method)
    models['general'] = m

    # 구분기간 General : 구분기간 확률강우량을 단기·장기 회귀에 공통으로 사용하고, 두 식이 그 값을
    #   정확히 지나도록 제약 회귀 -> 경계에서 연속 (불연속 0%, 누적강우량 감소 없음)
    #   예) 180분 구분 -> 단기 10~180분, 장기 180~1440분 자료로 회귀. 적용은 180분 이하 단기, 초과 장기
    #   (장기를 240분부터 회귀하면 180~240분이 외삽이 되어 누적강우량이 줄어드는 경우가 생김 - 영덕·추풍령,
    #    제약 없이 180분을 포함만 하면 영덕 2년처럼 두 식이 180분에서 어긋나 조금 줄어드는 경우가 남음)
    for split in parse_splits(splits):
        ts = [x for x in t if x <= split]
        tl = [x for x in t if x >= split]
        if len(ts) < 3 or len(tl) < 3 or split not in t:
            continue                      # 단기/장기 각각 3개 이상, 경계가 입력 지속기간이어야 함
        key = f'split{split:g}'
        m = Model(key, f'General 구분기간 {split:g}분', 1)
        m.split = split
        m.method = method
        for T, I in data['I'].items():
            Is = [v for x, v in zip(t, I) if x <= split]
            Il = [v for x, v in zip(t, I) if x >= split]
            anchor = (split, I[t.index(split)]) if method == 'sse' else None
            m.by_T[T] = (fit_general(ts, Is, general_n, anchor=anchor, method=method),
                         fit_general(tl, Il, general_n, anchor=anchor, method=method))
        models[key] = m

    for deg in (4, 5, 6):
        if len(t) <= deg + 1:
            continue
        key = f'poly{deg}'
        m = Model(key, MODEL_LABELS[key], deg)
        for T, I in data['I'].items():
            m.by_T[T] = fit_poly(t, I, deg)
        models[key] = m
    return models


# ---------------------------------------------------------------------------
# 적합도 및 형상 검토
# ---------------------------------------------------------------------------

CURVE_T = list(range(10, 1441, 5))   # 5분 간격 곡선 (10~1440분)
SHORT_T = 180   # 실무지침: 재해영향평가에서 집중 검토하는 강우지속기간 3시간 이내 (추천 기준)
WIGGLE_LIMIT = 0.7   # 양대수 기울기 요동량 허용치 (안동 사례: 4차 0.36~0.49 채택, 5·6차 0.8~2.6 기각)
SPLIT_GAP_LIMIT = 3.0   # 구분기간 경계 불연속 허용치(%) - 구분기간 자료를 단기·장기 회귀에 공통 사용


def evaluate(models, data):
    t = data['t']
    Ts = data['T']
    ev = {}
    for key, m in models.items():
        r = {'r2': {}, 'dev': {}, 'rms': {}, 'issues': []}
        for T in Ts:
            obs = data['I'][T]
            fit = [m.I(T, x) for x in t]
            r['r2'][T] = r2_adj(obs, fit, 1)
            r['dev'][T] = [abs(f - o) for f, o in zip(fit, obs)]
            r['rms'][T] = math.sqrt(sum(d * d for d in r['dev'][T]))
        r['total'] = math.sqrt(sum(v * v for v in r['rms'].values()))
        # 구분기간식: 단기(t ≤ 구분)·장기(t ≥ 구분) 각 식의 자기 자료에 대한 결정계수·편차 (IDFCurve .rlt 와 같은 구성)
        if m.split is not None:
            r['seg'] = {}
            for T in Ts:
                s_, l_ = m.by_T[T]
                sg = {}
                for tag, f, sel in (('s', s_, lambda x: x <= m.split), ('l', l_, lambda x: x >= m.split)):
                    pts = [(x, o) for x, o in zip(t, data['I'][T]) if sel(x)]
                    dv = {x: f(x) - o for x, o in pts}
                    sg['r2_' + tag] = r2_adj([o for _, o in pts], [f(x) for x, _ in pts], 1)
                    sg['dev_' + tag] = dv                      # 부호 있는 편차 (식 - 입력), 지속기간별
                    sg['rms_' + tag] = math.sqrt(sum(v * v for v in dv.values()))
                r['seg'][T] = sg
        # 실무지침 Ⅲ-4 라.(2): 소규모 유역 설계강우 지속기간인 3시간 이내의 회귀가 적절한 식 채택
        r['short'] = math.sqrt(sum(d * d for T in Ts for x, d in zip(t, r['dev'][T]) if x <= SHORT_T))
        # 상대오차(%) 최대
        r['max_rel'] = max(abs(m.I(T, x) - o) / o * 100
                           for T in Ts for x, o in zip(t, data['I'][T]))

        # 형상 검토 (5분 간격)
        tmin, tmax = min(t), max(t)
        grid = [x for x in CURVE_T if tmin <= x <= tmax]
        neg = mono = cross = curv = dec = 0
        for T in Ts:
            vals = [m.I(T, x) for x in grid]
            if any(v <= 0 for v in vals):
                neg += 1
                continue
            # 누적 강우량(I×t)은 지속기간이 길수록 같거나 커야 함 - 구분기간 경계 포함 (물리적 필수 조건)
            depth = [v * x / 60 for v, x in zip(vals, grid)]
            if any(b < a - 1e-9 for a, b in zip(depth, depth[1:])):
                dec += 1
            # 구분기간식은 경계(단기 마지막 -> 장기 첫 지속기간)의 한 번은 제외하고 구간 안에서만 검사
            #   (경계는 두 식이 같은 값을 지나도록 제약 회귀하며, 누적강우량 감소 검사로 따로 확인)
            if any(b > a + 1e-9 for (xa, a), (xb, b) in zip(zip(grid, vals), zip(grid[1:], vals[1:]))
                   if not (m.split is not None and xa <= m.split < xb)):
                mono += 1
            # 양대수 기울기 s = dlnI/dlnt 의 요동량 = 기울기 총변동 - 순변화.
            # 매끈한 곡선(General 등)은 0, 고차 다항식의 S자 굴곡은 커진다.
            # 구분기간식은 경계 불연속을 따로 보므로 단기/장기 구간을 나눠 계산.
            segs = ([[x for x in grid if x <= m.split], [x for x in grid if x > m.split]]
                    if m.split is not None else [grid])
            wig = 0.0
            for sg in segs:
                if len(sg) < 3:
                    continue
                lg = [math.log(m.I(T, x)) for x in sg]
                lt = [math.log(x) for x in sg]
                s = [(lg[i + 1] - lg[i]) / (lt[i + 1] - lt[i]) for i in range(len(lg) - 1)]
                tv = sum(abs(s[i + 1] - s[i]) for i in range(len(s) - 1))
                wig += tv - abs(s[-1] - s[0])
            r['wiggle'] = max(r.get('wiggle', 0.0), wig)
            if wig > WIGGLE_LIMIT:
                curv += 1
        for a_, b_ in zip(Ts, Ts[1:]):
            if any(m.I(a_, x) >= m.I(b_, x) for x in grid):
                cross += 1
        if neg:
            r['issues'].append(f'음(-)의 강우강도 {neg}개 빈도')
        if dec:
            r['issues'].append(f'지속기간 증가시 누적강우량 감소 {dec}개 빈도')
        if mono:
            r['issues'].append(f'지속기간 증가시 강우강도 증가 {mono}개 빈도')
        if cross:
            r['issues'].append(f'빈도간 곡선 역전 {cross}개 구간')
        if curv:
            r['issues'].append(f'곡선 요동(S자) {curv}개 빈도')
        if m.split is not None:
            gaps = []
            for T in Ts:
                s_, l_ = m.by_T[T]
                gaps.append(abs(s_(m.split) - l_(m.split + 1e-9)) / s_(m.split) * 100)
            r['split_gap'] = max(gaps)
            if r['split_gap'] > SPLIT_GAP_LIMIT:
                r['issues'].append(f'구분기간 경계 불연속 최대 {r["split_gap"]:.1f}%')
        ev[key] = r
    return ev


def recommend(ev):
    """형상 문제 없는 식 중 3시간(180분) 이내 편차가 가장 작은 식 (같으면 전체편차)
    - 실무지침 Ⅲ-4 라.(2) '3시간 이내 강우지속기간의 회귀가 적절한 강우강도식을 채택'"""
    ok = [k for k, r in ev.items() if not r['issues']]
    pool = ok or list(ev)
    return min(pool, key=lambda k: (round(ev[k]['short'], 6), ev[k]['total']))

