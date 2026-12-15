import os
import sys
import json
import time
import ctypes
from ctypes import wintypes
from datetime import datetime
from urllib.parse import quote

# ---------------------------------------------------------
# 0. LOW-RAM CHROMIUM ENGINE FLAGS (Must run before Qt init)
# ---------------------------------------------------------
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--disable-background-networking "
    "--disable-component-update "
    "--disable-domain-reliability "
    "--disable-sync "
    "--disable-breakpad "
    "--no-pings "
    "--renderer-process-limit=4 "
    "--js-flags=--max-old-space-size=384"
)

from PyQt6.QtCore import QUrl, Qt, QTimer, QStringListModel
from PyQt6.QtGui import QAction, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QToolBar, QLineEdit, QTabWidget,
    QLabel, QCompleter, QDialog, QVBoxLayout, QHBoxLayout,
    QListWidget, QPushButton, QMessageBox, QWidget, QFileDialog,
    QCheckBox, QComboBox, QGroupBox, QFormLayout, QProgressBar
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import (
    QWebEngineUrlRequestInterceptor, QWebEngineProfile,
    QWebEnginePage, QWebEngineScript, QWebEngineSettings
)

# Storage file paths (kept next to script/exe)
BASE_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
HISTORY_FILE = os.path.join(BASE_DIR, "history.json")
BOOKMARKS_FILE = os.path.join(BASE_DIR, "bookmarks.json")
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")

NEW_TAB_URL = "lite://newtab"

SEARCH_ENGINES = {
    "DuckDuckGo": "https://duckduckgo.com/?q={}",
    "Brave Search": "https://search.brave.com/search?q={}",
    "Startpage": "https://www.startpage.com/do/search?q={}",
    "Google": "https://www.google.com/search?q={}",
}

THEMES = {
    "Midnight Zinc": {
        "bg": "#121215",
        "toolbar": "#1c1c21",
        "input": "#121215",
        "border": "#2e2e36",
        "accent": "#3b82f6",
        "tab_inactive": "#1c1c21",
        "tab_active": "#27272f",
        "text": "#f4f4f5",
        "muted": "#a1a1aa",
    },
    "OLED Pitch Black": {
        "bg": "#000000",
        "toolbar": "#0a0a0c",
        "input": "#000000",
        "border": "#222226",
        "accent": "#60a5fa",
        "tab_inactive": "#0a0a0c",
        "tab_active": "#16161a",
        "text": "#ffffff",
        "muted": "#8e8e98",
    },
    "Nordic Slate": {
        "bg": "#1e222a",
        "toolbar": "#272c36",
        "input": "#1e222a",
        "border": "#3b4252",
        "accent": "#88c0d0",
        "tab_inactive": "#272c36",
        "tab_active": "#323846",
        "text": "#eceff4",
        "muted": "#9aa5b8",
    },
    "Emerald Dark": {
        "bg": "#0f1715",
        "toolbar": "#16221f",
        "input": "#0f1715",
        "border": "#263b35",
        "accent": "#10b981",
        "tab_inactive": "#16221f",
        "tab_active": "#1f302b",
        "text": "#ecfdf5",
        "muted": "#8fb5a8",
    },
}

DEFAULT_SETTINGS = {
    "homepage": NEW_TAB_URL,
    "search_engine": "DuckDuckGo",
    "theme": "Midnight Zinc",
    "adblock_enabled": True,
    "youtube_adblock_enabled": True,
    "show_bookmarks_bar": True,
    "auto_sleep_tabs": True,
}


# ---------------------------------------------------------
# 1. LIGHTWEIGHT JSON STORAGE
# ---------------------------------------------------------
def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(default, dict) and isinstance(data, dict):
                merged = default.copy()
                merged.update(data)
                return merged
            return data
    except Exception:
        return default.copy() if isinstance(default, (dict, list)) else default


def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


# ---------------------------------------------------------
# 2. 64-BIT WINDOWS RAM MONITOR (Main + Chromium Subprocesses)
# ---------------------------------------------------------
def get_total_browser_ram_mb():
    """Calculates total RAM (MB) used by LiteBrowser + its QtWebEngineProcess children."""
    if sys.platform != "win32":
        return 0.0
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)

        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_QUERY_INFORMATION = 0x0400
        PROCESS_VM_READ = 0x0010

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32NextW.restype = wintypes.BOOL
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD
        ]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL

        main_pid = os.getpid()
        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == wintypes.HANDLE(-1).value:
            return 0.0

        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)

        children_map = {}
        if kernel32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                children_map.setdefault(pe.th32ParentProcessID, []).append(pe.th32ProcessID)
                if not kernel32.Process32NextW(snap, ctypes.byref(pe)):
                    break
        kernel32.CloseHandle(snap)

        # Collect main PID + all descendant processes (QtWebEngineProcess.exe)
        pids = []
        stack = [main_pid]
        while stack:
            curr = stack.pop()
            pids.append(curr)
            stack.extend(children_map.get(curr, []))

        total_bytes = 0
        for pid in pids:
            h_proc = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
            if h_proc:
                pmc = PROCESS_MEMORY_COUNTERS()
                pmc.cb = ctypes.sizeof(pmc)
                if psapi.GetProcessMemoryInfo(h_proc, ctypes.byref(pmc), pmc.cb):
                    total_bytes += pmc.WorkingSetSize
                kernel32.CloseHandle(h_proc)

        return total_bytes / (1024 * 1024)
    except Exception:
        return 0.0


# ---------------------------------------------------------
# 3. NETWORK-LEVEL AD & TRACKER BLOCKER
# ---------------------------------------------------------
BLOCKED_DOMAINS = {
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "google-analytics.com", "googletagmanager.com", "adnxs.com",
    "ads.pubmatic.com", "rubiconproject.com", "openx.net",
    "criteo.com", "taboola.com", "outbrain.com",
    "scorecardresearch.com", "zedo.com", "advertising.com",
    "adroll.com", "amazon-adsystem.com", "facebook.net",
    "connect.facebook.net", "analytics.tiktok.com", "ads-twitter.com",
    "hotjar.com", "mixpanel.com", "segment.io",
    "popads.net", "propellerads.com", "doubleverify.com",
    "moatads.com", "adform.net", "quantserve.com"
}


class AdBlocker(QWebEngineUrlRequestInterceptor):
    def __init__(self, settings_ref, parent=None):
        super().__init__(parent)
        self.settings_ref = settings_ref
        self.blocked_count = 0

    def interceptRequest(self, info):
        if not self.settings_ref.get("adblock_enabled", True):
            return

        url = info.requestUrl()
        host = url.host().lower()
        first_party = info.firstPartyUrl().host().lower()

        # Never break YouTube's internal player network calls; the injected script handles YouTube safely
        if "youtube.com" in first_party or "youtu.be" in first_party or "googlevideo.com" in host:
            return

        parts = host.split(".")
        for i in range(len(parts) - 1):
            if ".".join(parts[i:]) in BLOCKED_DOMAINS:
                info.block(True)
                self.blocked_count += 1
                return


# ---------------------------------------------------------
# 4. CRASH-FREE YOUTUBE AD BLOCKER & DARK MODE SCRIPTS
# ---------------------------------------------------------
YOUTUBE_ADBLOCK_JS = """
(function() {
    'use strict';
    if (!window.location.hostname.includes('youtube.com')) return;

    // 1. Hide all banner, feed, masthead, and overlay ads purely via CSS (zero player crashes)
    const style = document.createElement('style');
    style.textContent = `
        ytd-ad-slot-renderer, ytd-banner-promo-renderer,
        ytd-video-masthead-ad-v3-renderer, ytd-primetime-promo-renderer,
        ytd-display-ad-renderer, ytd-promoted-sparkles-web-renderer,
        ytd-companion-slot-renderer, ytd-in-feed-ad-layout-renderer,
        #masthead-ad, #player-ads,
        .ytp-ad-overlay-container, .ytp-ad-message-container,
        .ytp-ad-text-overlay {
            display: none !important;
        }
        /* Dim video visually only while an ad is actively showing */
        #movie_player.ad-showing video,
        #movie_player.ad-interrupting video {
            opacity: 0.05 !important;
        }
    `;
    (document.head || document.documentElement).appendChild(style);

    // 2. Mute audio and auto-click Skip without altering playbackRate or currentTime
    let mutedByAd = false;
    setInterval(() => {
        const player = document.querySelector('#movie_player');
        const video = document.querySelector('video');
        const isAd = player && (
            player.classList.contains('ad-showing') ||
            player.classList.contains('ad-interrupting')
        );

        if (isAd && video) {
            if (!video.muted) {
                video.muted = true;
                mutedByAd = true;
            }
        } else if (mutedByAd && video) {
            video.muted = false;
            mutedByAd = false;
        }

        const skipBtns = [
            '.ytp-ad-skip-button',
            '.ytp-ad-skip-button-modern',
            '.ytp-skip-ad-button',
            'button.ytp-ad-overlay-close-button'
        ];
        for (const s of skipBtns) {
            const btn = document.querySelector(s);
            if (btn && btn.offsetParent !== null) {
                btn.click();
            }
        }
    }, 350);
})();
"""

FORCE_DARK_JS = """
(function() {
    const existing = document.getElementById('litebrowser-dark-mode');
    if (existing) { existing.remove(); return; }
    const style = document.createElement('style');
    style.id = 'litebrowser-dark-mode';
    style.textContent = `
        html { filter: invert(90%) hue-rotate(180deg) !important; background: #111 !important; }
        img, video, picture, canvas, [style*="background-image"] {
            filter: invert(100%) hue-rotate(180deg) !important;
        }
    `;
    document.head.appendChild(style);
})();
"""


# ---------------------------------------------------------
# 5. OFFLINE SPEED-DIAL NEW TAB HTML GENERATOR (0 MB RAM)
# ---------------------------------------------------------
def build_newtab_html(theme, search_engine, blocked_count, private_mode=False):
    action_url = SEARCH_ENGINES.get(search_engine, SEARCH_ENGINES["DuckDuckGo"]).split("?")[0]
    badge_text = "PRIVATE ZERO-TRACE SESSION" if private_mode else f"🛡️ {blocked_count} Ads & Trackers Blocked"
    accent = "#a855f7" if private_mode else theme["accent"]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>New Tab</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', system-ui, sans-serif; }}
  body {{
    background: {theme['bg']};
    color: {theme['text']};
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 24px;
  }}
  .clock {{ font-size: 56px; font-weight: 300; letter-spacing: -1px; margin-bottom: 6px; }}
  .badge {{
    display: inline-block;
    background: {theme['toolbar']};
    border: 1px solid {theme['border']};
    color: {accent};
    padding: 6px 14px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    margin-bottom: 32px;
  }}
  .search-box {{
    width: 100%;
    max-width: 580px;
    display: flex;
    background: {theme['toolbar']};
    border: 1px solid {theme['border']};
    border-radius: 999px;
    padding: 6px 8px 6px 20px;
    margin-bottom: 36px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.25);
  }}
  .search-box:focus-within {{ border-color: {accent}; }}
  .search-box input {{
    flex: 1;
    background: transparent;
    border: none;
    outline: none;
    color: {theme['text']};
    font-size: 16px;
  }}
  .search-box button {{
    background: {accent};
    color: #fff;
    border: none;
    border-radius: 999px;
    padding: 10px 22px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(5, minmax(95px, 115px));
    gap: 14px;
  }}
  .card {{
    background: {theme['toolbar']};
    border: 1px solid {theme['border']};
    border-radius: 14px;
    padding: 16px 10px;
    text-align: center;
    text-decoration: none;
    color: {theme['text']};
    transition: transform 0.15s, border-color 0.15s;
  }}
  .card:hover {{ transform: translateY(-3px); border-color: {accent}; }}
  .icon {{ font-size: 24px; margin-bottom: 8px; }}
  .label {{ font-size: 13px; color: {theme['muted']}; }}
</style>
</head>
<body>
  <div class="clock" id="clock">--:--</div>
  <div class="badge">{badge_text}</div>

  <form class="search-box" action="{action_url}" method="GET">
    <input type="text" name="q" placeholder="Search with {search_engine}..." autofocus autocomplete="off">
    <button type="submit">Search</button>
  </form>

  <div class="grid">
    <a class="card" href="https://www.youtube.com"><div class="icon">▶️</div><div class="label">YouTube</div></a>
    <a class="card" href="https://duckduckgo.com"><div class="icon">🦆</div><div class="label">DuckDuckGo</div></a>
    <a class="card" href="https://www.wikipedia.org"><div class="icon">📚</div><div class="label">Wikipedia</div></a>
    <a class="card" href="https://github.com"><div class="icon">💻</div><div class="label">GitHub</div></a>
    <a class="card" href="https://mail.google.com"><div class="icon">✉️</div><div class="label">Gmail</div></a>
  </div>

<script>
  function updateClock() {{
    const now = new Date();
    document.getElementById('clock').textContent = now.toLocaleTimeString([], {{hour: '2-digit', minute: '2-digit'}});
  }}
  updateClock();
  setInterval(updateClock, 1000);
</script>
</body>
</html>"""


# ---------------------------------------------------------
# 6. CUSTOM WEB PAGE (Popups + Safe Links)
# ---------------------------------------------------------
class CustomWebPage(QWebEnginePage):
    def __init__(self, profile, browser_window):
        super().__init__(profile, browser_window)
        self.browser_window = browser_window

    def createWindow(self, _type):
        new_view = self.browser_window.add_new_tab(QUrl("about:blank"), "Loading...")
        return new_view.page()


# ---------------------------------------------------------
# 7. HISTORY DIALOG WINDOW
# ---------------------------------------------------------
class HistoryDialog(QDialog):
    def __init__(self, history_list, open_callback, clear_callback, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Browsing History")
        self.resize(660, 460)
        self.history_list = history_list
        self.open_callback = open_callback
        self.clear_callback = clear_callback

        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        for item in reversed(self.history_list):
            self.list_widget.addItem(f"[{item['time']}]  {item['title']}  —  {item['url']}")
        self.list_widget.itemDoubleClicked.connect(self.open_selected)
        layout.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        open_btn = QPushButton("Open Selected")
        open_btn.clicked.connect(self.open_selected)
        clear_btn = QPushButton("Clear All History")
        clear_btn.setStyleSheet("background-color: #991b1b; color: white;")
        clear_btn.clicked.connect(self.clear_all)
        btn_row.addWidget(open_btn)
        btn_row.addWidget(clear_btn)
        layout.addLayout(btn_row)

        self.setStyleSheet("""
            QDialog { background-color: #18181b; color: #f4f4f5; }
            QListWidget { background-color: #27272a; color: #f4f4f5; border: 1px solid #3f3f46; padding: 6px; border-radius: 6px; }
            QPushButton { background-color: #3f3f46; color: white; padding: 8px 14px; border-radius: 6px; }
        """)

    def open_selected(self):
        row = self.list_widget.currentRow()
        if row >= 0:
            reversed_idx = len(self.history_list) - 1 - row
            url = self.history_list[reversed_idx]["url"]
            self.open_callback(QUrl(url))
            self.close()

    def clear_all(self):
        self.clear_callback()
        self.list_widget.clear()


# ---------------------------------------------------------
# 8. SETTINGS, APPEARANCE & PRIVACY MANAGER DIALOG
# ---------------------------------------------------------
class SettingsDialog(QDialog):
    def __init__(self, browser_window):
        super().__init__(browser_window)
        self.browser = browser_window
        self.setWindowTitle("LiteBrowser Settings & Appearance")
        self.resize(530, 520)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # --- Section 1: Appearance & Search ---
        gen_group = QGroupBox("Appearance, Homepage & Search")
        gen_form = QFormLayout(gen_group)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES.keys()))
        current_theme = self.browser.user_settings.get("theme", "Midnight Zinc")
        if current_theme in THEMES:
            self.theme_combo.setCurrentText(current_theme)
        gen_form.addRow("Color Theme:", self.theme_combo)

        self.homepage_input = QLineEdit(self.browser.user_settings.get("homepage", NEW_TAB_URL))
        self.homepage_input.setPlaceholderText("lite://newtab or https://...")
        gen_form.addRow("Homepage URL:", self.homepage_input)

        self.search_combo = QComboBox()
        self.search_combo.addItems(list(SEARCH_ENGINES.keys()))
        current_engine = self.browser.user_settings.get("search_engine", "DuckDuckGo")
        if current_engine in SEARCH_ENGINES:
            self.search_combo.setCurrentText(current_engine)
        gen_form.addRow("Search Engine:", self.search_combo)

        layout.addWidget(gen_group)

        # --- Section 2: Privacy, AdBlock & Performance ---
        perf_group = QGroupBox("AdBlock & RAM Optimization")
        perf_layout = QVBoxLayout(perf_group)

        self.adblock_chk = QCheckBox("Enable Network Ad & Tracker Blocker")
        self.adblock_chk.setChecked(self.browser.user_settings.get("adblock_enabled", True))
        perf_layout.addWidget(self.adblock_chk)

        self.yt_adblock_chk = QCheckBox("Enable Crash-Safe YouTube Ad Blocker")
        self.yt_adblock_chk.setChecked(self.browser.user_settings.get("youtube_adblock_enabled", True))
        perf_layout.addWidget(self.yt_adblock_chk)

        self.auto_sleep_chk = QCheckBox("Auto-Sleep Background Tabs after 5 minutes (Saves RAM)")
        self.auto_sleep_chk.setChecked(self.browser.user_settings.get("auto_sleep_tabs", True))
        perf_layout.addWidget(self.auto_sleep_chk)

        self.bm_bar_chk = QCheckBox("Show Bookmarks Bar")
        self.bm_bar_chk.setChecked(self.browser.user_settings.get("show_bookmarks_bar", True))
        if self.browser.private_mode:
            self.bm_bar_chk.setEnabled(False)
        perf_layout.addWidget(self.bm_bar_chk)

        layout.addWidget(perf_group)

        # --- Section 3: Clear Browsing Data ---
        data_group = QGroupBox("Clear Browsing Data")
        data_layout = QVBoxLayout(data_group)

        row1 = QHBoxLayout()
        btn_clear_hist = QPushButton("Clear History")
        btn_clear_hist.clicked.connect(self.action_clear_history)

        btn_clear_cookies = QPushButton("Clear Cookies & Logins")
        btn_clear_cookies.clicked.connect(self.action_clear_cookies)
        row1.addWidget(btn_clear_hist)
        row1.addWidget(btn_clear_cookies)
        data_layout.addLayout(row1)

        row2 = QHBoxLayout()
        btn_clear_cache = QPushButton("Clear Disk Cache")
        btn_clear_cache.clicked.connect(self.action_clear_cache)

        btn_clear_bm = QPushButton("Reset Bookmarks")
        btn_clear_bm.clicked.connect(self.action_reset_bookmarks)
        row2.addWidget(btn_clear_cache)
        row2.addWidget(btn_clear_bm)
        data_layout.addLayout(row2)

        btn_nuke = QPushButton("Clear Everything (History + Cookies + Cache)")
        btn_nuke.setStyleSheet("background-color: #991b1b; color: white; font-weight: bold;")
        btn_nuke.clicked.connect(self.action_clear_all)
        data_layout.addWidget(btn_nuke)

        layout.addWidget(data_group)

        # --- Save / Close Buttons ---
        bottom_row = QHBoxLayout()
        save_btn = QPushButton("Save & Apply")
        save_btn.setStyleSheet("background-color: #2563eb; color: white; font-weight: bold;")
        save_btn.clicked.connect(self.save_and_close)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.close)
        bottom_row.addWidget(save_btn)
        bottom_row.addWidget(cancel_btn)
        layout.addLayout(bottom_row)

        self.setStyleSheet("""
            QDialog { background-color: #18181b; color: #f4f4f5; }
            QGroupBox {
                border: 1px solid #3f3f46; border-radius: 8px;
                margin-top: 10px; padding-top: 14px; font-weight: bold; color: #e4e4e7;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QLabel, QCheckBox { color: #f4f4f5; font-weight: normal; }
            QLineEdit, QComboBox {
                background-color: #27272a; color: #f4f4f5;
                border: 1px solid #3f3f46; border-radius: 6px; padding: 6px;
            }
            QPushButton {
                background-color: #3f3f46; color: white;
                padding: 8px 12px; border-radius: 6px; font-weight: normal;
            }
            QPushButton:hover { background-color: #52525b; }
        """)

    def action_clear_history(self):
        self.browser.clear_history()
        QMessageBox.information(self, "Done", "Browsing history cleared.")

    def action_clear_cookies(self):
        self.browser.profile.cookieStore().deleteAllCookies()
        QMessageBox.information(self, "Done", "All cookies and site logins cleared.")

    def action_clear_cache(self):
        self.browser.profile.clearHttpCache()
        QMessageBox.information(self, "Done", "Disk cache cleared.")

    def action_reset_bookmarks(self):
        if self.browser.private_mode:
            return
        self.browser.bookmarks = []
        save_json(BOOKMARKS_FILE, [])
        self.browser.render_bookmarks_bar()
        QMessageBox.information(self, "Done", "Bookmarks cleared.")

    def action_clear_all(self):
        self.browser.clear_history()
        self.browser.profile.cookieStore().deleteAllCookies()
        self.browser.profile.clearHttpCache()
        self.browser.closed_tabs.clear()
        QMessageBox.information(self, "Done", "All history, cookies, and cache have been wiped.")

    def save_and_close(self):
        homepage = self.homepage_input.text().strip() or NEW_TAB_URL
        if homepage != NEW_TAB_URL and not homepage.startswith(("http://", "https://")):
            homepage = "https://" + homepage

        self.browser.user_settings["theme"] = self.theme_combo.currentText()
        self.browser.user_settings["homepage"] = homepage
        self.browser.user_settings["search_engine"] = self.search_combo.currentText()
        self.browser.user_settings["adblock_enabled"] = self.adblock_chk.isChecked()
        self.browser.user_settings["youtube_adblock_enabled"] = self.yt_adblock_chk.isChecked()
        self.browser.user_settings["auto_sleep_tabs"] = self.auto_sleep_chk.isChecked()
        self.browser.user_settings["show_bookmarks_bar"] = self.bm_bar_chk.isChecked()

        save_json(SETTINGS_FILE, self.browser.user_settings)
        self.browser.apply_user_settings()
        self.close()


# ---------------------------------------------------------
# 9. MAIN BROWSER WINDOW (Normal + True Private Mode)
# ---------------------------------------------------------
class LiteBrowser(QMainWindow):
    def __init__(self, private_mode=False):
        super().__init__()
        self.private_mode = private_mode
        self.closed_tabs = []
        self.slept_tabs = {}       # tab_widget -> saved_url_string
        self.tab_last_active = {}  # tab_widget -> timestamp
        self.user_settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)

        if self.private_mode:
            self.setWindowTitle("LiteBrowser — PRIVATE WINDOW (Zero Trace)")
            self.profile = QWebEngineProfile(self)
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
            self.profile.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
            )
            self.history = []
            self.bookmarks = []
        else:
            self.setWindowTitle("LiteBrowser — Fast, Private & Low-RAM")
            self.profile = QWebEngineProfile("LiteBrowserProfile", self)
            self.profile.setHttpCacheMaximumSize(60 * 1024 * 1024)
            self.history = load_json(HISTORY_FILE, [])
            self.bookmarks = load_json(BOOKMARKS_FILE, [
                {"title": "New Tab", "url": NEW_TAB_URL},
                {"title": "YouTube", "url": "https://www.youtube.com"},
                {"title": "DuckDuckGo", "url": "https://duckduckgo.com"},
                {"title": "Wikipedia", "url": "https://www.wikipedia.org"}
            ])

        # Standard desktop Chrome User-Agent so YouTube/streaming players work reliably
        self.profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        )

        # Optimize WebEngine settings for video playback and low memory
        settings = self.profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.DnsPrefetchEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

        # Attach AdBlocker & YouTube Script
        self.adblocker = AdBlocker(self.user_settings, self)
        self.profile.setUrlRequestInterceptor(self.adblocker)
        self.profile.downloadRequested.connect(self.handle_download)
        self._sync_cosmetic_scripts()

        self.resize(1320, 840)

        # Main Tab Widget
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.current_tab_changed)

        # Central layout (2px Progress Bar + Tabs + Bottom Find Bar)
        central = QWidget()
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(2)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        main_layout.addWidget(self.progress_bar)
        main_layout.addWidget(self.tabs)

        # Bottom Find-in-Page Bar (hidden until Ctrl+F)
        self.find_bar = QWidget()
        find_layout = QHBoxLayout(self.find_bar)
        find_layout.setContentsMargins(10, 6, 10, 6)
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Find on page...")
        self.find_input.textChanged.connect(self.find_text)
        self.find_input.returnPressed.connect(self.find_text)
        find_next_btn = QPushButton("Next")
        find_next_btn.clicked.connect(self.find_text)
        find_close_btn = QPushButton("✕")
        find_close_btn.clicked.connect(self.close_find_bar)
        find_layout.addWidget(QLabel("Find:"))
        find_layout.addWidget(self.find_input)
        find_layout.addWidget(find_next_btn)
        find_layout.addWidget(find_close_btn)
        self.find_bar.hide()
        main_layout.addWidget(self.find_bar)
        self.setCentralWidget(central)

        # Primary Navigation Toolbar
        navbar = QToolBar("Navigation")
        navbar.setMovable(False)
        self.addToolBar(navbar)

        self._add_nav_btn(navbar, "←", "Back (Alt+Left)", lambda: self.current_browser().back())
        self._add_nav_btn(navbar, "→", "Forward (Alt+Right)", lambda: self.current_browser().forward())
        self._add_nav_btn(navbar, "↻", "Reload (Ctrl+R)", lambda: self.current_browser().reload())
        self._add_nav_btn(navbar, "⌂", "Home", self.go_home)
        self._add_nav_btn(navbar, "+", "New Tab (Ctrl+T)", lambda: self.add_new_tab())

        # Pill-Shaped URL Bar with Instant History Autocomplete
        self.url_bar = QLineEdit()
        self.url_bar.setObjectName("urlBar")
        self.url_bar.setPlaceholderText(
            "Private Search — Nothing is saved..." if self.private_mode
            else "Search or enter website address..."
        )
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        navbar.addWidget(self.url_bar)

        if not self.private_mode:
            self.completer_model = QStringListModel()
            self.completer = QCompleter(self.completer_model, self)
            self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self.completer.activated.connect(self.navigate_from_completer)
            self.url_bar.setCompleter(self.completer)
            self.refresh_autocomplete()

            self._add_nav_btn(navbar, "☆", "Bookmark this page", self.add_bookmark)
            self._add_nav_btn(navbar, "🕒", "History (Ctrl+H)", self.open_history)

        self._add_nav_btn(navbar, "🕵️", "New Private Window (Ctrl+Shift+N)", self.open_private_window)
        self._add_nav_btn(navbar, "💤", "Sleep Background Tabs (Free RAM)", self.sleep_inactive_tabs)
        self._add_nav_btn(navbar, "◐", "Toggle Page Dark Mode", self.toggle_page_dark_mode)
        self._add_nav_btn(navbar, "⚙", "Settings, Themes & Clear Data", self.open_settings)

        # Unified Status Pill (AdBlock Shield + Live RAM Counter)
        self.status_pill = QLabel(" 🛡️ 0  |  RAM: -- ")
        self.status_pill.setObjectName("statusPill")
        self.status_pill.setToolTip("Ads Blocked | Total Browser RAM Usage")
        navbar.addWidget(self.status_pill)

        # Bookmarks Bar (Normal Mode Only)
        self.bm_bar = None
        if not self.private_mode:
            self.addToolBarBreak()
            self.bm_bar = QToolBar("Bookmarks")
            self.bm_bar.setObjectName("bookmarksBar")
            self.bm_bar.setMovable(False)
            self.addToolBar(self.bm_bar)
            self.render_bookmarks_bar()
            self.bm_bar.setVisible(self.user_settings.get("show_bookmarks_bar", True))

        self._apply_theme()
        self._setup_shortcuts()

        # Periodic RAM monitor & auto-tab sleeper (every 5 seconds)
        self.current_ram_mb = 0.0
        self.maintenance_timer = QTimer(self)
        self.maintenance_timer.timeout.connect(self.run_background_maintenance)
        self.maintenance_timer.start(5000)
        self.update_ram_usage()

        # Open initial tab using configured homepage
        self.add_new_tab(QUrl(self.user_settings.get("homepage", NEW_TAB_URL)), "New Tab")

    def _add_nav_btn(self, bar, text, tooltip, slot):
        act = QAction(text, self)
        act.setToolTip(tooltip)
        act.triggered.connect(slot)
        bar.addAction(act)

    def _get_active_theme(self):
        name = self.user_settings.get("theme", "Midnight Zinc")
        return THEMES.get(name, THEMES["Midnight Zinc"])

    def _apply_theme(self):
        t = self._get_active_theme()
        toolbar_bg = "#3b1d5e" if self.private_mode else t["toolbar"]
        accent = "#c084fc" if self.private_mode else t["accent"]

        self.setStyleSheet(f"""
            QMainWindow {{ background-color: {t['bg']}; }}
            QToolBar {{
                background-color: {toolbar_bg};
                border-bottom: 1px solid {t['border']};
                padding: 6px 8px;
                spacing: 4px;
            }}
            QToolBar#bookmarksBar {{
                background-color: {t['bg']};
                border-bottom: 1px solid {t['border']};
                padding: 3px 10px;
                spacing: 6px;
            }}
            QToolButton {{
                color: {t['text']};
                font-size: 15px;
                padding: 5px 9px;
                border-radius: 8px;
            }}
            QToolButton:hover {{ background-color: rgba(255, 255, 255, 0.10); }}
            QLineEdit#urlBar {{
                background-color: {t['input']};
                color: {t['text']};
                border: 1px solid {t['border']};
                border-radius: 17px;
                padding: 6px 16px;
                margin: 0 6px;
                font-size: 14px;
            }}
            QLineEdit#urlBar:focus {{ border: 1px solid {accent}; }}
            QLabel#statusPill {{
                background-color: {t['input']};
                color: {t['text']};
                border: 1px solid {t['border']};
                border-radius: 14px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
                margin-left: 4px;
            }}
            QTabWidget::pane {{ border: none; }}
            QTabBar::tab {{
                background: {t['tab_inactive']};
                color: {t['muted']};
                padding: 8px 18px;
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                margin-right: 3px;
                margin-top: 4px;
                font-size: 13px;
            }}
            QTabBar::tab:selected {{
                background: {t['tab_active']};
                color: {t['text']};
                border-top: 2px solid {accent};
                font-weight: 600;
            }}
            QProgressBar {{ background: transparent; border: none; }}
            QProgressBar::chunk {{ background-color: {accent}; }}
            QLabel {{ color: {t['text']}; }}
            QStatusBar {{ background-color: {t['toolbar']}; color: {t['muted']}; }}
        """)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+T"), self, lambda: self.add_new_tab())
        QShortcut(QKeySequence("Ctrl+W"), self, lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+Shift+T"), self, self.reopen_closed_tab)
        QShortcut(QKeySequence("Ctrl+L"), self, lambda: (self.url_bar.setFocus(), self.url_bar.selectAll()))
        QShortcut(QKeySequence("Ctrl+Shift+N"), self, self.open_private_window)
        QShortcut(QKeySequence("Ctrl+F"), self, self.open_find_bar)
        QShortcut(QKeySequence("Esc"), self, self.close_find_bar)
        if not self.private_mode:
            QShortcut(QKeySequence("Ctrl+H"), self, self.open_history)

    def _sync_cosmetic_scripts(self):
        self.profile.scripts().clear()
        if self.user_settings.get("youtube_adblock_enabled", True):
            script = QWebEngineScript()
            script.setName("YouTubeAdBlocker")
            script.setSourceCode(YOUTUBE_ADBLOCK_JS)
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            script.setRunsOnSubFrames(True)
            self.profile.scripts().insert(script)

    def apply_user_settings(self):
        self._sync_cosmetic_scripts()
        self._apply_theme()
        if self.bm_bar is not None:
            self.bm_bar.setVisible(self.user_settings.get("show_bookmarks_bar", True))
        self.statusBar().showMessage("Settings & theme applied.", 2500)

    def _load_url_into_browser(self, browser, qurl):
        url_str = qurl.toString()
        if url_str in (NEW_TAB_URL, "about:newtab"):
            html = build_newtab_html(
                self._get_active_theme(),
                self.user_settings.get("search_engine", "DuckDuckGo"),
                self.adblocker.blocked_count,
                self.private_mode,
            )
            browser.setHtml(html, QUrl(NEW_TAB_URL))
        else:
            browser.setUrl(qurl)

    # --- TAB MANAGEMENT & RAM SAVER ---
    def add_new_tab(self, qurl=None, label="New Tab"):
        if qurl is None:
            qurl = QUrl(self.user_settings.get("homepage", NEW_TAB_URL))

        browser = QWebEngineView()
        page = CustomWebPage(self.profile, self)
        browser.setPage(page)
        self._load_url_into_browser(browser, qurl)
        self.tab_last_active[browser] = time.time()

        index = self.tabs.addTab(browser, label)
        self.tabs.setCurrentIndex(index)

        browser.urlChanged.connect(lambda q, b=browser: self.on_url_changed(q, b))
        browser.titleChanged.connect(lambda title, b=browser: self.on_title_changed(title, b))
        browser.loadProgress.connect(lambda p, b=browser: self.on_load_progress(p, b))
        browser.loadFinished.connect(lambda ok, b=browser: self.on_load_finished(ok, b))
        return browser

    def close_tab(self, index):
        widget = self.tabs.widget(index)
        if widget:
            self.tab_last_active.pop(widget, None)
            url = self.slept_tabs.pop(widget, widget.url().toString())
            if url and url not in ("about:blank", NEW_TAB_URL):
                self.closed_tabs.append(url)
        if self.tabs.count() > 1:
            self.tabs.removeTab(index)
            widget.deleteLater()
        else:
            self.close()

    def reopen_closed_tab(self):
        if self.closed_tabs:
            self.add_new_tab(QUrl(self.closed_tabs.pop()))

    def current_browser(self):
        return self.tabs.currentWidget()

    def current_tab_changed(self, index):
        browser = self.current_browser()
        if not browser:
            return
        self.tab_last_active[browser] = time.time()
        if browser in self.slept_tabs:
            saved_url = self.slept_tabs.pop(browser)
            self._load_url_into_browser(browser, QUrl(saved_url))
        url_str = browser.url().toString()
        self.url_bar.setText("" if url_str == NEW_TAB_URL else url_str)
        self.url_bar.setCursorPosition(0)

    def _sleep_single_tab(self, index):
        tab = self.tabs.widget(index)
        if tab and tab not in self.slept_tabs:
            url = tab.url().toString()
            if url and url not in ("about:blank", NEW_TAB_URL):
                self.slept_tabs[tab] = url
                tab.setUrl(QUrl("about:blank"))
                title = self.tabs.tabText(index)
                if not title.startswith("💤 "):
                    self.tabs.setTabText(index, "💤 " + title)
                return True
        return False

    def sleep_inactive_tabs(self):
        current = self.current_browser()
        slept_count = 0
        for i in range(self.tabs.count()):
            if self.tabs.widget(i) != current and self._sleep_single_tab(i):
                slept_count += 1
        self.update_ram_usage()
        if slept_count:
            self.statusBar().showMessage(f"Put {slept_count} background tab(s) to sleep to save RAM.", 3000)

    def run_background_maintenance(self):
        self.update_ram_usage()
        if not self.user_settings.get("auto_sleep_tabs", True):
            return
        now = time.time()
        current = self.current_browser()
        for i in range(self.tabs.count()):
            tab = self.tabs.widget(i)
            if tab != current and tab not in self.slept_tabs:
                last_used = self.tab_last_active.get(tab, now)
                if now - last_used > 300:
                    self._sleep_single_tab(i)

    # --- NAVIGATION, HISTORY & AUTOCOMPLETE ---
    def go_home(self):
        hp = self.user_settings.get("homepage", NEW_TAB_URL)
        self._load_url_into_browser(self.current_browser(), QUrl(hp))

    def navigate_to_url(self):
        text = self.url_bar.text().strip()
        if not text:
            return
        if " — http" in text:
            text = text.split(" — ", 1)[1].strip()

        if text in (NEW_TAB_URL, "about:newtab"):
            self._load_url_into_browser(self.current_browser(), QUrl(NEW_TAB_URL))
            return

        if "." in text and " " not in text:
            if not text.startswith(("http://", "https://")):
                text = "https://" + text
            url = QUrl(text)
        else:
            engine = self.user_settings.get("search_engine", "DuckDuckGo")
            template = SEARCH_ENGINES.get(engine, SEARCH_ENGINES["DuckDuckGo"])
            url = QUrl(template.format(quote(text)))
        self.current_browser().setUrl(url)

    def navigate_from_completer(self, text):
        self.url_bar.setText(text)
        self.navigate_to_url()

    def on_load_progress(self, progress, browser):
        if browser != self.current_browser():
            return
        if 0 < progress < 100:
            self.progress_bar.setValue(progress)
            self.progress_bar.show()
        else:
            self.progress_bar.hide()

    def on_url_changed(self, qurl, browser):
        if browser == self.current_browser():
            url_str = qurl.toString()
            if url_str == NEW_TAB_URL:
                self.url_bar.setText("")
            elif url_str != "about:blank":
                self.url_bar.setText(url_str)
                self.url_bar.setCursorPosition(0)
        self._refresh_status_pill()

    def on_title_changed(self, title, browser):
        index = self.tabs.indexOf(browser)
        if index != -1 and browser not in self.slept_tabs:
            short = (title[:20] + "...") if len(title) > 23 else title
            self.tabs.setTabText(index, short or "New Tab")

    def on_load_finished(self, ok, browser):
        self.progress_bar.hide()
        self._refresh_status_pill()
        if self.private_mode or not ok:
            return
        url = browser.url().toString()
        title = browser.title() or url
        if not url.startswith("http"):
            return
        if self.history and self.history[-1]["url"] == url:
            return
        self.history.append({
            "title": title,
            "url": url,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        self.history = self.history[-500:]
        save_json(HISTORY_FILE, self.history)
        self.refresh_autocomplete()

    def refresh_autocomplete(self):
        if self.private_mode:
            return
        seen = set()
        suggestions = []
        for item in reversed(self.history):
            if item["url"] not in seen:
                seen.add(item["url"])
                suggestions.append(f"{item['title']} — {item['url']}")
        self.completer_model.setStringList(suggestions)

    def open_history(self):
        dlg = HistoryDialog(
            self.history,
            lambda qurl: self.add_new_tab(qurl),
            self.clear_history,
            self
        )
        dlg.exec()

    def clear_history(self):
        self.history = []
        save_json(HISTORY_FILE, [])
        self.refresh_autocomplete()

    # --- BOOKMARKS ---
    def render_bookmarks_bar(self):
        if self.bm_bar is None:
            return
        self.bm_bar.clear()
        for bm in self.bookmarks:
            act = QAction(bm["title"][:18], self)
            act.setToolTip(bm["url"])
            act.triggered.connect(
                lambda checked=False, u=bm["url"]: self._load_url_into_browser(self.current_browser(), QUrl(u))
            )
            self.bm_bar.addAction(act)

    def add_bookmark(self):
        browser = self.current_browser()
        url = browser.url().toString()
        title = browser.title() or url
        if any(b["url"] == url for b in self.bookmarks):
            self.statusBar().showMessage("Already bookmarked!", 2000)
            return
        self.bookmarks.append({"title": title, "url": url})
        save_json(BOOKMARKS_FILE, self.bookmarks)
        self.render_bookmarks_bar()
        self.statusBar().showMessage(f"Bookmarked: {title}", 2500)

    # --- EXTRA TOOLS (Settings, Private Window, Find, Dark Mode, Downloads, RAM) ---
    def open_settings(self):
        dlg = SettingsDialog(self)
        dlg.exec()

    def open_private_window(self):
        win = LiteBrowser(private_mode=True)
        win.show()
        if not hasattr(self, "_private_windows"):
            self._private_windows = []
        self._private_windows.append(win)

    def open_find_bar(self):
        self.find_bar.show()
        self.find_input.setFocus()
        self.find_input.selectAll()

    def close_find_bar(self):
        self.find_bar.hide()
        self.current_browser().findText("")

    def find_text(self):
        self.current_browser().findText(self.find_input.text())

    def toggle_page_dark_mode(self):
        self.current_browser().page().runJavaScript(FORCE_DARK_JS)

    def handle_download(self, download):
        default_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        suggested = os.path.join(default_dir, download.downloadFileName())
        path, _ = QFileDialog.getSaveFileName(self, "Save File", suggested)
        if path:
            download.setDownloadDirectory(os.path.dirname(path))
            download.setDownloadFileName(os.path.basename(path))
            download.accept()
            self.statusBar().showMessage(f"Downloading: {os.path.basename(path)}", 4000)
        else:
            download.cancel()

    def _refresh_status_pill(self):
        ram_str = f"{self.current_ram_mb:.0f} MB" if self.current_ram_mb > 0 else "--"
        self.status_pill.setText(f" 🛡️ {self.adblocker.blocked_count}  |  RAM: {ram_str} ")

    def update_ram_usage(self):
        mb = get_total_browser_ram_mb()
        if mb > 0:
            self.current_ram_mb = mb
        self._refresh_status_pill()

    def closeEvent(self, event):
        if self.private_mode:
            self.profile.clearHttpCache()
            self.profile.cookieStore().deleteAllCookies()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = LiteBrowser(private_mode=False)
    window.show()
    sys.exit(app.exec())
