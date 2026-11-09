@echo off
rem 홍수량·통수능 웹앱 시연: 서버를 켜고 크롬(없으면 기본 브라우저)으로 연다. 이 창을 닫으면 서버가 꺼진다.
cd /d "%~dp0"
set URL=http://localhost:8765
if "%~1"==":open" goto open
title 홍수량 웹앱 서버 (이 창을 닫으면 종료)

where python >nul 2>nul
if errorlevel 1 (
  echo [오류] 파이썬을 찾지 못했습니다. python.org 에서 설치한 뒤 "설치.bat" 을 실행하세요.
  pause
  exit /b 1
)
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
"%PY%" -c "import fastapi, uvicorn, ezdxf, pyproj, shapefile, shapely" >nul 2>nul
if errorlevel 1 (
  echo [오류] 필요한 패키지가 없습니다. 먼저 "설치.bat" 을 실행하세요.
  pause
  exit /b 1
)

netstat -ano | findstr ":8765" | findstr "LISTENING" >nul
if not errorlevel 1 (
  echo 서버가 이미 켜져 있습니다. 브라우저만 엽니다.
  call :open
  exit /b 0
)

findstr /v /b "#" kakao_key.txt 2>nul | findstr /r "[A-Za-z0-9]" >nul
if errorlevel 1 (
  echo [안내] kakao_key.txt 에 카카오 JavaScript 키가 없습니다. 지도는 오픈 지도로 표시됩니다.
) else (
  echo 카카오맵 키: kakao_key.txt 사용
)

start "" /b cmd /c "timeout /t 4 /nobreak >nul & call "%~f0" :open"
echo 서버 시작: %URL%   (끄려면 이 창을 닫거나 Ctrl+C)
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8765
exit /b 0

:open
set CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe
if not exist "%CHROME%" set CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe
if not exist "%CHROME%" set CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe
if exist "%CHROME%" (start "" "%CHROME%" "%URL%") else (start "" "%URL%")
exit /b 0
