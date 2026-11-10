"""실무 프로그램이 만든 DATA.DAT -> 웹앱 입력(JSON)

검증용 사례 파일을 만들 때 쓴다. 만든 파일은 과업 값이 들어 있으므로 validation/cases/ 에 두고 저장소에는 넣지 않는다.
강우강도식: General(형식 4, 구분기간 있음/없음)·전대수다항식(형식 6, t 시간). 숫자 구분자는 쉼표·공백·탭 모두 허용.
사용법: python tools/datadat_to_case.py <DATA.DAT> <출력 JSON> [제목]
"""
import json
import re
import sys

NUM = re.compile(r'[-+]?\d*\.?\d+(?:[Ee][-+]?\d+)?')


def nums(s):
    return [float(x) for x in NUM.findall(s.split('!')[0])]


def convert(path, title='Case'):
    L = open(path, encoding='cp949', errors='replace').read().splitlines()
    n = int(nums(L[1])[0])
    dt = int(nums(L[3])[0])
    freqs = [int(x) for x in nums(L[5])]
    base = freqs[int(nums(L[6])[0]) - 1]
    cn, area, slope, length = (nums(L[i])[:n] for i in (7, 8, 9, 10))
    inflow = [int(x) for x in nums(L[11])[:n]]
    tc, rm = ([int(x) for x in nums(L[i])[:n]] for i in (12, 13))
    q = int(nums(L[15])[0])
    i = next(k for k, s in enumerate(L) if 'Huff' in s and '계수' in s)
    huff = [nums(L[i + 1 + k])[:7] for k in range(4)]
    split_hr = int(nums(L[i + 5])[0])
    rows = [nums(L[i + 6 + k]) for k in range(2 * len(freqs))]
    kind = 'poly' if int(rows[0][7]) == 6 else 'general'
    idf_rows = {}
    for j, T in enumerate(freqs):
        s, lg = rows[j], rows[len(freqs) + j]
        if kind == 'poly':
            idf_rows[str(T)] = {'short': s[:7]}
        else:
            idf_rows[str(T)] = {'short': s[:3], 'long': lg[:3]}
    split = None
    if kind == 'general' and split_hr < 24 and any(rows[j][:3] != rows[len(freqs) + j][:3] for j in range(len(freqs))):
        split = split_hr * 60
    names = ['개발전', '개발중', '개발후']
    return {'title': title, 'freqs': freqs, 'base': base, 'clark': 'auto', 'dt': dt,
            'idf': {'kind': kind, 'split': split, 'rows': idf_rows},
            'huff': {'quartile': q, 'coeffs': huff},
            'points': [{'name': names[k] if n == 3 else f'지점{k + 1}', 'cn': cn[k], 'area': area[k], 'slope': slope[k],
                        'length': length[k], 'inflow': inflow[k], 'tc': tc[k], 'rm': rm[k]} for k in range(n)]}


if __name__ == '__main__':
    case = convert(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else 'Case')
    json.dump(case, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
