FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# One thread per job: the API already runs several jobs side by side.
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api ./api
COPY core ./core
COPY models ./models
COPY tools ./tools
COPY config.py main.py ./

RUN install -d -o 10001 -g 10001 /uploads
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=15s --start-period=60s --start-interval=3s --retries=3 \
  CMD ["python", "-S", "-c", "import http.client as h, sys; c = h.HTTPConnection('127.0.0.1', 8000, timeout=12); c.request('GET', '/health'); sys.exit(c.getresponse().status != 200)"]

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--no-server-header", "--ws-max-size", "65536", \
     "--timeout-graceful-shutdown", "20"]
