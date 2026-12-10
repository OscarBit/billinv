FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home --shell /sbin/nologin appuser

COPY siigo_mock/requirements.txt /app/siigo_mock/requirements.txt
RUN pip install --no-cache-dir -r /app/siigo_mock/requirements.txt

COPY siigo_mock /app/siigo_mock

RUN chown -R appuser:appuser /app

USER appuser

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health')" || exit 1

CMD ["uvicorn", "siigo_mock.main:app", "--host", "0.0.0.0", "--port", "8001"]
