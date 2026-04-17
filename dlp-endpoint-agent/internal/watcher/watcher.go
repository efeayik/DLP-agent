package watcher

import (
	"encoding/base64"
	"fmt"
	"io"
	"log"
	"os"
	"path/filepath"
	"runtime/debug"
	"strings"
	"sync"
	"time"

	"dlp-endpoint-agent/internal/config"
	"github.com/fsnotify/fsnotify"
)

type FileEvent struct {
	FilePath  string `json:"file_path"`
	EventType string `json:"event_type"`
	Content   string `json:"content"`
	IsBinary  bool   `json:"is_binary"`
	FileType  string `json:"file_type"`
}

type Watcher struct {
	cfg            *config.Config
	fsWatcher      *fsnotify.Watcher
	Events         chan FileEvent
	done           chan struct{}
	debounceMu     sync.Mutex
	debounceTimers map[string]*time.Timer
}

// Binary olarak gonderilecek uzantilar
var binaryExtensions = map[string]string{
	".pdf":  "PDF",
	".docx": "DOCX",
	".xlsx": "XLSX",
	".xls":  "XLSX",
	".png":  "IMAGE",
	".jpg":  "IMAGE",
	".jpeg": "IMAGE",
	".bmp":  "IMAGE",
	".tiff": "IMAGE",
}

// Text olarak gonderilecek uzantilar
var textExtensions = map[string]bool{
	".txt": true, ".csv": true, ".log": true, ".json": true,
	".xml": true, ".html": true, ".md": true, ".py": true,
	".go": true, ".js": true, ".yaml": true, ".yml": true,
}

func New(cfg *config.Config) (*Watcher, error) {
	fsw, err := fsnotify.NewWatcher()
	if err != nil {
		return nil, fmt.Errorf("fsnotify watcher olusturulamadi: %w", err)
	}
	return &Watcher{
		cfg:            cfg,
		fsWatcher:      fsw,
		Events:         make(chan FileEvent, cfg.EventBufferSize),
		done:           make(chan struct{}),
		debounceTimers: make(map[string]*time.Timer),
	}, nil
}

func (w *Watcher) Start() error {
	if err := os.MkdirAll(w.cfg.WatchDir, 0755); err != nil {
		return fmt.Errorf("dizin olusturulamadi: %w", err)
	}
	absPath, err := filepath.Abs(w.cfg.WatchDir)
	if err != nil {
		return fmt.Errorf("mutlak yol alinamadi: %w", err)
	}
	if err := w.fsWatcher.Add(absPath); err != nil {
		return fmt.Errorf("dizin izlemeye eklenemedi: %w", err)
	}
	log.Printf("[WATCHER] Izleme baslatildi: %s", absPath)
	go w.eventLoop()
	return nil
}

func (w *Watcher) eventLoop() {
	defer close(w.Events)
	for {
		select {
		case event, ok := <-w.fsWatcher.Events:
			if !ok {
				return
			}
			w.debounceEvent(event)
		case err, ok := <-w.fsWatcher.Errors:
			if !ok {
				return
			}
			log.Printf("[WATCHER] Hata: %v", err)
		case <-w.done:
			return
		}
	}
}

func (w *Watcher) debounceEvent(event fsnotify.Event) {
	if !event.Has(fsnotify.Create) && !event.Has(fsnotify.Write) {
		return
	}

	eventType := "MODIFIED"
	if event.Has(fsnotify.Create) {
		eventType = "CREATED"
	}

	w.debounceMu.Lock()
	defer w.debounceMu.Unlock()

	if timer, exists := w.debounceTimers[event.Name]; exists {
		timer.Stop()
	}

	w.debounceTimers[event.Name] = time.AfterFunc(1*time.Second, func() {
		w.debounceMu.Lock()
		delete(w.debounceTimers, event.Name)
		w.debounceMu.Unlock()
		w.processFile(event.Name, eventType)
	})
}

// Dosya uzantisina gore binary mi yoksa text mi belirle
func detectFileType(filePath string) (fileType string, isBinary bool) {
	ext := strings.ToLower(filepath.Ext(filePath))
	if ft, ok := binaryExtensions[ext]; ok {
		return ft, true
	}
	if textExtensions[ext] {
		return "TEXT", false
	}
	return "UNKNOWN", false
}

func (w *Watcher) processFile(filePath string, eventType string) {
	log.Printf("[WATCHER] Isleniyor: %s -> %s", eventType, filePath)

	content, err := w.readFileWithRetry(filePath, 5, 500*time.Millisecond)
	if err != nil {
		log.Printf("[WATCHER] Dosya okunamadi: %v", err)
		return
	}

	if len(content) == 0 {
		return
	}

	fileType, isBinary := detectFileType(filePath)
	log.Printf("[WATCHER] Dosya turu: %s (binary: %v)", fileType, isBinary)

	// Binary ise base64 encode et
	var encodedContent string
	if isBinary {
		encodedContent = base64.StdEncoding.EncodeToString(content)
	} else {
		encodedContent = string(content)
	}

	fileEvent := FileEvent{
		FilePath:  filePath,
		EventType: eventType,
		Content:   encodedContent,
		IsBinary:  isBinary,
		FileType:  fileType,
	}

	select {
	case w.Events <- fileEvent:
		log.Printf("[WATCHER] Event kuyruga eklendi: %s (%d bytes, %s)", filePath, len(content), fileType)
	default:
		log.Printf("[WATCHER] UYARI: Buffer dolu, olay atlandi: %s", filePath)
	}

	if len(content) > 1*1024*1024 {
		content = nil
		debug.FreeOSMemory()
	}
}

func (w *Watcher) readFileWithRetry(filePath string, maxRetries int, delay time.Duration) ([]byte, error) {
	var lastSize int64 = -1

	for attempt := 0; attempt < maxRetries; attempt++ {
		info, err := os.Stat(filePath)
		if err != nil {
			if os.IsNotExist(err) {
				return nil, nil
			}
			time.Sleep(delay)
			continue
		}

		if info.IsDir() {
			return nil, nil
		}

		if info.Size() > w.cfg.MaxFileSize {
			log.Printf("[WATCHER] Dosya cok buyuk, atlaniyor: %s (%d bytes)", filePath, info.Size())
			return nil, nil
		}

		if info.Size() == 0 {
			time.Sleep(delay)
			continue
		}

		currentSize := info.Size()
		if currentSize == lastSize {
			return w.readFileStreamed(filePath, currentSize)
		}

		lastSize = currentSize
		log.Printf("[WATCHER] Dosya yazimi devam ediyor, bekleniyor... (deneme %d/%d, boyut: %d)", attempt+1, maxRetries, currentSize)
		time.Sleep(delay)
	}

	return w.readFileStreamed(filePath, lastSize)
}

func (w *Watcher) readFileStreamed(filePath string, expectedSize int64) ([]byte, error) {
	file, err := os.Open(filePath)
	if err != nil {
		return nil, fmt.Errorf("dosya acilamadi: %w", err)
	}
	defer file.Close()

	if expectedSize > 0 && expectedSize < 32*1024 {
		return io.ReadAll(file)
	}

	buf := make([]byte, 0, expectedSize)
	readBuf := make([]byte, 64*1024)
	for {
		n, err := file.Read(readBuf)
		if n > 0 {
			buf = append(buf, readBuf[:n]...)
		}
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, fmt.Errorf("dosya okuma hatasi: %w", err)
		}
	}
	return buf, nil
}

func (w *Watcher) Stop() error {
	close(w.done)
	w.debounceMu.Lock()
	for path, timer := range w.debounceTimers {
		timer.Stop()
		delete(w.debounceTimers, path)
	}
	w.debounceMu.Unlock()
	return w.fsWatcher.Close()
}