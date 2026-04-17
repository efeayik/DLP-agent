package sender

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"runtime"
	"runtime/debug"
	"sync"
	"time"

	"dlp-endpoint-agent/internal/config"
	"dlp-endpoint-agent/internal/watcher"
)

type Sender struct {
	cfg    *config.Config
	client *http.Client
	wg     sync.WaitGroup
	done   chan struct{}
}

type Payload struct {
	FilePath  string `json:"file_path"`
	EventType string `json:"event_type"`
	Content   string `json:"content"`
	Timestamp string `json:"timestamp"`
	AgentID   string `json:"agent_id"`
	IsBinary  bool   `json:"is_binary"`
	FileType  string `json:"file_type"`
}

func New(cfg *config.Config) *Sender {
	transport := &http.Transport{
		MaxIdleConns:        5,
		MaxIdleConnsPerHost: 2,
		IdleConnTimeout:     30 * time.Second,
		DisableCompression:  false,
	}
	return &Sender{
		cfg: cfg,
		client: &http.Client{
			Timeout:   cfg.HTTPTimeout,
			Transport: transport,
		},
		done: make(chan struct{}),
	}
}

func (s *Sender) StartWorkers(events <-chan watcher.FileEvent) {
	for i := 0; i < s.cfg.WorkerCount; i++ {
		s.wg.Add(1)
		go s.worker(i, events)
	}
	log.Printf("[SENDER] %d worker baslatildi", s.cfg.WorkerCount)
	go s.memoryMonitor()
}

func (s *Sender) worker(id int, events <-chan watcher.FileEvent) {
	defer s.wg.Done()
	for {
		select {
		case event, ok := <-events:
			if !ok {
				return
			}
			if err := s.sendEvent(event); err != nil {
				log.Printf("[SENDER] Worker-%d: Gonderim hatasi: %v", id, err)
			}
		case <-s.done:
			return
		}
	}
}

func (s *Sender) sendEvent(event watcher.FileEvent) error {
	payload := Payload{
		FilePath:  event.FilePath,
		EventType: event.EventType,
		Content:   event.Content,
		Timestamp: time.Now().UTC().Format(time.RFC3339),
		AgentID:   "endpoint-agent-01",
		IsBinary:  event.IsBinary,
		FileType:  event.FileType,
	}

	jsonData, err := json.Marshal(payload)
	if err != nil {
		return fmt.Errorf("JSON marshal hatasi: %w", err)
	}

	defer func() { jsonData = nil }()

	req, err := http.NewRequest("POST", s.cfg.BackendURL, bytes.NewBuffer(jsonData))
	if err != nil {
		return fmt.Errorf("HTTP request olusturma hatasi: %w", err)
	}

	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-API-Key", s.cfg.APIKey)

	resp, err := s.client.Do(req)
	if err != nil {
		return fmt.Errorf("HTTP POST hatasi: %w", err)
	}
	defer resp.Body.Close()
	io.Copy(io.Discard, resp.Body)

	if resp.StatusCode == http.StatusUnauthorized {
		return fmt.Errorf("YETKILENDIRME HATASI: API Key gecersiz (HTTP 401)")
	}
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("backend yanit kodu: %d", resp.StatusCode)
	}

	log.Printf("[SENDER] Basariyla gonderildi: %s [%s] (HTTP %d)", event.FilePath, event.FileType, resp.StatusCode)
	return nil
}

func (s *Sender) memoryMonitor() {
	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-ticker.C:
			var memStats runtime.MemStats
			runtime.ReadMemStats(&memStats)
			allocMB := float64(memStats.Alloc) / 1024 / 1024
			sysMB := float64(memStats.Sys) / 1024 / 1024
			log.Printf("[BELLEK] Kullanim: %.2f MB (Alloc) / %.2f MB (Sys) | GC: %d", allocMB, sysMB, memStats.NumGC)
			if allocMB > 40.0 {
				log.Printf("[BELLEK] UYARI: %.2f MB > 40MB esigi, GC tetikleniyor...", allocMB)
				runtime.GC()
				debug.FreeOSMemory()
			}
		case <-s.done:
			return
		}
	}
}

func (s *Sender) Stop() {
	close(s.done)
	s.wg.Wait()
	s.client.CloseIdleConnections()
}