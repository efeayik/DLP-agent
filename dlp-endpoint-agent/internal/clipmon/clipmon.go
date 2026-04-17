// Package clipmon, sistem panosunu (clipboard) izler.
// Her 2 saniyede bir panoyu kontrol eder, icerik degistiginde backend'e gonderir.
// Boylece copy-paste yoluyla hassas veri sizintisini tespit eder.
package clipmon

import (
	"log"
	"os/exec"
	"runtime"
	"strings"
	"time"
)

type ClipboardEvent struct {
	FilePath  string `json:"file_path"`
	EventType string `json:"event_type"`
	Content   string `json:"content"`
	IsBinary  bool   `json:"is_binary"`
	FileType  string `json:"file_type"`
}

type Monitor struct {
	Events       chan ClipboardEvent
	done         chan struct{}
	lastContent  string
	minLength    int // Kisa metinleri atla (ornek: tek harf, 1-2 karakter)
	maxLength    int // Cok buyuk icerikleri kirp
}

func New() *Monitor {
	return &Monitor{
		Events:    make(chan ClipboardEvent, 50),
		done:      make(chan struct{}),
		minLength: 8,      // En az 8 karakter (TC Kimlik ve uzerindeki herseyi yakalar)
		maxLength: 50000,  // 50KB'tan fazlasini kirp
	}
}

func (m *Monitor) Start() {
	if runtime.GOOS != "windows" {
		log.Println("[CLIPBOARD] Bu OS'de clipboard izleme desteklenmiyor")
		return
	}

	go m.pollLoop()
	log.Println("[CLIPBOARD] Clipboard izleme baslatildi (2 saniye polling)")
}

func (m *Monitor) pollLoop() {
	defer close(m.Events)

	ticker := time.NewTicker(2 * time.Second)
	defer ticker.Stop()

	// Ilk okuma (baseline)
	m.lastContent = m.readClipboard()

	for {
		select {
		case <-ticker.C:
			m.checkClipboard()
		case <-m.done:
			return
		}
	}
}

// readClipboard, PowerShell ile pano icerigini okur.
func (m *Monitor) readClipboard() string {
	cmd := exec.Command("powershell", "-Command", "Get-Clipboard")
	out, err := cmd.Output()
	if err != nil {
		return ""
	}
	return strings.TrimRight(string(out), "\r\n")
}

func (m *Monitor) checkClipboard() {
	current := m.readClipboard()

	// Degisiklik yoksa veya cok kisaysa atla
	if current == m.lastContent || len(current) < m.minLength {
		return
	}

	// Cok uzun iceriklerde ilk N karakteri al
	truncated := current
	if len(truncated) > m.maxLength {
		truncated = truncated[:m.maxLength] + "... [kirpildi]"
	}

	log.Printf("[CLIPBOARD] Yeni icerik: %d karakter", len(current))

	m.Events <- ClipboardEvent{
		FilePath:  "CLIPBOARD://system",
		EventType: "CLIPBOARD_CHANGE",
		Content:   truncated,
		IsBinary:  false,
		FileType:  "CLIPBOARD",
	}

	m.lastContent = current
}

func (m *Monitor) Stop() {
	close(m.done)
}