"""Δt 5분 점검: 단일 산정(수문곡선) 입력의 지점별 강우·유역 블록이 그 지점 임계지속기간 것인지 자동 확인.

배경: 실무 프로그램 단일 산정 코드에 Δt 10분 가정(지속기간 번호 //10, 시간 파일당 지점 블록 6개)이 있어
Δt 5분이면 다른 지속기간 강우나 다른 지점 블록을 고를 수 있다. 웹앱 엔진은 같은 문제가 없어야 한다.

가상 예제를 Δt 5분, 빈도 2개(10·50년)로 줄이고, 지점마다 면적·유로장을 달리해 지점 블록(BA·UC)이 서로 다르게 만든 뒤
  1) 수문곡선 입력(single/S###.dat)의 지점 k 강우(PG·PC) = 시간 파일에서 지점 k 임계지속기간 칸의 강우, 다른 지속기간과는 다름
  2) 지점 k 의 KK 블록(BA·UC) = 시간 파일에서 지점 k, 그 지속기간 칸의 블록
  3) 임계지속기간 = Final_output 동률 범위 안
를 확인한다. 사용법: python tests/test_dt5_hydro_rain.py
"""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import hec1_engine as e  # noqa: E402

NUM = re.compile(r'-?\d*\.\d+(?:[Ee][-+]?\d+)?|-?\d+')


def gkey(lines):
    return (lines[0].split()[-1], tuple(x for l in lines[1:] for x in NUM.findall(l[2:])))


def single_parts(path, n):
    """S###.dat -> 지점 순서대로 (강우 줄, KK 블록 줄)"""
    L = open(path, encoding='cp949', errors='replace').read().splitlines()
    gauges, cur, blocks = {}, None, []
    for l in L:
        if l.startswith('PG'):
            cur = l[2:8].strip()
            gauges[cur] = [l]
        elif l.startswith('PC') and cur:
            gauges[cur].append(l)
        elif l.startswith('KK'):
            cur = None
            blocks.append([l])
        elif blocks and l[:2] in ('BA', 'UC', 'PR', 'PT'):
            blocks[-1].append(l)
    out = []
    for b in blocks[:n]:
        pr = next(l[2:8].strip() for l in b if l.startswith(('PR', 'PT')))
        out.append((gauges[pr], b))
    return out


def card(block, tag):
    return next(l[2:].split() for l in block if l.startswith(tag))


def main():
    case = json.load(open(os.path.join(ROOT, 'examples', 'example_case.json'), encoding='utf-8'))['case']
    case['freqs'], case['base'], case['dt'] = [10, 50], 50, 5
    for k, p in enumerate(case['points']):            # 지점 블록이 서로 다르게
        p['area'] = round(p['area'] * (1 + 0.2 * k), 6)
        p['length'] = round(p['length'] * (1 + 0.15 * k), 3)
    work = tempfile.mkdtemp(prefix='dt5_')
    r = e.run(case, keep_dir=work, log=lambda *a: None)
    n, dt = len(case['points']), 5
    per = 60 // dt
    fo = e.parse_final_output(os.path.join(work, 'Final_output.DAT'), n, len(case['freqs']))
    ok, n_check, distinct = True, 0, False
    for j, T in enumerate(case['freqs']):
        durs = [p['byT'][T]['dur'] for p in r['points']]
        distinct |= len(set(durs)) > 1
        parts = single_parts(os.path.join(work, 'single', f'S{T:03d}.dat'), n)
        idx = {}
        for h in range(1, 25):
            _it, gauges, _b = e._parse_run_dat(os.path.join(work, f'{T:03d}-{h:02d}.dat'))
            for g, lines in gauges.items():
                idx.setdefault(gkey(lines), []).append((h - 1) * 60 + g * dt)
        for k, d in enumerate(durs):
            h, g = e._slot(d, dt)
            _it, gauges, blocks = e._parse_run_dat(os.path.join(work, f'{T:03d}-{h:02d}.dat'))
            rain, blk = parts[k]
            found = idx.get(gkey(rain), [])
            hb = blocks[k * per + g - 1]
            tab = fo['table'][k]
            mx = max(v[j] for v in tab.values())
            ties = [x for x in tab if abs(tab[x][j] - mx) < 1e-9]
            checks = {
                '강우 = 임계지속기간 칸': found == [d],
                'BA = 그 지점 블록': card(blk, 'BA') == card(hb, 'BA'),
                'UC = 그 지점 블록': card(blk, 'UC') == card(hb, 'UC'),
                '임계지속기간이 동률 범위 안': d in ties,
            }
            n_check += len(checks)
            bad = [c for c, v in checks.items() if not v]
            print(f'{T:>3}년 {r["points"][k]["name"]}: 임계 {d}분, 파일 강우 {found}분, 동률 {min(ties)}~{max(ties)}분'
                  + ('  OK' if not bad else f'  실패 {bad}'))
            ok &= not bad
    # 블록 점검이 의미 있으려면 지점끼리 UC 가 달라야 함
    ucs = {tuple(card(e._parse_run_dat(os.path.join(work, '050-01.dat'))[2][k * per], 'UC')) for k in range(n)}
    ok &= len(ucs) == n and distinct
    print(f'지점별 UC 서로 다름: {len(ucs) == n}, 지점별 임계지속기간이 다른 빈도 있음: {distinct}')
    print('결과:', '통과' if ok else '실패', f'({n_check}개 항목)')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
