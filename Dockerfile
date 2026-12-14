FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng tzdata ca-certificates python3-flask python3-pil python3-requests python3-yaml gunicorn && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY app .
ENV OMP_THREAD_LIMIT=1 TZ=Europe/Vienna
CMD ["gunicorn","--threads","4","--timeout","180","-b","0.0.0.0:8000","main:app"]
