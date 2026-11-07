"""실무 프로그램이 만든 DATA.DAT (General형 구분기간식) -> 웹앱 입력(JSON)

검증용 사례 파일을 만들 때 쓴다. 만든 파일은 과업 값이 들어 있으므로 validation/cases/ 에 두고 저장소에는 넣지 않는다.
사용법: python tools/datadat_to_case.py <DATA.DAT> <출력 JSON> [제목]
"""
import json
import sys

path, out = sys.argv[1], sys.argv[2]
title = sys.argv[3] if len(sys.argv) > 3 else 'Case'
L = open(path, encoding='cp949').read().splitlines()


def nums(s):
    return [float(x) for x in s.split('!')[0].split()]


freqs = [int(x) for x in nums(L[5])]
cn, area, slope, length = nums(L[7]), nums(L[8]), nums(L[9]), nums(L[10])
huff = [[float(x) for x in L[17 + i].split('!')[0].split(',')] for i in range(4)]
split = int(L[21].split()[0]) * 60
rows = {}
for j, T in enumerate(freqs):
    s = nums(L[22 + j])[:3]
    lg = nums(L[22 + len(freqs) + j])[:3]
    rows[str(T)] = {'short': s, 'long': lg}
names = ['개발전', '개발중', '개발후']
case = {'title': title, 'freqs': freqs, 'base': 50, 'clark': 'auto',
        'idf': {'kind': 'general', 'split': split, 'rows': rows},
        'huff': {'quartile': int(L[15].split()[0]), 'coeffs': huff},
        'points': [{'name': names[k] if k < len(names) else f'지점{k + 1}', 'cn': cn[k], 'area': area[k],
                    'slope': slope[k], 'length': length[k], 'inflow': 0, 'tc': 5, 'rm': 1} for k in range(len(cn))]}
json.dump(case, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
