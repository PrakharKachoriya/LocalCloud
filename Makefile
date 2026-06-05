# LocalCloud Makefile
# Usage: make <target>

BINARY     := localcloud
GO_FILES   := $(shell find . -name "*.go" -not -path "./vendor/*")
WEB_DIR    := web
DIST_DIR   := web/dist
DATA_DIR   := data
PORT       ?= 8080

.PHONY: all build run dev clean deps test docker docker-run stop logs help

# ── Default ──────────────────────────────────────────────────────────────────

all: build

# ── Build ─────────────────────────────────────────────────────────────────────

## build: Build React then compile Go binary with embedded SPA
build: web-build go-build

## web-build: Build the React frontend (outputs to web/dist/)
web-build:
	@echo "→ Building React..."
	@cd $(WEB_DIR) && npm run build --silent
	@echo "✓ React built → $(DIST_DIR)"

## go-build: Compile the Go binary (requires web/dist to exist)
go-build:
	@echo "→ Compiling Go..."
	@go build -ldflags="-s -w" -o $(BINARY) .
	@echo "✓ Binary → ./$(BINARY)"

## run: Build everything and start the server
run: build
	@echo "→ Starting LocalCloud on http://localhost:$(PORT)"
	@PORT=$(PORT) ./$(BINARY)

## go-run: Run Go without rebuilding React (fast restart)
go-run:
	@go build -o $(BINARY) . && PORT=$(PORT) ./$(BINARY)

# ── Development ───────────────────────────────────────────────────────────────

## dev: Run Go + Vite dev server concurrently (hot reload for React)
dev:
	@echo "→ Starting dev mode..."
	@echo "   Go API    : http://localhost:$(PORT)"
	@echo "   Vite (HMR): http://localhost:5173"
	@$(MAKE) -j2 dev-go dev-web

dev-go:
	@which air > /dev/null 2>&1 \
		&& air \
		|| (go build -o $(BINARY) . && PORT=$(PORT) ./$(BINARY))

dev-web:
	@cd $(WEB_DIR) && npm run dev

## install-air: Install air (Go hot reload)
install-air:
	@go install github.com/air-verse/air@latest
	@echo "✓ air installed — run 'make dev' for hot reload"

# ── Dependencies ──────────────────────────────────────────────────────────────

## deps: Install all Go and Node dependencies
deps: deps-go deps-web

## deps-go: Download Go modules
deps-go:
	@echo "→ Installing Go dependencies..."
	@GOPROXY=https://goproxy.io,direct go mod download
	@echo "✓ Go deps ready"

## deps-web: Install npm packages
deps-web:
	@echo "→ Installing Node dependencies..."
	@cd $(WEB_DIR) && npm install --silent
	@echo "✓ Node deps ready"

## tidy: Tidy Go modules and update go.sum
tidy:
	@go mod tidy

# ── Testing ───────────────────────────────────────────────────────────────────

## test: Run the Playwright test suite (requires server running)
test:
	@echo "→ Running Playwright tests..."
	@which node > /dev/null || (echo "✗ Node.js required" && exit 1)
	@if ! curl -sf http://localhost:$(PORT)/ > /dev/null 2>&1; then \
		echo "✗ Server not running — start with 'make run' first"; \
		exit 1; \
	fi
	@cd ~/.claude/jobs/ba5124a6/tmp && node clean_test.mjs

## test-types: TypeScript type check (no emit)
test-types:
	@echo "→ Checking TypeScript..."
	@cd $(WEB_DIR) && npx tsc --noEmit
	@echo "✓ No type errors"

## lint-go: Run go vet
lint-go:
	@echo "→ Running go vet..."
	@go vet ./...
	@echo "✓ go vet passed"

# ── Docker ────────────────────────────────────────────────────────────────────

## docker: Build the Docker image
docker:
	@echo "→ Building Docker image..."
	@docker build -t localcloud:latest .
	@echo "✓ Image built: localcloud:latest"
	@docker images localcloud:latest

## docker-run: Run the Docker image
docker-run:
	@echo "→ Starting LocalCloud in Docker..."
	@HOST_DATA_DIR=$(shell pwd)/$(DATA_DIR) docker compose up -d
	@echo "✓ Running at http://localhost:$(PORT)"

## docker-stop: Stop the Docker container
docker-stop:
	@docker compose down
	@echo "✓ Stopped"

## docker-logs: Stream container logs
docker-logs:
	@docker compose logs -f localcloud

# ── Utilities ────────────────────────────────────────────────────────────────

## clean: Remove build artifacts
clean:
	@rm -f $(BINARY)
	@rm -rf $(DIST_DIR)
	@echo "✓ Cleaned"

## clean-data: Remove runtime data (WARNING: deletes DB and all resources)
clean-data:
	@read -p "Delete all LocalCloud data? [y/N] " yn; \
	[ "$$yn" = "y" ] && rm -rf $(DATA_DIR)/localcloud*.db $(DATA_DIR)/lambda $(DATA_DIR)/rds $(DATA_DIR)/sf && echo "✓ Data cleared" || echo "Cancelled"

## stop: Kill any server running on PORT
stop:
	@fuser -k $(PORT)/tcp 2>/dev/null && echo "✓ Stopped server on :$(PORT)" || echo "No server on :$(PORT)"

## logs: Tail the server log
logs:
	@tail -f /tmp/localcloud.log 2>/dev/null || echo "No log file found"

## push: Commit everything and push to GitHub
push:
	@git add -A
	@git status --short
	@read -p "Commit message: " msg; git commit -m "$$msg"
	@git push origin main
	@echo "✓ Pushed to GitHub"

## version: Show versions of key tools
version:
	@echo "Go:      $$(go version)"
	@echo "Node:    $$(node --version)"
	@echo "npm:     $$(npm --version)"
	@echo "Docker:  $$(docker --version)"
	@echo "Git:     $$(git --version)"

# ── Help ─────────────────────────────────────────────────────────────────────

## help: Show this help
help:
	@echo ""
	@echo "LocalCloud — Make targets:"
	@echo ""
	@grep -E '^## ' Makefile | sed 's/## /  /' | column -t -s ':'
	@echo ""
