# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models \
    HOME=/home/atlas
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libgomp1 tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 atlas \
    && useradd --uid 10001 --gid 10001 --create-home atlas \
    && mkdir -p /data /models /documents \
    && chown -R atlas:atlas /data /models /documents

COPY requirements-docker.txt ./
# Install the CPU wheel from the official PyTorch index first.
RUN python -m pip install --no-cache-dir --upgrade pip==26.3 setuptools==84.2.1

RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 \
    && python -m pip install --no-cache-dir -r requirements-docker.txt \
    && python -m pip check

COPY --chown=atlas:atlas *.py pytest.ini ./
COPY --chown=atlas:atlas tests/ ./tests/
USER atlas
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
