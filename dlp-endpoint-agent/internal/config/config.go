package config

import "time"

type Config struct {
	WatchDir        string
	BackendURL      string
	HTTPTimeout     time.Duration
	MaxFileSize     int64
	WorkerCount     int
	EventBufferSize int
	APIKey          string // Backend ile guvenli iletisim icin API anahtari
}

func DefaultConfig() *Config {
	return &Config{
		WatchDir:        "./test_dir",
		BackendURL:      "http://localhost:8000/analyze",
		HTTPTimeout:     10 * time.Second,
		MaxFileSize:     10 * 1024 * 1024,
		WorkerCount:     2,
		EventBufferSize: 100,
		APIKey:          "dlp-agent-secret-key-2024", // Productionda env variable olacak
	}
}