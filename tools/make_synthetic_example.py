"""가상 예제 입력(examples/example_case.json) 만들기

실제 과업·관측소 자료를 쓰지 않고 임의로 정한 값으로 만든다.
  - 유역: 15,000 ㎡ 소규모 개발사업을 가정한 임의 값 (개발전·개발중·개발후 3지점)
  - 강우강도식: General형 I = a / (t^n + b) [mm/hr, t 분], 구분기간 없음.
        n = 0.70, b = 10 (임의), 50년 a = 2350 (60분 85 mm/hr 정도가 되도록 임의로 정함)
        a_T = 2350 × (0.45 + 0.55 × ln(T/2) / ln 25)  (2년 0.45배 ~ 50년 1배, 임의)
  - Huff 4개 분위: 베타분포 누가곡선(분위마다 임의 모수)에 6차 다항식을 맞춘 계수
        x = 강우 지속기간 경과 비율(%), y = 누가 강우량 비율(%)  (clark-scs 입력 형식과 같음)
사용법: python tools/make_synthetic_example.py
"""
import json
import math
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FREQS = [2, 10, 20, 30, 50, 80, 100]
BETA = {1: (1.3, 3.6), 2: (2.3, 3.1), 3: (3.1, 2.3), 4: (3.6, 1.3)}   # 분위별 (α, β) - 임의


def beta_cdf(x, a, b, n=4000):
    """정규화 불완전 베타함수 (사다리꼴 적분)"""
    t = np.linspace(0, 1, n + 1)
    pdf = t ** (a - 1) * (1 - t) ** (b - 1)
    cdf = np.concatenate([[0], np.cumsum((pdf[1:] + pdf[:-1]) / 2)])
    cdf /= cdf[-1]
    return np.interp(x, t, cdf)


def huff_coeffs():
    x = np.linspace(0, 100, 101)
    out = []
    for q in (1, 2, 3, 4):
        y = beta_cdf(x / 100, *BETA[q]) * 100
        c = np.polynomial.polynomial.polyfit(x, y, 6)          # c0 + c1 x + ... + c6 x^6
        fit = np.polynomial.polynomial.polyval(x, c)
        assert np.all(np.diff(fit) > -0.05), f'{q}분위 맞춘 곡선이 감소합니다'
        assert abs(fit[-1] - 100) < 1.5 and abs(fit[0]) < 1.5, f'{q}분위 양 끝 값 확인'
        out.append([float(f'{v:.10g}') for v in c])
    return out


def idf_rows():
    rows = {}
    for T in FREQS:
        a = 2350 * (0.45 + 0.55 * math.log(T / 2) / math.log(25))
        rows[str(T)] = {'short': [round(a, 3), 10.0, 0.70], 'long': None}
    return rows


case = {
    'title': 'Example',
    'freqs': FREQS, 'base': 50, 'clark': 'auto',
    'idf': {'kind': 'general', 'split': None, 'rows': idf_rows()},
    'huff': {'quartile': 3, 'coeffs': huff_coeffs()},
    'points': [
        {'name': '개발전', 'cn': 72.5, 'area': 0.015, 'slope': 0.12, 'length': 0.21, 'inflow': 0, 'tc': 5, 'rm': 1},
        {'name': '개발중', 'cn': 76.0, 'area': 0.015, 'slope': 0.12, 'length': 0.21, 'inflow': 0, 'tc': 5, 'rm': 1},
        {'name': '개발후', 'cn': 81.5, 'area': 0.015, 'slope': 0.12, 'length': 0.21, 'inflow': 0, 'tc': 5, 'rm': 1},
    ],
}
example = {
    'name': '가상 예제 유역 (임의 값)',
    'case': case,
    'section': {'shape': 'rect', 'width': 0.8, 'height': 0.8, 'side': 0, 'n': 0.015, 'slope': 0.01,
                'freeboard_mode': 'kds', 'freeboard': 0.3, 'diameter': 0.6, 'depth_ratio': 0.8},
}
path = os.path.join(ROOT, 'examples', 'example_case.json')
with open(path, 'w', encoding='utf-8') as f:
    json.dump(example, f, ensure_ascii=False, indent=1)
print('작성:', path)
