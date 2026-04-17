// Package netmon, aktif TCP baglantilarini izler.
// DLP bakis acisi: IP adresi ve port FilePath'de kalir (URL),
// content alaninda taranacak hassas veri olmaz (false positive yok).
package netmon

import (
	"fmt"
	"log"
	"os/exec"
	"regexp"
	"runtime"
	"strings"
	"time"
)

type NetworkEvent struct {
	FilePath  string `json:"file_path"`
	EventType string `json:"event_type"`
	Content   string `json:"content"`
	IsBinary  bool   `json:"is_binary"`
	FileType  string `json:"file_type"`
}

type Monitor struct {
	Events     chan NetworkEvent
	done       chan struct{}
	lastConns  map[string]bool
	privateIPs *regexp.Regexp
	knownPorts map[string]string
}

func New() *Monitor {
	privateRegex := regexp.MustCompile(`^(10\.|172\.(1[6-9]|2[0-9]|3[01])\.|192\.168\.|127\.|0\.0\.0\.0|::1|fe80:)`)
	return &Monitor{
		Events:     make(chan NetworkEvent, 50),
		done:       make(chan struct{}),
		lastConns:  make(map[string]bool),
		privateIPs: privateRegex,
		knownPorts: map[string]string{
			"80": "HTTP", "443": "HTTPS", "21": "FTP", "22": "SSH",
			"25": "SMTP", "3306": "MySQL", "5432": "PostgreSQL",
			"6379": "Redis", "27017": "MongoDB",
			"8080": "HTTP-Alt", "8000": "HTTP-Alt",
		},
	}
}

func (m *Monitor) Start() {
	if runtime.GOOS != "windows" {
		log.Println("[NETWORK] Bu OS'de network izleme desteklenmiyor")
		return
	}
	go m.pollLoop()
	log.Println("[NETWORK] Network izleme baslatildi (5 saniye polling)")
}

func (m *Monitor) pollLoop() {
	defer close(m.Events)
	ticker := time.NewTicker(5 * time.Second)
	defer ticker.Stop()

	m.lastConns = m.getActiveConnections()

	for {
		select {
		case <-ticker.C:
			m.checkConnections()
		case <-m.done:
			return
		}
	}
}

func (m *Monitor) getActiveConnections() map[string]bool {
	conns := make(map[string]bool)
	cmd := exec.Command("netstat", "-n", "-p", "tcp")
	out, err := cmd.Output()
	if err != nil {
		return conns
	}
	lines := strings.Split(string(out), "\n")
	for _, line := range lines {
		if !strings.Contains(line, "ESTABLISHED") {
			continue
		}
		fields := strings.Fields(line)
		if len(fields) < 4 {
			continue
		}
		remoteAddr := fields[2]
		host := strings.Split(remoteAddr, ":")[0]
		if m.privateIPs.MatchString(host) {
			continue
		}
		conns[remoteAddr] = true
	}
	return conns
}

func (m *Monitor) checkConnections() {
	current := m.getActiveConnections()

	for conn := range current {
		if !m.lastConns[conn] {
			parts := strings.Split(conn, ":")
			host := conn
			port := "?"
			if len(parts) >= 2 {
				host = parts[0]
				port = parts[1]
			}
			protocol := m.knownPorts[port]
			if protocol == "" {
				protocol = "TCP"
			}

			log.Printf("[NETWORK] YENI BAGLANTI: %s (%s)", conn, protocol)

			// Content: sadece protokol adi (taranabilecek rakam yok)
			// IP adresi FilePath'de, detay EventType'de
			m.Events <- NetworkEvent{
				FilePath:  fmt.Sprintf("NETWORK://%s:%s", host, port),
				EventType: "OUTBOUND_CONNECTION",
				Content:   fmt.Sprintf("Harici baglanti: %s protokolu", protocol),
				IsBinary:  false,
				FileType:  "NETWORK_EVENT",
			}
		}
	}
	m.lastConns = current
}

func (m *Monitor) Stop() {
	close(m.done)
}