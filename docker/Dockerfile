FROM node:22-alpine AS workspace_assets
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.11-slim AS local
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend backend
COPY frontend frontend
COPY data/processed data/processed
COPY data/raw data/raw
COPY data/corpus_manifest.json data/
RUN useradd --create-home app
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8501
CMD ["streamlit", "run", "frontend/app.py", "--server.address=0.0.0.0"]

FROM local AS workspace
USER root
RUN uv sync --frozen --no-dev --extra api --extra generation --extra agent
COPY --from=workspace_assets /web/dist /app/web/dist
USER app
EXPOSE 8000
CMD ["uvicorn", "backend.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM local AS full
USER root
RUN uv sync --frozen --no-dev --extra full
USER app
