"""통수능 판정 점검 (2026-11-25 사용자 결정 기준): 통수능 = 0.8 × Q만수, Q ≤ 통수능 이면 O.K.

Q만수는 손계산(아래 식)과 비교한다. 원형관 = 만관(A = πD²/4, R = D/4), 개수로 = 단면 높이까지.
예전 입력의 허용 수심비·여유고 값이 들어 있어도 판정에 영향이 없는지도 본다.
사용법: python tests/test_channel.py
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import channel  # noqa: E402


def manning(A, P, n, S):
    return A * (A / P) ** (2 / 3) * math.sqrt(S) / n


CASES = [
    # (단면, 손계산 Q만수)
    ({'shape': 'rect', 'width': 1.0, 'height': 1.0, 'n': 0.015, 'slope': 0.01}, manning(1.0, 3.0, 0.015, 0.01)),
    ({'shape': 'trap', 'width': 1.0, 'height': 0.5, 'side': 1.0, 'n': 0.025, 'slope': 0.004},
     manning((1.0 + 0.5) * 0.5, 1.0 + 2 * 0.5 * math.sqrt(2), 0.025, 0.004)),
    ({'shape': 'circ', 'diameter': 0.6, 'n': 0.013, 'slope': 0.005}, manning(math.pi * 0.36 / 4, math.pi * 0.6, 0.013, 0.005)),
]

fails = 0
for sec, qf in CASES:
    cap = 0.8 * qf
    for Q, want in ((cap * 0.99, True), (cap, True), (cap * 1.01, False), (qf * 1.02, False)):
        r = channel.check(sec, Q)
        ok = (abs(r['capacity_full'] - round(qf, 3)) < 1e-9 and abs(r['capacity'] - round(cap, 3)) < 1e-9
              and r['ok'] is want and abs(r['ratio'] - round(Q / cap, 3)) < 1e-9)
        fails += not ok
        print(('통과' if ok else '실패'), sec['shape'], f'Q {Q:.4f}', f"Q만수 {r['capacity_full']} (손계산 {qf:.4f})",
              f"통수능 {r['capacity']}", f"비 {r['ratio']}", 'O.K' if r['ok'] else 'N.G', f'(기대 {"O.K" if want else "N.G"})')
    # 예전 입력 값(허용 수심비·여유고)이 있어도 같은 결과
    old = dict(sec, depth_ratio=0.5, freeboard_mode='manual', freeboard=0.9)
    same = channel.check(old, cap) == channel.check(sec, cap)
    fails += not same
    print('통과' if same else '실패', sec['shape'], '예전 여유고·허용 수심비 값 무시')

print('전체', '통과' if not fails else f'실패 {fails}건')
sys.exit(1 if fails else 0)
