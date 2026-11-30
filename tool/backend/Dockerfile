FROM node:22-slim AS frontend
WORKDIR /frontend
COPY tool/frontend/package*.json ./
RUN npm ci
COPY tool/frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /workspace/tool/backend
COPY tool/backend/requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY tool/backend/app ./app
COPY tool/examples /workspace/tool/examples
COPY QAirline/specs /workspace/QAirline/specs
COPY benchmark/qairline /workspace/benchmark/qairline
COPY --from=frontend /frontend/dist /workspace/tool/frontend/dist
ENV APITEST_DATA_DIR=/data
ENV APITEST_SERVE_UI=true
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8111"]
