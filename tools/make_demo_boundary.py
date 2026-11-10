"""대구 시연용 가상 경계 DXF (examples/demo_daegu.dxf) - 실제 과업 경계가 아님

대구 동쪽 산지(경도 128.69°, 위도 35.895° 부근)에 임의로 그린 유역 경계. 좌표계 EPSG:5187(GRS80 동부원점).
  개발전_유역 : 약 15,000㎡ (가상 예제 유역 면적과 비슷하게)
  개발후_유역 : 정지(땅 고르기)로 경계가 조금 달라진 것으로 가정 (약 14,000㎡) -> '단계별 경계가 다름' 경고 시연
  사업경계    : 유역 안의 개발 부지
"""
import os

import ezdxf
from pyproj import Transformer

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'examples', 'demo_daegu.dxf')
x0, y0 = Transformer.from_crs('EPSG:4326', 'EPSG:5187', always_xy=True).transform(128.69, 35.895)


def poly(rel):
    return [(round(x0 + dx, 3), round(y0 + dy, 3)) for dx, dy in rel]


BEFORE = poly([(-70, -55), (-10, -75), (55, -60), (80, -5), (60, 55), (5, 75), (-55, 60), (-80, 5)])
AFTER = poly([(-70, -55), (-10, -75), (55, -60), (78, -5), (55, 50), (0, 66), (-55, 55), (-80, 5)])
PROJECT = poly([(-40, -35), (30, -40), (45, 10), (15, 35), (-35, 25)])

doc = ezdxf.new('R2010')
doc.header['$INSUNITS'] = 6
msp = doc.modelspace()
for name, pts, col in (('개발전_유역', BEFORE, 3), ('개발후_유역', AFTER, 1), ('사업경계', PROJECT, 7)):
    doc.layers.add(name, color=col)
    msp.add_lwpolyline(pts, close=True, dxfattribs={'layer': name})
doc.saveas(OUT)
print(OUT)
