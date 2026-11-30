FROM python:3.12-slim
WORKDIR /workspace/tool/backend
COPY tool/backend/requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY tool/backend/app ./app
COPY tool/examples /workspace/tool/examples
COPY QAirline/specs /workspace/QAirline/specs
ENV APITEST_DATA_DIR=/data
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8111"]
