# 홍수량 · 통수능 검토 웹앱

HEC-1(Clark 단위도)로 개발 전·후 홍수량을 산정하고, 그 첨두홍수량으로 하류 수로의 통수능(Manning 등류)을 검토하는 웹앱.
「개수로 및 유사이동론」(2026 2학기) 과제 — 바이브 코딩을 활용한 수리·수문 모델 기반 웹앱.

## 무엇을 하나
1. **모의조건 설정** — 재현기간, Huff 분위, 강우강도식 계수, 산정 지점(면적·유로연장·등가경사·CN), 도달시간·저류상수 공식, 수로 단면
2. **모델 실행** — 재해영향평가 실무 프로그램의 실행 흐름을 그대로 씀
   `DATA.DAT → YR-Text.exe → clark-scs.exe → HEC1.EXE (빈도 × 24시간 파일, 지속기간 Δt 간격 ~1440분) → result.exe`
   → 임계지속기간 동률 정밀검토 → 빈도별 임계지속기간 HEC-1 단일 산정(수문곡선)
3. **결과 시각화** — KPI(첨두홍수량·임계지속기간·첨두 발생·비홍수량·통수능 0.8 × Q만수·판정), 홍수수문곡선+강우 주상도, 임계지속기간 곡선(Clark 제한조건 판정), 수로 단면도, 사업·유역 경계 지도(도면을 올렸을 때, 원 크기 = 첨두홍수량), 빈도별 결과 표
4. **시나리오 비교** — 결과를 시나리오로 저장해 표·막대그래프·수문곡선 겹쳐 보기로 비교. 수로 단면만 바꾸면 HEC-1 없이 통수능만 즉시 다시 계산
5. **도면 연계** — 좌표가 있는 DXF·SHP(zip)를 올리면 사업경계·유역경계를 지도에 표시하고, 유역 면적을 지점 A 칸에 넣음
   (DXF 좌표계는 화면에서 선택, SHP 는 .prj. 폴리라인 호 구간 반영. 레이어 → 사업경계/유역(모든 지점·지점별) 지정)
   첨두홍수량 원은 유역 경계 중심에 표시. 배경 지도 = OpenStreetMap / CARTO 밝은 지도 / 위성 EOX Sentinel-2 cloudless 2025 (10 m, 비상업·교육 CC BY-NC-SA 4.0, 출처 표시)
   모두 인증키 없음. VWorld 는 인증키, Esri 위성(World Imagery)은 API 키·ArcGIS 계정이 필요해 쓰지 않음
   카카오맵(스카이뷰 위성·하이브리드): 카카오 JavaScript 키가 있으면 사용 (공식 JavaScript SDK). 키는 서버 환경변수 KAKAO_JS_KEY
   또는 '도면' 탭 입력칸(그 브라우저에만 저장). developers.kakao.com 앱의 플랫폼 → Web 사이트 도메인에 접속 주소를 등록해야 함.
   키가 없거나 틀리면(SDK 401) 오픈 지도로 표시
6. **검증** — 실무 프로그램 결과와 자동 대조 (`tests/verify_reference.py`)

## 폴더
```
engine/hec1_engine.py   HEC-1 연계 엔진 (입력 검사·DATA.DAT 작성·exe 실행·결과 읽기)
engine/channel.py       Manning 통수능 (직사각형·사다리꼴·원형관), 판정 Q ≤ 0.8 × Q만수
engine/gis.py           DXF·SHP 경계 읽기, 좌표 변환(pyproj), 면적
engine/wamis.py         WAMIS 유출곡선지수 Shape(HG·L2_CODE)와 유역 경계 중첩 (shapely)
engine/idf_fit.py       강우강도식 회귀·형상 검토·자동 선택 (실무 프로그램 idf_maker 에서 옮김)
engine/data/regional_idf.json  관측소별 지역빈도 강우강도식·Huff 계수 (tools/regional_idf.py 로 만듦)
engine/data/cn_l2.csv   CN 대응표 (토지피복 L2_CODE × 토양군, 칸마다 출처)
engine/bin/             HEC1.EXE, YR-Text.exe, clark-scs.exe(2020)·clark-scs-2025.exe(수정 Sabol), result.exe
app/main.py             FastAPI 서버: / (화면), /api/example, /api/run, /api/channel, /api/config (카카오 키),
                        /api/wamis/status·overlay, /api/cn·cn/table, /api/regional, /api/demo/boundary (자동 추정),
                        /api/gis/crs (좌표계 목록), /api/gis (도면 읽기)
app/static/             화면 (HTML·CSS·JS), vendor/ = Plotly 2.35.2·Leaflet 1.9.4 (MIT·BSD-2, CDN 없이 동작)
examples/example_case.json  가상 예제 (임의 값, 실제 과업·관측소 자료 아님)
tools/make_synthetic_example.py  가상 예제 만드는 스크립트 (값을 정한 방법이 들어 있음)
tools/datadat_to_case.py   실무 프로그램 DATA.DAT -> 검증용 입력 JSON
tools/ratio_10_60.py       관측소별 10분/60분 강우 비율 (관측 연최대 비, 확률강우량 비)
tools/regional_idf.py      WAMIS 지역빈도 확률강우량·Huff -> 관측소별 강우강도식 자동 선택
tools/wamis_extract.py     WAMIS Shape 에서 필요한 범위만 잘라 HG·L2_CODE 만 남긴 경량 파일 (노트북 시연용)
tools/make_demo_boundary.py  대구 시연용 가상 경계 DXF (examples/demo_daegu.dxf)
tests/verify_reference.py  실무 프로그램 결과와 대조
tests/smoke_wine.py        HEC-1 실행 점검 (예제를 2개 빈도로 줄여 실행)
tests/test_channel.py  통수능 판정(0.8 × Q만수)을 손계산 Q만수와 비교
tests/test_dt5_hydro_rain.py  Δt 5분에서 수문곡선 입력의 지점별 강우·유역 블록이 그 지점 임계지속기간 것인지 자동 확인
validation/cases/       검증용 과업 사례 (로컬 전용, 저장소 제외)
design/                 Pencil 화면 디자인 원본 (로컬 전용, 저장소 제외)
Dockerfile              리눅스 + Wine 배포 이미지
설치.bat · 시연 실행.bat   노트북 시연용 (패키지 설치·점검 / 서버 켜고 크롬 열기)
```

## 노트북 시연 (발표용)
1. 처음 한 번: Python 3.12 이상 설치(“Add python.exe to PATH” 체크) → `설치.bat` 더블클릭 (패키지 설치 + HEC-1 점검)
2. `wamis_dir.txt` 에 WAMIS 유출곡선지수 Shape 폴더 한 줄 (자동 추정용, 없으면 피복·토양군 직접 입력)
3. `kakao_key.txt` 에 카카오 JavaScript 키 한 줄 (카카오 앱의 JavaScript SDK 도메인에 `http://localhost:8765` 등록). GitHub 에는 안 올라감
4. `시연 실행.bat` 더블클릭 → 서버가 켜지고 크롬이 http://localhost:8765 로 열림. 서버 창을 닫으면 종료
- 계산(HEC-1)은 인터넷 없이도 되지만, 배경 지도(카카오맵·OSM)와 글꼴은 인터넷이 필요

## 내 PC(Windows)에서 실행
```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8765
```
브라우저에서 http://localhost:8765 → [HEC-1 실행] (예제 7개 빈도 약 14초)

## 검증 결과 (2026-10-29 처음 실행, 2026-11-07 다시 실행, Windows)
기준: 실무 프로그램(재해영향평가 도구상자)으로 산정한 비공개 과업 1건(개발전·중·후 3지점, 7개 빈도)의 결과.
과업 자료는 저장소에 넣지 않는다 (`validation/cases/`, 로컬 전용).
```
python tests/verify_reference.py "<과업 폴더>\07 홍수유출량" A validation/cases/<사례>.json
```
유역 폴더는 실무 프로그램 형식(`01 Clark\A 유역`)과 예전 과업 형식(`01 Clark_A 유역`)을 모두 찾는다.
정답지는 Final_output.DAT 와 HEC-1 OUT 이고, 수문곡선 파일 비교는 참고로만 출력한다(과업 수문곡선 파일에 다른 지속기간 강우가 들어간 경우가 있어서).
Huff·강우강도식 계수는 과업 DATA.DAT 값을 반올림 없이 그대로 쓴다(0번 항목에서 확인).
| 비교 항목 | 결과 |
|---|---|
| Final_output 지속기간별 첨두홍수량 표 3,024칸 | 같음 |
| HEC-1 OUT 168개 수치 (날짜·제목·지점 ID 줄 제외) | 같음 |
| 50년 수문곡선 301개 시각 × 3지점 | 같음 |
| 임계지속기간 동률 정밀검토 13건 | 같음 |

Manning 계산은 손계산과 일치(직사각형 Q, 원형관 만관 Q, 최대 통수능 = 만관의 1.076배).

도면 면적: 비공개 과업 도면 1건(호 구간이 있는 유역경계 폴리라인)으로 확인. 호를 빼고 직선으로만 계산하면 약 0.06 % 크고,
호를 반영한 이 앱의 면적은 과업 CN 표의 유역 면적과 0.002 % 차이. 같은 경계를 DXF(좌표계 직접 선택)와 SHP(.prj)로 각각 읽어
변환한 중심 좌표가 0.0000003° 이내로 일치.

## 기준
- 홍수량: 「재해영향평가등의 협의 실무지침」(행정안전부, 2025.04) Ⅲ-4.2.2 — Huff 분위, 연속형 Kraven, Sabol 저류상수, 비홍수량 적정범위 25~35 ㎥/s/㎢, Clark 제한조건 Tc ≥ 1.03Δt·K ≥ 0.52Δt
- 통수능 판정: 통수능 = 0.8 × Q만수 (Q만수 = 원형관 만관, 개수로는 단면 높이까지 찼을 때의 Manning 통수량), 첨두홍수량 Q ≤ 통수능이면 O.K.
  80 % 는 설계기준 조항이 아니라 사용자가 정한 기준 (2026-11-25, 이전의 여유고·허용 수심비 판정을 대신함)
- 계산간격 Δt 10분(기본) 또는 5분 (clark-scs 는 4분 이하에서 실행되지 않음). Clark 제한조건(Tc ≥ 1.03Δt, K ≥ 0.52Δt)을
  만족하지 않아도 계산하고 화면에 경고로 표시
- 조정 도달시간 T_tac 적용 (선택, 기본 끔, 예전 이름 '시간-면적 곡선 도달시간 + 10분'): 실무지침 Ⅲ-4.2.2 다. 해설 (10)·(11) Ttac = Tc + 10/60 hr (PDF 155쪽 수식 확인).
  clark-scs 가 만든 HEC-1 UC 카드의 Tc 만 10분 늘리고 저류상수 K 는 그대로. Tc < 1.03Δt 로 Clark 제한조건이 N.G 인 소유역용.
  가상 예제(Tc 0.8분): Tc 10.8분 O.K, 첨두홍수량 변화 빈도별 최대 0.01 ㎥/s (개발후 50년은 0.34 그대로)
  실무 프로그램(재해영향평가 도구상자)에는 아직 없는 기능이라 이 옵션을 켠 결과는 실무 결과와 대조 대상이 아님

## 배포 (Docker + Wine)
리눅스 서버에는 Windows 프로그램이 없으므로 Wine 으로 32비트 콘솔 프로그램을 실행한다(`hec1_engine._exec`).
이미지를 만들 때 `tests/smoke_wine.py` 가 HEC-1 을 실제로 돌려 가상 예제 50년 결과(0.26·0.29·0.34 ㎥/s)를 확인하고, 다르면 빌드가 실패한다.
리눅스·Wine 에서의 실행은 아직 확인하지 않았다(미확인).
```bash
docker build -t flood-webapp .
docker run -p 8000:8000 flood-webapp
```
