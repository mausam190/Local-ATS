FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends antiword ocrmypdf tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN install -d -m 700 -o 65532 -g 65532 /var/lib/ats
COPY pyproject.toml .
COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations
RUN pip install --no-cache-dir .
USER 65532:65532
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
