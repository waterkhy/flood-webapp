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


def main(ref, basin, case_path):
    case = json.load(open(case_path, encoding='utf-8'))
    work = tempfile.mkdtemp(prefix='verify_')
    r = e.run(case, keep_dir=work, log=lambda *a: None)
    rdir = os.path.join(ref, '01 Clark', f'{basin} 유역')
    n = len(case['points'])
    ok = True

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

    T = r['base']
    refo = os.path.join(ref, '02 산정결과', f'{basin}{T}.OUT')
    if os.path.isfile(refo):
        t0, q0 = e.read_hydrograph(refo, n)
        h = r['hydro'][T]
        same = t0 == h['t'] and q0 == h['q']
        print(f'3) {T}년 수문곡선 {len(t0)}개 시각 x {n}지점: {"같음" if same else "다름"}')
        ok &= same
    print('임계지속기간(기준빈도):', {p['name']: p['byT'][T]['dur'] for p in r['points']},
          '/ 첨두:', {p['name']: p['byT'][T]['peak'] for p in r['points']})
    print('결과:', '통과' if ok else '불일치')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:4]) else 1)
