# 홍수량·통수능 웹앱 - 리눅스 서버에서 32비트 Windows 콘솔 프로그램(HEC-1 등)을 Wine 으로 실행
FROM python:3.12-slim-bookworm

RUN dpkg --add-architecture i386 \
 && apt-get update \
 && apt-get install -y --no-install-recommends wine wine32 \
 && rm -rf /var/lib/apt/lists/*

ENV WINEDEBUG=-all \
    WINEPREFIX=/opt/wine \
    PYTHONUNBUFFERED=1
RUN wineboot --init 2>/dev/null || true

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY engine engine
COPY app app
COPY examples examples
COPY tests tests

# 빌드 때 HEC-1 이 Wine 에서 실제로 도는지 확인 (실패하면 이미지 빌드 중단)
RUN python tests/smoke_wine.py

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
