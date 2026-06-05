# ── Stage 1: Build React ──────────────────────────────────────────────────────
FROM node:20-alpine AS web-builder
WORKDIR /app/web
COPY web/package*.json ./
RUN npm ci --silent
COPY web/ ./
RUN npm run build

# ── Stage 2: Build Go ────────────────────────────────────────────────────────
FROM golang:1.22-alpine AS go-builder
WORKDIR /app

# Install build tools for CGO (SQLite needs it)
RUN apk add --no-cache gcc musl-dev

COPY go.mod go.sum ./
RUN go mod download

COPY . .
COPY --from=web-builder /app/web/dist ./web/dist

RUN CGO_ENABLED=1 GOOS=linux go build -ldflags="-s -w" -o localcloud .

# ── Stage 3: Runtime ─────────────────────────────────────────────────────────
FROM alpine:3.19
RUN apk add --no-cache ca-certificates curl docker-cli

WORKDIR /app
COPY --from=go-builder /app/localcloud ./

RUN mkdir -p data/buckets data/lambda data/rds data/sf data/nginx_configs data/dns

EXPOSE 8080
ENV PORT=8080

CMD ["./localcloud"]
