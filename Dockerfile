FROM python:3.12-slim-bookworm AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN useradd -m desk && mkdir workspace && chown desk:desk workspace

FROM base AS model
RUN --mount=type=secret,id=ca,target=/run/ca,mode=0444 \
    if [ -e /run/ca ]; then export SSL_CERT_FILE=/run/ca; fi && \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get -o Acquire::https::CAInfo=${SSL_CERT_FILE:-/etc/ssl/certs/ca-certificates.crt} update && \
    apt-get -o Acquire::https::CAInfo=${SSL_CERT_FILE:-/etc/ssl/certs/ca-certificates.crt} install -y --no-install-recommends libgomp1 && \
    rm -rf /var/lib/apt/lists/*
COPY model.py .
RUN --mount=type=secret,id=ca,target=/run/ca \
    if [ -e /run/ca ]; then export SSL_CERT_FILE=/run/ca; fi && python model.py
USER desk
CMD ["/app/bin/llama-server", "-m", "/app/qwen.gguf", "--alias", "qwen3", "--host", "0.0.0.0", "--port", "8080", "-c", "4096", "-t", "2", "-np", "1", "--reasoning", "off"]

FROM base AS app
COPY requirements.txt .
RUN --mount=type=secret,id=ca,target=/run/ca \
    if [ -e /run/ca ]; then export PIP_CERT=/run/ca; fi && pip install --no-cache-dir -r requirements.txt
USER desk
CMD ["python","-m","uvicorn","api:app","--host","0.0.0.0","--port","8000"]
