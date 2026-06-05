package main

import (
	"context"
	"embed"
	"io/fs"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"time"

	"github.com/gin-contrib/cors"
	"github.com/gin-gonic/gin"

	"github.com/PrakharKachoriya/LocalCloud/internal/config"
	"github.com/PrakharKachoriya/LocalCloud/internal/db"
	"github.com/PrakharKachoriya/LocalCloud/internal/handlers"
)

//go:embed all:web/dist
var webFS embed.FS

func main() {
	cfg := config.Load()

	// Ensure data dirs exist
	for _, d := range []string{"lambda", "rds", "sf", "nginx_configs", "dns", "buckets"} {
		os.MkdirAll(filepath.Join(cfg.DataDir, d), 0755)
	}

	// Init DB
	if err := db.Init(cfg.DBPath); err != nil {
		log.Fatalf("DB init failed: %v", err)
	}
	log.Println("Database initialised at", cfg.DBPath)

	// Init services
	handlers.InitServices(cfg)

	gin.SetMode(gin.ReleaseMode)
	r := gin.New()
	r.Use(gin.Logger(), gin.Recovery())
	r.Use(cors.New(cors.Config{
		AllowOrigins:     []string{"http://localhost:5173", "http://localhost:8080"},
		AllowMethods:     []string{"GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"},
		AllowHeaders:     []string{"Content-Type", "Authorization"},
		AllowCredentials: true,
	}))

	// API routes
	api := r.Group("/api")
	handlers.RegisterRoutes(api, cfg)

	// WebSocket terminal
	r.GET("/ws/terminal/:id", handlers.TerminalWS)

	// Serve React SPA
	dist, err := fs.Sub(webFS, "web/dist")
	if err != nil {
		log.Println("Warning: React build not embedded, serving API only")
	} else {
		r.NoRoute(func(c *gin.Context) {
			// Try static file first
			path := c.Request.URL.Path
			if _, err := dist.Open(path[1:]); err == nil {
				http.FileServer(http.FS(dist)).ServeHTTP(c.Writer, c.Request)
				return
			}
			// Fallback to index.html for SPA routing
			f, _ := dist.Open("index.html")
			defer f.Close()
			stat, _ := f.(interface{ Stat() (fs.FileInfo, error) })
			if stat != nil {
				info, _ := stat.Stat()
				http.ServeContent(c.Writer, c.Request, "index.html", info.ModTime(), f.(interface {
					Read([]byte) (int, error)
					Seek(int64, int) (int64, error)
				}))
			}
		})
	}

	// Background loops
	go backgroundLoops(cfg)

	addr := "0.0.0.0:" + cfg.Port
	log.Printf("\n  ██╗      ██████╗  ██████╗ █████╗ ██╗      ██████╗██╗      ██████╗ ██╗   ██╗██████╗\n  LocalCloud v2.0  — Go + React\n  Listening on http://%s\n", addr)
	if err := r.Run(addr); err != nil {
		log.Fatal(err)
	}
}

func backgroundLoops(cfg *config.Config) {
	metricsT := time.NewTicker(60 * time.Second)
	asgT := time.NewTicker(30 * time.Second)
	ebT := time.NewTicker(60 * time.Second)
	ecsT := time.NewTicker(30 * time.Second)

	for {
		select {
		case <-metricsT.C:
			handlers.CollectMetrics(context.Background())
		case <-asgT.C:
			handlers.CheckASGs(context.Background())
		case <-ebT.C:
			handlers.CheckScheduledRules(context.Background())
		case <-ecsT.C:
			handlers.SyncECSTasks(context.Background())
		}
	}
}
