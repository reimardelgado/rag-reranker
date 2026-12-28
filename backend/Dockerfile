FROM python:3.11.17-slim-bookworm

WORKDIR /app

# Dependencias del sistema (OCR + OpenCV + Tesseract)
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-spa \
    tesseract-ocr-eng \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV TESSERACT_CMD=tesseract

EXPOSE 8088

# Detrás de un proxy inverso: --proxy-headers toma la IP real de X-Forwarded-For,
# pero solo si la petición llega desde una IP de FORWARDED_ALLOW_IPS (por defecto
# 127.0.0.1, es decir, nadie de fuera). Ver docs/widget/puesta-en-marcha.md.
ENV FORWARDED_ALLOW_IPS=127.0.0.1

CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port 8088 --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]