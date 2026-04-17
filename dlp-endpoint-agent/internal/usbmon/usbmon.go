// Package usbmon, USB cihaz takma/cikarma olaylarini izler.
// DLP bakis acisi: Sadece kullanici tarafindan belirlenen volume name'i
// content olarak taranir (false positive onlemek icin).
// Boyut, zaman damgasi gibi sistem metadatasi URL'de kalir.
package usbmon

import (
	"fmt"
	"log"
	"os/exec"
	"runtime"
	"strings"
	"time"
)

type USBEvent struct {
	FilePath  string `json:"file_path"`
	EventType string `json:"event_type"`
	Content   string `json:"content"`
	IsBinary  bool   `json:"is_binary"`
	FileType  string `json:"file_type"`
}

type Monitor struct {
	Events    chan USBEvent
	done      chan struct{}
	lastState map[string]string
}

func New() *Monitor {
	return &Monitor{
		Events:    make(chan USBEvent, 50),
		done:      make(chan struct{}),
		lastState: make(map[string]string),
	}
}

func (m *Monitor) Start() {
	if runtime.GOOS != "windows" {
		log.Println("[USB] Bu OS'de USB izleme desteklenmiyor")
		return
	}
	go m.pollLoop()
	log.Println("[USB] USB izleme baslatildi (3 saniye polling)")
}

func (m *Monitor) pollLoop() {
	defer close(m.Events)
	ticker := time.NewTicker(3 * time.Second)
	defer ticker.Stop()

	m.lastState = m.getRemovableDrives()

	for {
		select {
		case <-ticker.C:
			m.checkChanges()
		case <-m.done:
			return
		}
	}
}

func (m *Monitor) getRemovableDrives() map[string]string {
	drives := make(map[string]string)
	cmd := exec.Command("powershell", "-Command",
		`Get-WmiObject Win32_LogicalDisk | Where-Object {$_.DriveType -eq 2} | ForEach-Object { "$($_.DeviceID)|$($_.VolumeName)|$($_.Size)" }`)
	out, err := cmd.Output()
	if err != nil {
		return drives
	}
	for _, line := range strings.Split(string(out), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		parts := strings.Split(line, "|")
		if len(parts) >= 2 {
			driveLetter := parts[0]
			volumeName := parts[1]
			size := ""
			if len(parts) >= 3 {
				size = parts[2]
			}
			drives[driveLetter] = fmt.Sprintf("%s|%s", volumeName, size)
		}
	}
	return drives
}

func (m *Monitor) checkChanges() {
	current := m.getRemovableDrives()

	for drive, info := range current {
		if _, existed := m.lastState[drive]; !existed {
			parts := strings.Split(info, "|")
			volumeName := "Adsiz"
			if len(parts) >= 1 && parts[0] != "" {
				volumeName = parts[0]
			}

			// Content: SADECE kullanici tarafindan belirlenen volume name
			// Boyut ve zaman damgasi FilePath'e metadata olarak gomulu
			log.Printf("[USB] TAKILDI: %s (%s)", drive, volumeName)
			m.Events <- USBEvent{
				FilePath:  fmt.Sprintf("USB://%s/%s", drive, volumeName),
				EventType: "USB_CONNECTED",
				Content:   fmt.Sprintf("USB Cihaz Takildi: %s", volumeName),
				IsBinary:  false,
				FileType:  "USB_EVENT",
			}
		}
	}

	for drive, info := range m.lastState {
		if _, exists := current[drive]; !exists {
			parts := strings.Split(info, "|")
			volumeName := "Adsiz"
			if len(parts) >= 1 && parts[0] != "" {
				volumeName = parts[0]
			}

			log.Printf("[USB] CIKARILDI: %s (%s)", drive, volumeName)
			m.Events <- USBEvent{
				FilePath:  fmt.Sprintf("USB://%s/%s", drive, volumeName),
				EventType: "USB_DISCONNECTED",
				Content:   fmt.Sprintf("USB Cihaz Cikarildi: %s", volumeName),
				IsBinary:  false,
				FileType:  "USB_EVENT",
			}
		}
	}

	m.lastState = current
}

func (m *Monitor) Stop() {
	close(m.done)
}