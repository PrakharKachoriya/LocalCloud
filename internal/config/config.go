package config

import (
	"os"
	"path/filepath"
	"runtime"
)

type Config struct {
	Port        string
	DataDir     string
	HostDataDir string // used for Docker bind-mounts when containerised
	DBPath      string
	SecretKey   string
}

func Load() *Config {
	_, filename, _, _ := runtime.Caller(0)
	// project root = two dirs up from internal/config/
	root := filepath.Join(filepath.Dir(filename), "..", "..")

	dataDir := filepath.Join(root, "data")
	if h := os.Getenv("HOST_DATA_DIR"); h != "" {
		// keep dataDir for local writes, HostDataDir for Docker -v args
	} else {
		_ = dataDir
	}

	return &Config{
		Port:        getEnv("PORT", "8080"),
		DataDir:     filepath.Join(root, "data"),
		HostDataDir: getEnv("HOST_DATA_DIR", filepath.Join(root, "data")),
		DBPath:      filepath.Join(root, "data", "localcloud-v2.db"),
	}
}

func getEnv(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
