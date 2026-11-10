"""WAMIS 유출곡선지수 Shape 에서 필요한 범위만 잘라 HG·L2_CODE 만 남긴 경량 Shape 만들기 (노트북 시연용)

원본 Shape(권역 조각, 수 GB)는 그대로 두고, 지정한 범위(중심 경위도 ± km 사각형)에 걸치는 폴리곤만 한 파일로 모은다.
중권역 경계 자료가 없어서 사각형 범위로 자른다. 결과는 저장소에 넣지 않는다 (.gitignore 의 *.shp 등).
여러 원본 파일이 범위를 함께 덮으면 같은 땅이 두 번 들어갈 수 있으므로, 범위 중심이 들어가는 원본 파일 하나만 쓴다
(engine/wamis.py 의 '유역마다 한 파일' 규칙과 같음). 사용법:
  python tools/wamis_extract.py <WAMIS 폴더> <출력 .shp> <중심 경도> <중심 위도> <반경 km>
"""
import os
import shutil
import sys

import shapefile
from pyproj import Transformer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine'))
import wamis  # noqa: E402
from shapely.geometry import Point, shape as to_shape  # noqa: E402


def main(src, out, lon, lat, km):
    x, y = Transformer.from_crs('EPSG:4326', f'EPSG:{wamis.WAMIS_EPSG}', always_xy=True).transform(lon, lat)
    d = km * 1000
    bb = (x - d, y - d, x + d, y + d)
    cen = Point(x, y)
    files = [f for f in wamis.index_files(src) if wamis._bbox_hit(f['bbox'], bb)]
    pick = None
    for f in files:
        r = wamis._reader(f['path'])
        for sr in r.iterShapeRecords(bbox=(x - 1, y - 1, x + 1, y + 1)):
            if sr.shape.points and to_shape(sr.shape.__geo_interface__).buffer(0).contains(cen):
                pick = f
                break
        r.close()
        if pick:
            break
    if not pick:
        raise SystemExit('범위 중심이 들어가는 WAMIS 파일이 없습니다.')
    r = wamis._reader(pick['path'])
    names = [x_[0] for x_ in r.fields[1:]]
    i_l2, i_hg = names.index('L2_CODE'), names.index('HG')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    w = shapefile.Writer(out, shapeType=shapefile.POLYGON, encoding='utf-8')
    w.field('HG', 'C', size=2)
    w.field('L2_CODE', 'C', size=4)
    n = 0
    for sr in r.iterShapeRecords(bbox=bb):
        s = sr.shape
        if not s.points or wamis._bbox_hit(s.bbox, bb) is False:
            continue
        w.shape(s)
        w.record(str(sr.record[i_hg]).strip(), str(sr.record[i_l2]).strip())
        n += 1
    w.close()
    r.close()
    shutil.copyfile(os.path.splitext(pick['path'])[0] + '.prj', os.path.splitext(out)[0] + '.prj')
    print(f'원본 {os.path.basename(pick["path"])} -> {out}: 폴리곤 {n}개, '
          f'{sum(os.path.getsize(os.path.splitext(out)[0] + e) for e in (".shp", ".shx", ".dbf")) / 1e6:.1f} MB')


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], a[1], float(a[2]), float(a[3]), float(a[4]))
