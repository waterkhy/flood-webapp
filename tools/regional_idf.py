"""관측소별 지역빈도 강우강도식·Huff 계수표 만들기 -> engine/data/regional_idf.json

입력 (저장소 밖, 사용자가 WAMIS 에서 받은 자료)
  확률강우량(지역빈도해석).xlsx : '지역빈도해석 강우관측소 Index'(지점코드·지역구분) / '확률강우량_2017(최종)'
                                  (지속기간 1~72시간, 재현기간 2~500년, mm, 임의시간 환산계수 적용값)
  강우시간분포(Huff).xlsx        : 'HUFF다항식(1~4분위)' 시트 오른쪽 표 = 지역구분별 6차 다항식 계수 (초과확률 0.5, ax⁶+…+g)
  10분60분비율.csv               : tools/ratio_10_60.py 결과 (관측소별 재현기간별 확률비 P10/P60)
방법
  - 60~1440분 = 지역빈도 확률강우량 (1·2·3·4·6·9·12·15·18·24시간), 10분 = 확률비(재현기간별) × 지역빈도 60분
  - 강우강도 I = P / (t/60). 후보 = General 단일·구분기간 120·180분·전대수 4·5·6차 (engine/idf_fit.py = idf_maker 그대로)
  - General n 산정 = 'idfcurve' (실무 프로그램 화면 기본값), 자동 선택 = idf_maker recommend (형상 문제 없는 식 중 180분 이내 편차 최소)
  - Huff 계수는 DATA.DAT 와 같은 오름차순(상수, x, x², …, x⁶)으로 바꿔 저장
사용법: python tools/regional_idf.py <확률강우량 xlsx> <Huff xlsx> <비율 csv> [출력 json]
"""
import csv
import json
import os
import sys

import openpyxl

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine'))
import idf_fit as F  # noqa: E402

STATIONS = {  # 지점코드: 이름 (검증 대상 관측소)
    20121143: '대구', 24021138: '포항', 20111279: '구미', 20051273: '문경',
    20121281: '영천', 20031136: '안동', 20041272: '영주',
}
PERIODS = [2, 10, 20, 30, 50, 80, 100]
HOURS = [1, 2, 3, 4, 6, 9, 12, 15, 18, 24]
METHOD = 'idfcurve'


def read_regional(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    region = {}
    for r in wb['지역빈도해석 강우관측소 Index'].iter_rows(min_row=4, values_only=True):
        if r[0] in STATIONS:
            region[r[0]] = {'name_wamis': r[2], 'region': int(r[11]), 'years': r[10]}
    ws = wb['확률강우량_2017(최종)']
    head = next(ws.iter_rows(min_row=4, max_row=4, values_only=True))
    col = {int(h): i for i, h in enumerate(head) if isinstance(h, (int, float))}
    depth = {}
    for r in ws.iter_rows(min_row=5, values_only=True):
        if r[0] in STATIONS:
            depth.setdefault(r[0], {})[int(r[1])] = {h: float(r[col[h]]) for h in col}
    return region, depth


def read_huff(path):
    """-> {지역구분: {분위: [상수, x, …, x⁶]}} (오른쪽 표, 초과확률 0.5)"""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = {}
    for q in (1, 2, 3, 4):
        ws = wb[f'HUFF다항식({q}분위)']
        rows = list(ws.iter_rows(values_only=True))
        assert rows[1][15] == 0.5, '초과확률이 0.5 가 아님'
        for r in rows[2:]:
            reg = r[29] if len(r) > 29 else None
            if isinstance(reg, (int, float)) and all(isinstance(v, (int, float)) for v in r[30:37]):
                a_g = list(r[30:37])                 # a·x⁶ … g
                out.setdefault(int(reg), {})[q] = list(reversed(a_g))
    return out


def read_ratio(path):
    out = {}
    with open(path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            out[r['관측소']] = {T: float(r[f'확률비 {T}년']) for T in PERIODS}
    return out


def coeffs(m, T):
    f = m.by_T[T]
    if m.split is not None:
        s, l_ = f
        return {'short': [s.p['a'], s.p['b'], s.p['n']], 'long': [l_.p['a'], l_.p['b'], l_.p['n']]}
    if f.kind == 'general':
        return {'abn': [f.p['a'], f.p['b'], f.p['n']]}
    return {'poly': f.p['c']}


def main(prob, huff, ratio, out):
    region, depth = read_regional(prob)
    hf = read_huff(huff)
    rt = read_ratio(ratio)
    res = {'_설명': {'자료': 'WAMIS 지역빈도해석 확률강우량(2017까지)·Huff(초과확률 0.5)', 'General n 산정': METHOD,
                     '10분': '관측소 확률비(재현기간별) × 지역빈도 60분', '지속기간(분)': [10] + [h * 60 for h in HOURS],
                     '재현기간': PERIODS, '전대수 t 단위': '시간 (ln I = Σ c_i (ln t)^i)', 'Huff 계수 순서': '상수, x, …, x⁶ (x: 지속기간 %)',
                     'Huff 기본 분위': 3,
                     '안내': '지역빈도 확률강우량은 2017년까지 자료로, 최근 극한강우가 반영되지 않았을 수 있습니다. '
                             '금회 산정한 확률강우량(강우강도식)이 있으면 그 값을 입력하는 것을 권장합니다.'}}
    for code, name in STATIONS.items():
        t = [10] + [h * 60 for h in HOURS]
        P = {T: [rt[name][T] * depth[code][T][1]] + [depth[code][T][h] for h in HOURS] for T in PERIODS}
        data = {'t': t, 'T': PERIODS, 'I': {T: [p / (x / 60) for p, x in zip(P[T], t)] for T in PERIODS}}
        models = F.build_models(data, method=METHOD)
        ev = F.evaluate(models, data)
        pick = F.recommend(ev)
        reg = region[code]['region']
        res[name] = {
            '지점코드': code, '지역구분': reg, 'WAMIS 관측년수': region[code]['years'],
            '확률강우량(mm)': {str(T): dict(zip(map(str, t), [round(v, 3) for v in P[T]])) for T in PERIODS},
            '10분 확률비': rt[name],
            '채택': pick, '채택 이름': models[pick].label, '구분기간': models[pick].split,
            '계수': {str(T): coeffs(models[pick], T) for T in PERIODS},
            '후보': {k: {'이름': models[k].label, '180분 이내 편차': round(ev[k]['short'], 4), '전체 편차': round(ev[k]['total'], 4),
                       '형상 문제': ev[k]['issues']} for k in models},
            'Huff': {str(q): hf[reg][q] for q in (1, 2, 3, 4)},
        }
        print(name, code, '지역', reg, '채택', models[pick].label, '| 문제 없는 후보', [k for k in ev if not ev[k]['issues']])
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], a[1], a[2], a[3] if len(a) > 3 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                                   'engine', 'data', 'regional_idf.json'))
