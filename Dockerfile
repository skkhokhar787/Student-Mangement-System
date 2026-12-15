FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

COPY . .

RUN addgroup --system app && \
    adduser --system --ingroup app app && \
    mkdir -p /app/instance && \
    chown -R app:app /app

USER app

EXPOSE 5002

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5002/', timeout=3)" || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:5002", "--workers", "2", "app:app"]