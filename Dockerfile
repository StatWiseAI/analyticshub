FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production DATA_DIR=/data/datasets
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && mkdir -p /data/datasets /app/instance && chown -R app /data /app/instance
USER app
EXPOSE 8080
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:'+__import__('os').environ.get('PORT','8080')+'/health')" || exit 1
# Single process with threads: the login throttle and dataset cache live in memory.
CMD exec gunicorn wsgi:app --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 8 --timeout 120
