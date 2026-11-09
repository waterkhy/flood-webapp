@echo off
rem 처음 한 번: 가상환경(.venv)을 만들고 필요한 파이썬 패키지를 설치한 뒤 HEC-1 이 이 PC 에서 도는지 점검한다.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo [오류] 파이썬을 찾지 못했습니다. python.org 에서 Python 3.12 이상을 설치하세요.
  echo        설치할 때 "Add python.exe to PATH" 를 꼭 체크하세요.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo [0/2] 가상환경 만드는 중...
  python -m venv .venv
)
set PY=.venv\Scripts\python.exe
echo [1/2] 패키지 설치 중...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [오류] 패키지 설치에 실패했습니다. 인터넷 연결을 확인하세요.
  pause
  exit /b 1
)
echo [2/2] HEC-1 실행 점검 중... (몇 초 걸림)
"%PY%" tests\smoke_wine.py
if errorlevel 1 (
  echo [오류] HEC-1 점검에 실패했습니다. 위 메시지를 확인하세요.
  pause
  exit /b 1
)
echo.
echo 설치 완료. 이제 "시연 실행.bat" 을 더블클릭하세요.
pause
