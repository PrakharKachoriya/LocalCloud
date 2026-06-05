FROM python:3.11-slim

# Install Docker CLI (to talk to host daemon via socket)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates \
    && curl -fsSL https://download.docker.com/linux/static/stable/x86_64/docker-27.3.1.tgz \
    | tar -xz --strip-components=1 -C /usr/local/bin docker/docker \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps (cached layer)
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY backend/ ./backend/

# Data directory (overridden by volume mount at runtime)
RUN mkdir -p /app/data/buckets /app/data/lambda /app/data/rds \
             /app/data/nginx_configs /app/data/dns /app/data/sf

EXPOSE 8080

WORKDIR /app/backend

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
