"""통수능 검토 - Manning 등류 (개수로)

    Q = (1/n) · A · R^(2/3) · S^(1/2),  R = A/P,  Fr = V / √(g·A/T)

단면: 직사각형(rect), 사다리꼴(trap, 측벽경사 1:m), 원형관(circ)
판정 (2026-11-25 사용자 결정, 이전의 허용수심·여유고 판정을 대신함)
  통수능 Qc = CAP_RATIO(0.8) × Q만수
    Q만수 = 단면이 가득 찼을 때의 Manning 통수량 (원형관 = 만관 y = D, 개수로 = 단면 높이 y = H)
  첨두홍수량 Q ≤ Qc 이면 O.K, 넘으면 N.G
  등류수심·유속·Froude 수는 참고로 함께 계산한다.
"""
import math

G = 9.81
CAP_RATIO = 0.8          # 통수능 = 0.8 × Q만수 (사용자 결정 기준)


def geometry(sec, y):
    """수심 y 에서 (면적 A, 윤변 P, 수면폭 T)"""
    kind = sec['shape']
    if kind == 'rect':
        b = sec['width']
        return b * y, b + 2 * y, b
    if kind == 'trap':
        b, m = sec['width'], sec['side']
        return (b + m * y) * y, b + 2 * y * math.sqrt(1 + m * m), b + 2 * m * y
    if kind == 'circ':
        D = sec['diameter']
        y = min(y, D)
        th = 2 * math.acos(max(-1.0, min(1.0, 1 - 2 * y / D)))      # 중심각
        A = D * D / 8 * (th - math.sin(th))
        return A, D * th / 2, D * math.sin(th / 2)
    raise ValueError(f'단면 형상: rect / trap / circ ({kind})')


def depth_max(sec):
    return sec['diameter'] if sec['shape'] == 'circ' else sec['height']


def discharge(sec, y):
    A, P, _T = geometry(sec, y)
    if A <= 0 or P <= 0:
        return 0.0
    return A * (A / P) ** (2 / 3) * math.sqrt(sec['slope']) / sec['n']


def capacity(sec, ymax=None):
    """수심 ymax 까지의 통수능. 원형관은 만관 직전(0.938D)에서 최대이므로 그 구간 최대값"""
    ymax = depth_max(sec) if ymax is None else ymax
    if sec['shape'] == 'circ':
        return max(discharge(sec, ymax * i / 400) for i in range(1, 401))
    return discharge(sec, ymax)


def normal_depth(sec, Q):
    """등류수심 (이분법). 단면 높이(관경) 안에서 흐르지 못하면 None"""
    if Q <= 0:
        return 0.0
    hi = depth_max(sec)
    if sec['shape'] == 'circ':
        # 원형관은 0.938D 이후 Q 가 줄어드므로 최대 지점까지만 단조
        ys = [hi * i / 400 for i in range(1, 401)]
        hi = max(ys, key=lambda y: discharge(sec, y))
    if discharge(sec, hi) < Q:
        return None
    lo = 0.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if discharge(sec, mid) < Q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def full_discharge(sec):
    """Q만수: 원형관은 만관(y = D), 개수로는 단면 높이(y = H)까지 찼을 때의 Manning 통수량"""
    return discharge(sec, depth_max(sec))


def check(sec, Q):
    """설계홍수량 Q 에 대한 통수능 검토 결과 dict. 판정: Q ≤ 0.8 × Q만수"""
    H = depth_max(sec)
    q_full = full_discharge(sec)
    cap = CAP_RATIO * q_full
    res = {'Q': Q, 'shape': sec['shape'], 'H': H, 'cap_ratio': CAP_RATIO,
           'capacity_full': round(q_full, 3),       # Q만수
           'capacity': round(cap, 3),               # 통수능 = 0.8 × Q만수
           'ratio': round(Q / cap, 3) if cap else None,
           'ok': bool(cap) and Q <= cap + 1e-9,
           'criterion': f'Q ≤ {CAP_RATIO:g} × Q만수' + (' (만관)' if sec['shape'] == 'circ' else ' (단면 높이)')}
    yc = normal_depth(sec, cap) if cap else None
    res['cap_depth'] = round(yc, 3) if yc is not None else None     # 통수능 Qc 가 흐를 때의 등류수심 (그림용)
    y = normal_depth(sec, Q)
    if y is None:
        res.update(depth=None, velocity=None, froude=None, regime='', note='단면 높이 안에서 흐를 수 없음 (월류)')
        return res
    A, _P, T = geometry(sec, y)
    V = Q / A if A else 0.0
    Fr = V / math.sqrt(G * A / T) if A and T else 0.0
    res.update(depth=round(y, 3), velocity=round(V, 3), froude=round(Fr, 3),
               regime='사류' if Fr > 1 else '상류', note='')
    return res


def rating_curve(sec, npts=40):
    """수위-유량 곡선 (그래프용)"""
    H = depth_max(sec)
    ys = [H * i / npts for i in range(1, npts + 1)]
    return {'y': [round(y, 4) for y in ys], 'q': [round(discharge(sec, y), 4) for y in ys]}


def section_outline(sec, y=None):
    """단면 그림 좌표 (x, z) 와 수면 좌표"""
    H = depth_max(sec)
    if sec['shape'] == 'circ':
        D = sec['diameter']
        pts = [(D / 2 * math.sin(2 * math.pi * i / 72), D / 2 - D / 2 * math.cos(2 * math.pi * i / 72))
               for i in range(73)]
    else:
        b = sec['width']
        m = sec.get('side', 0) if sec['shape'] == 'trap' else 0
        pts = [(-b / 2 - m * H, H), (-b / 2, 0), (b / 2, 0), (b / 2 + m * H, H)]
    water = None
    if y:
        _A, _P, T = geometry(sec, y)
        water = [(-T / 2, y), (T / 2, y)]
    return {'outline': pts, 'water': water}
