"""관측소별 10분/60분 강우 비율 (규칙 사례 관측소)

두 가지를 구한다.
  (가) 관측 연최대 비율: 기상청 관측소별 10분·1시간 월최다강수량 표 -> 해마다 연최대 10분 / 연최대 60분
       (같은 사상일 필요는 없음. 표에는 비가 온 달만 있으므로 6~9월 자료가 모두 있는 해만 쓰고,
        진행 중인 해(오늘 연도)는 뺀다 - 이 기준은 내가 정함)
  (나) 확률강우량 비율: 과업 강우강도 산정(HySim IDFCurve .rlt)의 '1.a 사용자 입력 빈도별 지속시간별 강우강도'
       10분·60분 값 -> 재현기간별 P10/P60 = (I10 × 10/60) / I60
사용법: python tools/ratio_10_60.py <설정 JSON> <출력 CSV>
  설정 JSON: {"monthly": "<월최다 표 경로>", "rlt": {"대구": "<.rlt 경로>", ...},
             "period": {"대구": [1971, 2025], ...}}  (관측비 기간 = 그 관측소 확률강우량 자료 기간, 없으면 전체)
  (설정·출력은 과업 경로가 들어가므로 저장소 밖 D:\\검증작업\\output 에 둔다)
"""
import csv
import datetime
import json
import re
import statistics
import sys


def annual_max(path, stations):
    """탭 구분 cp949 표: 지점, 지점명, 일시(YYYY-MM), 1시간최다, 10분최다 -> {관측소: {연: (10분, 60분, 월수)}}"""
    data = {}
    with open(path, encoding='cp949') as f:
        next(f)
        for line in f:
            c = line.rstrip('\r\n').split('\t')
            if len(c) < 5 or c[1] not in stations:
                continue
            y = int(c[2][:4])
            try:
                h60, m10 = float(c[3] or 'nan'), float(c[4] or 'nan')
            except ValueError:
                continue
            d = data.setdefault(c[1], {}).setdefault(y, [0.0, 0.0, set(), 0])
            d[2].add(int(c[2][5:7]))
            if h60 == h60:
                d[1] = max(d[1], h60)
            if m10 == m10:
                d[0] = max(d[0], m10)
    return data


def rlt_table(path):
    """.rlt 1.a 표 -> {재현기간: (I10, I60)} (mm/hr)"""
    out, on, cols = {}, False, None
    with open(path, encoding='cp949', errors='replace') as f:
        for l in f:
            if '1.a' in l:
                on = True
                continue
            if on and '10분' in l and '60분' in l:
                cols = l.split()[1:]          # 첫 칸 '빈도' 제외 -> 값 열 순서
                continue
            if on and cols:
                m = re.match(r'\s*([\d.]+)년\s+(.*)', l)
                if m:
                    v = [float(x) for x in m.group(2).split()]
                    out[float(m.group(1))] = (v[cols.index('10분')], v[cols.index('60분')])
                elif out and l.startswith('---'):
                    continue
                elif out and l.strip() == '':
                    break
    return out


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def main(cfg_path, out_path):
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    sts = list(cfg['rlt'])
    am = annual_max(cfg['monthly'], set(sts))
    rows = []
    for st in sts:
        yrs = sorted(y for y, v in am.get(st, {}).items()
                     if {6, 7, 8, 9} <= v[2] and v[0] > 0 and v[1] > 0 and y < datetime.date.today().year
                     and (st not in cfg.get('period', {}) or cfg['period'][st][0] <= y <= cfg['period'][st][1]))
        last_full = max(yrs) if yrs else None
        r = [am[st][y][0] / am[st][y][1] for y in yrs]
        tab = rlt_table(cfg['rlt'][st])
        prob = {T: (i10 * 10 / 60) / i60 for T, (i10, i60) in sorted(tab.items())}
        rows.append({'관측소': st, '관측 연수': len(yrs), '관측 기간': f'{yrs[0]}~{last_full}' if yrs else '',
                     '관측비 평균': round(statistics.mean(r), 3), '관측비 중앙값': round(statistics.median(r), 3),
                     '관측비 최소': round(min(r), 3), '관측비 최대': round(max(r), 3),
                     '관측비 10%': round(pct(r, 0.1), 3), '관측비 90%': round(pct(r, 0.9), 3),
                     **{f'확률비 {T:g}년': round(v, 3) for T, v in prob.items()},
                     '확률비 범위': f'{min(prob.values()):.3f}~{max(prob.values()):.3f}' if prob else ''})
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(out_path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == '__main__':
    main(*sys.argv[1:3])
