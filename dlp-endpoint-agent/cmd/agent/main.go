package main

import (
	"log"
	"os"
	"os/signal"
	"syscall"

	"dlp-endpoint-agent/internal/clipmon"
	"dlp-endpoint-agent/internal/config"
	"dlp-endpoint-agent/internal/netmon"
	"dlp-endpoint-agent/internal/sender"
	"dlp-endpoint-agent/internal/usbmon"
	"dlp-endpoint-agent/internal/watcher"
)

func main() {
	log.SetFlags(log.Ldate | log.Ltime | log.Lmicroseconds | log.Lshortfile)
	log.Println("=== DLP Endpoint Agent v2.0 Baslatiliyor ===")

	cfg := config.DefaultConfig()
	log.Printf("[CONFIG] Izlenen dizin : %s", cfg.WatchDir)
	log.Printf("[CONFIG] Backend URL   : %s", cfg.BackendURL)

	// Ortak event kanali - tum monitorler buraya yazar
	unified := make(chan watcher.FileEvent, 200)

	// === 1. Dosya Izleyici ===
	w, err := watcher.New(cfg)
	if err != nil {
		log.Fatalf("Watcher olusturulamadi: %v", err)
	}
	if err := w.Start(); err != nil {
		log.Fatalf("Watcher baslatilamadi: %v", err)
	}
	go forwardFileEvents(w.Events, unified)

	// === 2. USB Izleyici ===
	usbMonitor := usbmon.New()
	usbMonitor.Start()
	go forwardUSBEvents(usbMonitor.Events, unified)

	// === 3. Clipboard Izleyici ===
	clipMonitor := clipmon.New()
	clipMonitor.Start()
	go forwardClipboardEvents(clipMonitor.Events, unified)

	// === 4. Network Izleyici ===
	netMonitor := netmon.New()
	netMonitor.Start()
	go forwardNetworkEvents(netMonitor.Events, unified)

	// === 5. Sender ===
	s := sender.New(cfg)
	s.StartWorkers(unified)

	log.Println("=== Tum monitorler aktif. Durdurmak icin Ctrl+C ===")

	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)
	sig := <-sigChan
	log.Printf("Sinyal alindi: %v, kapatiliyor...", sig)

	w.Stop()
	usbMonitor.Stop()
	clipMonitor.Stop()
	netMonitor.Stop()
	s.Stop()
	close(unified)

	log.Println("=== Agent kapatildi ===")
}

// Farkli monitor kanallarini ortak kanala yonlendir
func forwardFileEvents(src <-chan watcher.FileEvent, dst chan<- watcher.FileEvent) {
	for ev := range src {
		dst <- ev
	}
}

func forwardUSBEvents(src <-chan usbmon.USBEvent, dst chan<- watcher.FileEvent) {
	for ev := range src {
		dst <- watcher.FileEvent{
			FilePath:  ev.FilePath,
			EventType: ev.EventType,
			Content:   ev.Content,
			IsBinary:  ev.IsBinary,
			FileType:  ev.FileType,
		}
	}
}

func forwardClipboardEvents(src <-chan clipmon.ClipboardEvent, dst chan<- watcher.FileEvent) {
	for ev := range src {
		dst <- watcher.FileEvent{
			FilePath:  ev.FilePath,
			EventType: ev.EventType,
			Content:   ev.Content,
			IsBinary:  ev.IsBinary,
			FileType:  ev.FileType,
		}
	}
}

func forwardNetworkEvents(src <-chan netmon.NetworkEvent, dst chan<- watcher.FileEvent) {
	for ev := range src {
		dst <- watcher.FileEvent{
			FilePath:  ev.FilePath,
			EventType: ev.EventType,
			Content:   ev.Content,
			IsBinary:  ev.IsBinary,
			FileType:  ev.FileType,
		}
	}
}