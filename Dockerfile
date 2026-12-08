FROM node:22-bookworm-slim AS frontend-build

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    FRONTEND_DIST=/app/frontend/dist \
    UPLOAD_DIR=/data/uploads \
    SESSION_COOKIE_SECURE=true \
    TRUST_PROXY=true

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN python -m pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/ /app/backend/
COPY database/oralamp.sql /app/database/oralamp.sql
COPY --from=frontend-build /app/frontend/dist /app/frontend/dist

RUN python /app/backend/fetch_model_assets.py

RUN python -c "from pathlib import Path; p=Path('/app/backend/ml/weights'); required={'hybrid_convnext_effv2_attention_BEST.keras':100_000_000,'hybrid_convnext_effv2_attention_gate_reference.npy':1_000_000,'hybrid_convnext_effv2_attention_gate.json':1,'hybrid_convnext_effv2_attention_threshold.json':1}; missing=[name for name,size in required.items() if not (p/name).is_file() or (p/name).stat().st_size < size]; raise SystemExit('Missing model artifacts or Git LFS pointers: '+', '.join(missing) if missing else 0)"

WORKDIR /app/backend
EXPOSE 8080
CMD ["sh", "-c", "python init_db.py && exec gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 4 --timeout 180 --access-logfile - --error-logfile - wsgi:app"]
