"""
DLP Security Dashboard v4 - Dosya Turu Destegi
11 veri turu + 4 dosya turu (PDF, DOCX, XLSX, OCR)
"""

import tkinter as tk
import json
import threading
import time
import urllib.request
import subprocess
import os

BACKEND_URL = "http://localhost:8000"
POLL_INTERVAL = 2

BACKEND_DIR = r"C:\Users\2003e\dlp-backend"
AGENT_DIR = r"C:\Users\2003e\dlp-endpoint-agent"
TEST_DIR = os.path.join(AGENT_DIR, "test_dir")

STARTUPINFO = subprocess.STARTUPINFO()
STARTUPINFO.dwFlags |= subprocess.STARTF_USESHOWWINDOW
STARTUPINFO.wShowWindow = 0

# Text dosya senaryolari
TEXT_SCENARIOS = {
    "PII": [
        ("TC Kimlik", "#bd5800", "Kullanici TC numarasi: 12345678901"),
        ("E-posta", "#bd5800", "Iletisim: user@example.com"),
        ("Telefon TR", "#bd5800", "Cep: +90 532 123 45 67"),
        ("Pasaport", "#bd5800", "Pasaport No: U12345678"),
    ],
    "FINANCIAL": [
        ("IBAN", "#8b6c17", "Hesap IBAN: TR760001234567890123456789"),
        ("Kredi Karti", "#8b6c17", "Kart: 4532015112830366 CVV: 123"),
    ],
    "CREDENTIAL": [
        ("API Key", "#5c1a7a", "config.api_key = \"sk_live_abcdef1234567890xyz9876\""),
        ("AWS Key", "#5c1a7a", "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"),
        ("JWT", "#5c1a7a", "Bearer eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyIjoiYWRtaW4ifQ.abc123"),
        ("Private Key", "#5c1a7a", "-----BEGIN RSA PRIVATE KEY-----\\nMIIEowIBAAKCAQEA..."),
    ],
    "KARMA": [
        ("IP", "#1a5c7a", "Server: 192.168.1.100 ve 10.0.0.5"),
        ("Coklu", "#da3633", "TC 12345678901, ali@firma.com, 05321234567, AKIAIOSFODNN7EXAMPLE"),
        ("Temiz", "#1a7f37", "Bu dosyada hassas veri yoktur."),
    ],
}

# Dosya turu butonlari (backend'de generate_test_files.py cagrilir)
FILE_TYPE_BUTTONS = [
    ("PDF Olustur", "#c2410c", "pdf"),
    ("DOCX Olustur", "#1e40af", "docx"),
    ("XLSX Olustur", "#15803d", "xlsx"),
]


class DLPDashboard:
    def __init__(self, root):
        self.root = root
        self.root.title("DLP Security Dashboard")
        self.root.geometry("1300x900")
        self.root.configure(bg="#0d1117")
        self.root.minsize(1100, 750)

        self.connected = False
        self.events = []
        self.stats = {"total_scans": 0, "total_detections": 0, "total_blocks": 0, "total_alerts": 0}
        self.last_event_count = 0
        self.test_counter = 1

        self.backend_process = None
        self.agent_process = None

        self.build_ui()
        self.start_polling()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_ui(self):
        main = tk.Frame(self.root, bg="#0d1117")
        main.pack(fill="both", expand=True)

        # HEADER
        header = tk.Frame(main, bg="#0d1117")
        header.pack(fill="x", padx=24, pady=(16, 0))

        left_header = tk.Frame(header, bg="#0d1117")
        left_header.pack(side="left")

        logo_frame = tk.Frame(left_header, bg="#dc2626", width=36, height=36)
        logo_frame.pack(side="left", padx=(0, 12))
        logo_frame.pack_propagate(False)
        tk.Label(logo_frame, text="DLP", bg="#dc2626", fg="#ffffff", font=("Consolas", 11, "bold")).place(relx=0.5, rely=0.5, anchor="center")

        title_frame = tk.Frame(left_header, bg="#0d1117")
        title_frame.pack(side="left")
        tk.Label(title_frame, text="Data Loss Prevention System", bg="#0d1117", fg="#f0f6fc", font=("Consolas", 16, "bold")).pack(anchor="w")
        tk.Label(title_frame, text="v0.6.0 | 11 Veri Turu | PDF/DOCX/XLSX/OCR Destegi", bg="#0d1117", fg="#8b949e", font=("Consolas", 9)).pack(anchor="w")

        right_header = tk.Frame(header, bg="#0d1117")
        right_header.pack(side="right")

        self.status_indicator = tk.Canvas(right_header, width=10, height=10, bg="#0d1117", highlightthickness=0)
        self.status_indicator.pack(side="left", padx=(0, 6))
        self.status_dot = self.status_indicator.create_oval(1, 1, 9, 9, fill="#ef4444", outline="")

        self.status_label = tk.Label(right_header, text="Baglaniyor...", bg="#0d1117", fg="#8b949e", font=("Consolas", 9))
        self.status_label.pack(side="left")

        # SERVIS KONTROL
        services = tk.Frame(main, bg="#0d1117")
        services.pack(fill="x", padx=24, pady=(12, 0))

        self.btn_backend = tk.Button(
            services, text="\u25B6  Backend", bg="#238636", fg="#ffffff",
            font=("Consolas", 10, "bold"), relief="flat", padx=14, pady=6,
            activebackground="#2ea043", activeforeground="#ffffff", cursor="hand2",
            command=self.toggle_backend,
        )
        self.btn_backend.pack(side="left", padx=(0, 8))

        self.btn_agent = tk.Button(
            services, text="\u25B6  Agent", bg="#1f6feb", fg="#ffffff",
            font=("Consolas", 10, "bold"), relief="flat", padx=14, pady=6,
            activebackground="#388bfd", activeforeground="#ffffff", cursor="hand2",
            command=self.toggle_agent,
        )
        self.btn_agent.pack(side="left", padx=(0, 16))

        # DOSYA TURU BUTONLARI
        tk.Label(services, text="|", bg="#0d1117", fg="#30363d", font=("Consolas", 12)).pack(side="left", padx=4)
        tk.Label(services, text="Dosya Turu:", bg="#0d1117", fg="#8b949e", font=("Consolas", 9)).pack(side="left", padx=(0, 8))

        for text, color, ftype in FILE_TYPE_BUTTONS:
            tk.Button(
                services, text=text, bg=color, fg="#ffffff",
                font=("Consolas", 9, "bold"), relief="flat", padx=10, pady=5,
                activebackground=color, cursor="hand2",
                command=lambda f=ftype, t=text: self.create_file_type(f, t),
            ).pack(side="left", padx=(0, 4))

        # METIN SENARYO BUTONLARI (kategorili)
        for category, buttons in TEXT_SCENARIOS.items():
            cat_frame = tk.Frame(main, bg="#0d1117")
            cat_frame.pack(fill="x", padx=24, pady=(6, 0))

            tk.Label(cat_frame, text=category, bg="#0d1117", fg="#8b949e",
                     font=("Consolas", 9, "bold"), width=12, anchor="w").pack(side="left", padx=(0, 8))

            for text, color, content in buttons:
                tk.Button(
                    cat_frame, text=text, bg=color, fg="#ffffff",
                    font=("Consolas", 9, "bold"), relief="flat", padx=10, pady=5,
                    activebackground=color, cursor="hand2",
                    command=lambda c=content, t=text: self.create_test(c, t),
                ).pack(side="left", padx=(0, 4))

        # LOG
        log_frame = tk.Frame(main, bg="#161b22", highlightbackground="#30363d", highlightthickness=1)
        log_frame.pack(fill="x", padx=24, pady=(12, 0))

        self.log_text = tk.Text(
            log_frame, bg="#161b22", fg="#8b949e", font=("Consolas", 9),
            height=3, relief="flat", wrap="word", state="disabled",
        )
        self.log_text.pack(fill="x", padx=8, pady=6)
        self.add_log("Dashboard baslatildi. Metin + Dosya (PDF/DOCX/XLSX) destegi aktif.")

        # STAT KARTLARI
        stats_frame = tk.Frame(main, bg="#0d1117")
        stats_frame.pack(fill="x", padx=24, pady=(12, 0))

        self.stat_cards = {}
        stat_configs = [
            ("total_scans", "TOPLAM TARAMA", "#58a6ff"),
            ("total_detections", "HASSAS VERI", "#d29922"),
            ("total_blocks", "ENGELLENEN", "#f85149"),
            ("total_alerts", "UYARILAR", "#a371f7"),
        ]

        for i, (key, label, color) in enumerate(stat_configs):
            stats_frame.columnconfigure(i, weight=1)
            card = tk.Frame(stats_frame, bg="#161b22", highlightbackground="#30363d", highlightthickness=1)
            card.grid(row=0, column=i, padx=(0 if i == 0 else 6, 0), sticky="nsew")

            inner = tk.Frame(card, bg="#161b22")
            inner.pack(padx=16, pady=12, fill="both")

            tk.Label(inner, text=label, bg="#161b22", fg="#8b949e", font=("Consolas", 9), anchor="w").pack(anchor="w")
            val = tk.Label(inner, text="0", bg="#161b22", fg=color, font=("Consolas", 28, "bold"), anchor="w")
            val.pack(anchor="w", pady=(4, 0))
            self.stat_cards[key] = val

        # OLAY TABLOSU
        table_outer = tk.Frame(main, bg="#161b22", highlightbackground="#30363d", highlightthickness=1)
        table_outer.pack(fill="both", expand=True, padx=24, pady=(12, 16))

        table_header = tk.Frame(table_outer, bg="#161b22")
        table_header.pack(fill="x", padx=16, pady=(10, 0))

        tk.Label(table_header, text="Son Olaylar", bg="#161b22", fg="#f0f6fc", font=("Consolas", 12, "bold")).pack(side="left")
        self.event_count_label = tk.Label(table_header, text="0 olay", bg="#21262d", fg="#8b949e", font=("Consolas", 9), padx=8, pady=2)
        self.event_count_label.pack(side="right")

        tk.Frame(table_outer, bg="#30363d", height=1).pack(fill="x", padx=16, pady=(8, 0))

        col_header = tk.Frame(table_outer, bg="#161b22")
        col_header.pack(fill="x", padx=16, pady=(6, 0))
        for text, width in [("Zaman", 10), ("Dosya", 22), ("Tur", 6), ("Risk", 10), ("Skor", 7), ("Aksiyon", 10), ("Tespitler", 42)]:
            tk.Label(col_header, text=text, bg="#161b22", fg="#484f58", font=("Consolas", 9), width=width, anchor="w").pack(side="left", padx=(0, 2))

        tk.Frame(table_outer, bg="#21262d", height=1).pack(fill="x", padx=16, pady=(4, 0))

        list_container = tk.Frame(table_outer, bg="#161b22")
        list_container.pack(fill="both", expand=True)

        canvas = tk.Canvas(list_container, bg="#161b22", highlightthickness=0)
        scrollbar = tk.Scrollbar(list_container, orient="vertical", command=canvas.yview)
        self.events_frame = tk.Frame(canvas, bg="#161b22")

        self.events_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.events_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True, padx=16)
        scrollbar.pack(side="right", fill="y")

        self.show_empty_message()

    def show_empty_message(self):
        tk.Label(self.events_frame, text="\n    Henuz olay yok. Test butonlarina basin.\n",
                 bg="#161b22", fg="#484f58", font=("Consolas", 11), justify="center").pack(pady=30)

    def add_log(self, message):
        self.log_text.config(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def toggle_backend(self):
        if self.backend_process and self.backend_process.poll() is None:
            self.backend_process.terminate()
            self.backend_process = None
            self.btn_backend.config(text="\u25B6  Backend", bg="#238636")
            self.add_log("Backend durduruldu.")
        else:
            try:
                self.backend_process = subprocess.Popen(
                    ["python", "main.py"], cwd=BACKEND_DIR,
                    startupinfo=STARTUPINFO,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self.btn_backend.config(text="\u25A0  Backend", bg="#da3633")
                self.add_log("Backend baslatildi.")
            except Exception as e:
                self.add_log(f"Backend hatasi: {e}")

    def toggle_agent(self):
        if self.agent_process and self.agent_process.poll() is None:
            self.agent_process.terminate()
            self.agent_process = None
            self.btn_agent.config(text="\u25B6  Agent", bg="#1f6feb")
            self.add_log("Go Agent durduruldu.")
        else:
            try:
                exe_path = os.path.join(AGENT_DIR, "dlp-agent.exe")
                if not os.path.exists(exe_path):
                    self.add_log("HATA: dlp-agent.exe bulunamadi!")
                    return
                self.agent_process = subprocess.Popen(
                    [exe_path], cwd=AGENT_DIR,
                    startupinfo=STARTUPINFO,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self.btn_agent.config(text="\u25A0  Agent", bg="#da3633")
                self.add_log("Go Agent baslatildi.")
            except Exception as e:
                self.add_log(f"Agent hatasi: {e}")

    def create_test(self, content, test_name):
        try:
            os.makedirs(TEST_DIR, exist_ok=True)
            filename = f"test_{self.test_counter}_{test_name.replace(' ', '_').lower()}.txt"
            filepath = os.path.join(TEST_DIR, filename)
            actual_content = content.replace("\\n", "\n")
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(actual_content)
            self.test_counter += 1
            self.add_log(f"[{test_name}] {filename}")
        except Exception as e:
            self.add_log(f"Test dosyasi hatasi: {e}")

    def create_file_type(self, file_type, display_name):
        """PDF/DOCX/XLSX test dosyasi olustur."""
        try:
            script_path = os.path.join(BACKEND_DIR, "generate_test_files.py")
            if not os.path.exists(script_path):
                self.add_log("HATA: generate_test_files.py bulunamadi!")
                return
            
            result = subprocess.run(
                ["python", script_path, TEST_DIR, file_type],
                capture_output=True, text=True, timeout=10,
                startupinfo=STARTUPINFO,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if result.returncode == 0:
                self.add_log(f"[{display_name}] {result.stdout.strip()}")
            else:
                self.add_log(f"HATA: {result.stderr.strip()}")
        except Exception as e:
            self.add_log(f"Dosya olusturma hatasi: {e}")

    def update_status(self, online):
        self.connected = online
        if online:
            self.status_indicator.itemconfig(self.status_dot, fill="#3fb950")
            self.status_label.config(text="Backend bagli")
        else:
            self.status_indicator.itemconfig(self.status_dot, fill="#f85149")
            self.status_label.config(text="Baglanti yok")

    def update_stats(self):
        for key, label in self.stat_cards.items():
            label.config(text=str(self.stats.get(key, 0)))

    def update_events(self):
        for widget in self.events_frame.winfo_children():
            widget.destroy()

        if not self.events:
            self.show_empty_message()
            self.event_count_label.config(text="0 olay")
            return

        self.event_count_label.config(text=f"{len(self.events)} olay")

        risk_colors = {
            "LOW": ("#0d4429", "#3fb950"),
            "MEDIUM": ("#3d2e00", "#d29922"),
            "HIGH": ("#5c2d0e", "#f0883e"),
            "CRITICAL": ("#5c1a1a", "#f85149"),
        }
        action_symbols = {"allow": "\u2713", "alert": "\u26a0", "block": "\u2716"}
        action_colors = {"allow": "#3fb950", "alert": "#d29922", "block": "#f85149"}
        
        type_colors = {
            "TC_KIMLIK": ("#2d1b4e", "#c4b5fd"),
            "IBAN": ("#4e2d1b", "#fcd34d"),
            "CREDIT_CARD": ("#4e1b2d", "#fca5a5"),
            "EMAIL": ("#1b4e2d", "#86efac"),
            "PHONE_TR": ("#1b2d4e", "#93c5fd"),
            "PASSPORT_TR": ("#4e1b4e", "#f0abfc"),
            "IP_ADDRESS": ("#2d4e4e", "#67e8f9"),
            "API_KEY": ("#4e2d1b", "#fdba74"),
            "AWS_KEY": ("#4e1b1b", "#fca5a5"),
            "PRIVATE_KEY": ("#1b1b1b", "#f85149"),
            "JWT_TOKEN": ("#2d4e1b", "#bef264"),
        }

        file_type_colors = {
            "TEXT": "#8b949e",
            "PDF": "#f85149",
            "DOCX": "#58a6ff",
            "XLSX": "#3fb950",
            "IMAGE": "#d29922",
        }

        for i, ev in enumerate(self.events[:30]):
            row_bg = "#161b22" if i % 2 == 0 else "#1a2030"
            if i == 0 and len(self.events) > self.last_event_count:
                row_bg = "#1a1a2e"

            row = tk.Frame(self.events_frame, bg=row_bg)
            row.pack(fill="x")

            ts = ev.get("timestamp", "")
            if ts:
                try:
                    from datetime import datetime
                    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    ts = dt.strftime("%H:%M:%S")
                except Exception:
                    ts = ts[:8]

            tk.Label(row, text=ts, bg=row_bg, fg="#8b949e", font=("Consolas", 10), width=10, anchor="w").pack(side="left", padx=(0, 2))

            fp = ev.get("file_path", "")
            parts = fp.replace("\\", "/").split("/")
            short_fp = "/".join(parts[-2:]) if len(parts) >= 2 else fp
            if len(short_fp) > 35:
                short_fp = short_fp[:32] + "..."
            tk.Label(row, text=short_fp, bg=row_bg, fg="#c9d1d9", font=("Consolas", 10), width=22, anchor="w").pack(side="left", padx=(0, 2))

            ft = ev.get("file_type", "TEXT")
            ft_color = file_type_colors.get(ft, "#8b949e")
            tk.Label(row, text=ft, bg=row_bg, fg=ft_color, font=("Consolas", 9, "bold"), width=6, anchor="w").pack(side="left", padx=(0, 2))

            rl = ev.get("risk_level", "LOW")
            rc_bg, rc_fg = risk_colors.get(rl, ("#161b22", "#8b949e"))
            tk.Label(row, text=f" {rl} ", bg=rc_bg, fg=rc_fg, font=("Consolas", 9, "bold"), padx=4).pack(side="left", padx=(0, 6))

            score = ev.get("risk_score", 0)
            sc = "#f85149" if score >= 0.6 else "#d29922" if score >= 0.3 else "#3fb950"
            tk.Label(row, text=f"{score:.2f}", bg=row_bg, fg=sc, font=("Consolas", 10, "bold"), width=7, anchor="w").pack(side="left", padx=(0, 2))

            action = ev.get("action", "allow")
            ac = action_colors.get(action, "#8b949e")
            tk.Label(row, text=f"{action_symbols.get(action, '?')} {action.upper()}", bg=row_bg, fg=ac, font=("Consolas", 10, "bold"), width=10, anchor="w").pack(side="left", padx=(0, 2))

            det_frame = tk.Frame(row, bg=row_bg)
            det_frame.pack(side="left", fill="x", expand=True)

            detections = ev.get("detections", [])
            if detections:
                for d in detections[:5]:
                    dt = d.get("data_type", "?")
                    dv = d.get("value", "")
                    tc_bg, tc_fg = type_colors.get(dt, ("#21262d", "#8b949e"))
                    tk.Label(det_frame, text=f" {dt}: {dv} ",
                             bg=tc_bg, fg=tc_fg,
                             font=("Consolas", 8, "bold"), padx=4, pady=1).pack(side="left", padx=(0, 3))
                if len(detections) > 5:
                    tk.Label(det_frame, text=f"+{len(detections)-5}", bg=row_bg, fg="#8b949e", font=("Consolas", 9)).pack(side="left")
            else:
                tk.Label(det_frame, text="-", bg=row_bg, fg="#484f58", font=("Consolas", 9)).pack(side="left")

        self.last_event_count = len(self.events)

    def fetch_data(self):
        while True:
            try:
                req = urllib.request.Request(f"{BACKEND_URL}/events")
                req.add_header("Accept", "application/json")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode())
                    self.root.after(0, self._apply_update, data.get("events", []), data.get("stats", {}), True)
            except Exception:
                self.root.after(0, self._apply_update, [], {}, False)
            time.sleep(POLL_INTERVAL)

    def _apply_update(self, new_events, new_stats, online):
        self.update_status(online)
        if online and new_stats:
            self.stats = new_stats
            self.update_stats()
        if online and new_events and new_events != self.events:
            self.events = new_events
            self.update_events()

    def start_polling(self):
        threading.Thread(target=self.fetch_data, daemon=True).start()

    def on_close(self):
        if self.backend_process and self.backend_process.poll() is None:
            self.backend_process.terminate()
        if self.agent_process and self.agent_process.poll() is None:
            self.agent_process.terminate()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = DLPDashboard(root)
    root.mainloop()