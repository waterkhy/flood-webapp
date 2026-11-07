"""배포 서버 점검: 예제 입력을 2개 빈도로 줄여 HEC-1 전체 흐름을 한 번 실행한다."""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import hec1_engine as e  # noqa: E402

case = json.load(open(os.path.join(ROOT, 'examples', 'example_case.json'), encoding='utf-8'))['case']
case['freqs'], case['base'] = [10, 50], 50
t = time.time()
r = e.run(case, log=print)
print('HEC-1 점검 통과', round(time.time() - t, 1), '초',
      {p['name']: p['byT'][50]['peak'] for p in r['points']})
assert [p['byT'][50]['peak'] for p in r['points']] == [0.26, 0.29, 0.34], '예제 50년 첨두홍수량이 기준값과 다릅니다'
