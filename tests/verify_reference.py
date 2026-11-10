"""검증: 웹앱 엔진 결과 vs 실무 프로그램(재해영향평가 도구상자)으로 산정한 기준 결과

사용법: python tests/verify_reference.py <기준 '07 홍수유출량' 폴더> <유역 이름> <예제 JSON>
비교 항목
  1) Final_output.DAT 의 빈도별 첨두홍수량·임계지속기간·지속기간별 첨두홍수량 표 (전부)
  2) HEC-1 OUT 168개의 RUNOFF SUMMARY 수치 (날짜·제목·지점 이름·BA 표기 줄 제외)
  3) 기준빈도 수문곡선 (02 산정결과\\<유역><빈도>.OUT)
"""
import glob
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import hec1_engine as e  # noqa: E402

NUM = re.compile(r'-?\d*\.\d+|-?\d+')


def numbers(path, skip=('RUN DATE', 'ID ', 'BA', 'Basin name', 'Project')):
    out = []
    with open(path, encoding='cp949', errors='replace') as f:
        for l in f:
            if any(s in l for s in skip):
                continue
            out += NUM.findall(re.sub(r'[A-Za-z][\w.]*', ' ', l))     # 지점 ID(PNT001 등)·글자 제외
    return out


def find_basin_dir(ref, basin):
    """실무 프로그램 형식 '01 Clark\\A 유역' 과 예전 과업 형식 '01 Clark_A 유역' 을 모두 찾는다"""
    cands = [os.path.join(ref, '01 Clark', f'{basin} 유역'), os.path.join(ref, f'01 Clark_{basin} 유역')]
    cands += sorted(glob.glob(os.path.join(ref, f'[0-9][0-9] {basin} 유역')))            # 예전 과업 형식 '01 A 유역'
    for p in cands:
        if os.path.isfile(os.path.join(p, 'Final_output.DAT')):
            return p
    hits = [p for p in glob.glob(os.path.join(ref, '*Clark*', '')) + glob.glob(os.path.join(ref, '*'))
            if os.path.isdir(p) and re.search(r'Clark[_ ]?%s 유역$' % re.escape(basin), os.path.basename(p.rstrip('\\/')))
            and os.path.isfile(os.path.join(p, 'Final_output.DAT'))]
    if len(hits) == 1:
        return hits[0]
    raise SystemExit(f'유역 폴더를 찾지 못했습니다: {ref} / {basin} (후보 {hits})')


def coeff_numbers(path):
    """DATA.DAT 의 Huff 4줄 + 강우강도식 계수 줄의 숫자 (float)"""
    with open(path, encoding='cp949', errors='replace') as f:
        L = [l.split('!')[0] for l in f.read().splitlines()]
    i = next(k for k, s in enumerate(L) if 'Huff' in s and '계수' in s)
    tok = lambda s: [x for x in re.split(r'[,\s]+', s.strip()) if x]   # noqa: E731 - 쉼표·공백·탭
    vals = [float(x) for q in range(4) for x in tok(L[i + 1 + q])]
    for s in L[i + 6:]:
        t = tok(s)
        if not (8 <= len(t) <= 9):
            break
        vals += [float(x) for x in t[:7]]
    return vals


def main(ref, basin, case_path):
    case = json.load(open(case_path, encoding='utf-8'))
    work = tempfile.mkdtemp(prefix='verify_')
    r = e.run(case, keep_dir=work, log=lambda *a: None)
    rdir = find_basin_dir(ref, basin)
    print('기준 폴더:', rdir)
    n = len(case['points'])
    ok = True

    cr, cw = coeff_numbers(os.path.join(rdir, 'DATA.DAT')), coeff_numbers(os.path.join(work, 'DATA.DAT'))
    same = cr == cw
    print(f'0) DATA.DAT Huff·강우강도식 계수 {len(cr)}개 (반올림 없이 같은 값인지): {"같음" if same else "다름"}')
    ok &= same

    a = e.parse_final_output(os.path.join(rdir, 'Final_output.DAT'), n, len(r['freqs']))
    b = e.parse_final_output(os.path.join(work, 'Final_output.DAT'), n, len(r['freqs']))
    same = a['peak'] == b['peak'] and a['table'] == b['table']
    cells = sum(len(t) * len(r['freqs']) for t in a['table'])
    print(f'1) Final_output 첨두홍수량·지속기간별 표 {cells}칸: {"같음" if same else "다름"}')
    ok &= same

    outs = sorted(glob.glob(os.path.join(rdir, '[0-9][0-9][0-9]-[0-9][0-9].OUT')))
    diff = [os.path.basename(p) for p in outs if numbers(p) != numbers(os.path.join(work, os.path.basename(p)))]
    print(f'2) HEC-1 OUT {len(outs)}개 수치 비교: 다른 파일 {len(diff)}개' + (f' (예: {diff[:3]})' if diff else ''))
    ok &= not diff

    # 3) 수문곡선은 참고용 (정답지 = Final_output). 과업 수문곡선 파일에 다른 지점 강우가 들어간 경우가 있어 통과 판정에 넣지 않는다
    T = r['base']
    refo = next((p for p in (os.path.join(ref, s, f'{basin}{T}.OUT') for s in ('02 산정결과', '03 산정결과'))
                 if os.path.isfile(p)), None)
    if refo:
        t0, q0 = e.read_hydrograph(refo, n, r['dt'])
        h = r['hydro'][T]
        bad = [case['points'][k].get('name', k) for k in range(n) if t0 != h['t'] or q0[k] != h['q'][k]]
        print(f'3) [참고] {T}년 수문곡선 {len(t0)}개 시각 x {n}지점: ' + ('같음' if not bad else f'다른 지점 {bad}'))
    print('임계지속기간(기준빈도):', {p['name']: p['byT'][T]['dur'] for p in r['points']},
          '/ 첨두:', {p['name']: p['byT'][T]['peak'] for p in r['points']})
    print('결과:', '통과' if ok else '불일치')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:4]) else 1)
