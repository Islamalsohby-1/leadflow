FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LEADFLOW_HOST=0.0.0.0 \
    PORT=8765

WORKDIR /app

COPY app ./app
COPY requirements.txt ./requirements.txt

RUN pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /app/data

EXPOSE 8765

VOLUME ["/app/data"]

CMD ["uvicorn", "app.api_app:app", "--host", "0.0.0.0", "--port", "8765", "--proxy-headers", "--forwarded-allow-ips=*"]
