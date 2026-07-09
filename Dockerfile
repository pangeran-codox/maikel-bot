FROM python:3.11-slim

WORKDIR /app

# curl dipakai buat healthcheck endpoint FastAPI di docker-compose
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies dulu (layer terpisah biar cache efektif kalau cuma source yang berubah)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY . .

RUN chmod +x entrypoint.sh

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]

# Default: jalankan API server (webhook WA, Netwatch, Laravel).
# Buat interface CLI interaktif, override command-nya:
#   docker compose run --rm app python main.py cmd
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
