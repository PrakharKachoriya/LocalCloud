<div align="center">

```
  ██╗      ██████╗  ██████╗ █████╗ ██╗      ██████╗██╗      ██████╗ ██╗   ██╗██████╗
  ██║     ██╔═══██╗██╔════╝██╔══██╗██║     ██╔════╝██║     ██╔═══██╗██║   ██║██╔══██╗
  ██║     ██║   ██║██║     ███████║██║     ██║     ██║     ██║   ██║██║   ██║██║  ██║
  ██║     ██║   ██║██║     ██╔══██║██║     ██║     ██║     ██║   ██║██║   ██║██║  ██║
  ███████╗╚██████╔╝╚██████╗██║  ██║███████╗╚██████╗███████╗╚██████╔╝╚██████╔╝██████╔╝
  ╚══════╝ ╚═════╝  ╚═════╝╚═╝  ╚═╝╚══════╝ ╚═════╝╚══════╝ ╚═════╝  ╚═════╝╚═════╝
```

**Your personal AWS — running entirely on Docker.**

[![Go](https://img.shields.io/badge/Go-1.22+-00ADD8?style=flat&logo=go)](https://go.dev)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?style=flat&logo=typescript)](https://typescriptlang.org)
[![Docker](https://img.shields.io/badge/Docker-required-2496ED?style=flat&logo=docker)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-orange.svg)](LICENSE)

</div>

---

LocalCloud is a fully functional local cloud platform that mirrors AWS with 22 services — all running on your own machine via Docker. Spin up "EC2 instances", deploy "Lambda functions", create "DynamoDB tables", manage "IAM users", and more — without touching a real AWS account.

Built to help DevOps engineers and developers understand how cloud infrastructure works under the hood.

## ✨ Features

- **22 AWS-equivalent services** — each with a full API and React UI
- **Single Go binary** — embeds the React SPA, starts in ~50ms
- **Docker-native** — every resource runs as a real Docker container
- **No cloud account needed** — everything local, everything free
- **Containerised** — deploy LocalCloud itself with `docker compose up`

## 🚀 Quick Start

### Prerequisites
- [Go 1.22+](https://go.dev/dl/)
- [Node.js 20+](https://nodejs.org)
- [Docker](https://docs.docker.com/get-docker/) (running)

```bash
# Clone
git clone https://github.com/PrakharKachoriya/LocalCloud
cd LocalCloud

# Build & run (one command)
make run

# Open http://localhost:8080
```

### Docker (no Go/Node needed)
```bash
HOST_DATA_DIR=$(pwd)/data docker compose up -d
# Open http://localhost:8080
```

## 🛠️ Services

| Category | Service | AWS Equivalent | What it does |
|----------|---------|----------------|--------------|
| **Compute** | EC2 Instances | Amazon EC2 | Docker containers as VMs with CPU/memory limits |
| | Auto Scaling | AWS Auto Scaling | CPU-based scale out/in, min/max/desired capacity |
| **Storage** | S3 Storage | Amazon S3 | File buckets with upload/download, object metadata |
| | DynamoDB | Amazon DynamoDB | NoSQL key-value store with partition/sort keys, query, scan |
| **Networking** | VPC & Networks | Amazon VPC | Docker networks as VPCs, subnets, security groups |
| | Load Balancers | AWS ELB | nginx-backed load balancer with round-robin/least-conn/ip-hash |
| | DNS Manager | Amazon Route 53 | DNS zones and records, generates `/etc/hosts` entries |
| **Serverless** | Lambda | AWS Lambda | Run Python/Node/Bash code in isolated Docker containers |
| | API Gateway | Amazon API Gateway | HTTP APIs with Lambda and HTTP proxy integrations |
| | SQS | Amazon SQS | Message queues with visibility timeout mechanics |
| | SNS | Amazon SNS | Pub/sub topics that fan out to SQS queues and HTTP endpoints |
| | Step Functions | AWS Step Functions | ASL state machines: Pass, Task, Wait, Choice, Parallel, Map |
| | EventBridge | Amazon EventBridge | Event buses with schedule (rate/cron) and pattern rules |
| **Databases** | RDS | Amazon RDS | MySQL, PostgreSQL, Redis, MariaDB as Docker containers |
| | ElastiCache | Amazon ElastiCache | Redis 7 and Memcached 1.6 clusters |
| **Containers** | ECS | Amazon ECS | Task definitions and container tasks (Fargate-style) |
| **Security** | IAM | AWS IAM | Users, groups, roles, policies — access key generation |
| | Secrets Manager | AWS Secrets Manager | Encrypted secret storage (AES-GCM) |
| | Parameter Store | AWS SSM | Hierarchical `/path/key` config (String, SecureString, StringList) |
| **IaC** | CloudFormation | AWS CloudFormation | YAML/JSON templates that provision stacks of resources |
| **Observability** | CloudWatch | Amazon CloudWatch | Docker stats metrics — CPU, memory, network per instance |
| | Cost Explorer | AWS Cost Explorer | Simulated billing: compute hours × price + storage |

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Browser  http://localhost:8080                             │
│  React 18 + TypeScript + TanStack Query + Recharts         │
└──────────────────────┬──────────────────────────────────────┘
                       │ HTTP/JSON API
┌──────────────────────▼──────────────────────────────────────┐
│  Go Binary (single file, embeds React SPA)                  │
│  Gin router → Handlers → GORM → SQLite                     │
│  Goroutines for async Docker ops + background loops        │
└──────────────────────┬──────────────────────────────────────┘
                       │ Docker socket / SDK
┌──────────────────────▼──────────────────────────────────────┐
│  Host Docker Daemon                                         │
│  lc-ec2-*   lc-lambda-*   lc-rds-*   lc-ecs-*  ...        │
└─────────────────────────────────────────────────────────────┘
```

**Tech stack:**
| Layer | Technology |
|-------|-----------|
| Backend | Go 1.22 + [Gin](https://github.com/gin-gonic/gin) |
| Database | SQLite via [GORM](https://gorm.io) |
| Docker | [Moby SDK](https://github.com/moby/moby) |
| Frontend | React 18 + TypeScript + [Vite](https://vitejs.dev) |
| Styling | [Tailwind CSS](https://tailwindcss.com) |
| Data fetching | [TanStack Query](https://tanstack.com/query) |
| Charts | [Recharts](https://recharts.org) |
| Encryption | AES-GCM (Go stdlib) |
| Metrics | [gopsutil](https://github.com/shirou/gopsutil) |

## 📁 Project Structure

```
LocalCloud/
├── main.go                  # Entry point — embeds React + starts Gin
├── go.mod / go.sum
├── internal/
│   ├── config/config.go     # Config (port, data dir, host data dir)
│   ├── db/models.go         # All GORM models (22 services)
│   ├── handlers/routes.go   # All HTTP handlers + background loops
│   └── services/util.go     # Crypto, ID gen, port finder utilities
├── web/                     # React SPA
│   ├── src/
│   │   ├── api/client.ts    # Typed API client
│   │   ├── components/      # Layout, Sidebar, shared UI
│   │   ├── pages/           # 24 pages (one per service)
│   │   └── lib/utils.ts     # cn(), fmtDate(), statusColor()
│   ├── package.json
│   └── vite.config.ts
├── backend/                 # Python v1 (FastAPI + Jinja2 — legacy)
├── data/                    # Runtime data (gitignored except .gitkeep)
│   ├── localcloud-v2.db     # SQLite database
│   ├── lambda/              # Lambda handler temp files
│   ├── buckets/             # S3 object storage
│   └── ...
├── Dockerfile               # Multi-stage: node → go → alpine (~50MB)
└── docker-compose.yml
```

## 🔧 Development

```bash
# Install all dependencies
make deps

# Run in development mode (hot reload)
make dev          # starts Go on :8080 + Vite dev server on :5173

# Build production binary (React embedded)
make build

# Run the production build
make run

# Run tests (Playwright)
make test

# Build Docker image
make docker

# Clean build artifacts
make clean
```

### Development mode details

In `make dev`, two processes run concurrently:
1. **Vite dev server** (`web/`) on port 5173 with HMR
2. **Go server** on port 8080 (API only, no embedded SPA)

Vite proxies `/api` and `/ws` to Go at `:8080`. Edit React and see changes instantly. For Go changes, restart with `make go-run` (or install `air` for hot reload).

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `8080` | Server port |
| `HOST_DATA_DIR` | `./data` | Host-side path for Docker bind-mounts (important when containerised) |

### Why `HOST_DATA_DIR`?

Lambda and ECS run code by writing files to `data/lambda/` then mounting them into Docker containers with `-v /path:/handler`. When LocalCloud itself runs inside Docker, the path inside the container (`/app/data/lambda/...`) is different from what the host Docker daemon sees. `HOST_DATA_DIR` tells the Go process what path the host uses, so bind-mounts work correctly.

```bash
# Running containerised:
HOST_DATA_DIR=/home/user/LocalCloud/data docker compose up -d
```

## 🐳 Docker

```bash
# Build the image
docker build -t localcloud .

# Run with Docker socket access
docker run -d \
  -p 8080:8080 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v $(pwd)/data:/app/data \
  -e HOST_DATA_DIR=$(pwd)/data \
  --name localcloud \
  localcloud
```

**Important:** LocalCloud needs access to the Docker socket (`/var/run/docker.sock`) to spin up resources. This gives the container root-equivalent access to the host Docker daemon — run only in trusted environments.

## 📖 How it works

### Lambda execution
Each invocation:
1. Creates a temp dir in `data/lambda/inv-{id}/`
2. Writes the function code (handler.py / handler.js / handler.sh)
3. Runs `docker run --rm -v /path/to/dir:/handler:ro {image} {cmd}`
4. Captures stdout/stderr, exit code, duration
5. Cleans up the temp dir

Cold start = Docker container spin-up (~500ms locally vs ~100ms AWS warm Lambda).

### EC2 instances
Each instance is a Docker container with CPU and memory limits:
- `t1.nano` → `--cpus=0.1 --memory=128m`
- `t1.micro` → `--cpus=0.25 --memory=256m`
- etc.

Instances get IP addresses from the Docker network, exactly like EC2 gets addresses from a VPC.

### Cost simulation
Costs accumulate in real time:
- EC2: `hours_running × instance_price_per_hour`
- RDS: `hours_since_created × class_price_per_hour`
- ELB: `hours_active × 0.008/hr`
- S3: `total_bytes × 0.023/GB/month`

## 🤝 Contributing

1. Fork the repo
2. Create a branch: `git checkout -b feature/my-feature`
3. Make changes
4. Run tests: `make test`
5. Push and open a PR

## 📄 License

MIT — do whatever you want with it.

---

<div align="center">
Built with Go + React + Docker · Made for learning how AWS works under the hood
</div>
