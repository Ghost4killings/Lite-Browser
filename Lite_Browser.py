import sys
from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QToolBar, QLineEdit,
    QTabWidget, QLabel
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import (
    QWebEngineUrlRequestInterceptor, QWebEngineProfile,
    QWebEnginePage, QWebEngineScript
)

# ---------------------------------------------------------
# 1. NETWORK-LEVEL AD & TRACKER BLOCKER
# ---------------------------------------------------------
BLOCKED_DOMAINS = {
    "doubleclick.net",
    "googlesyndication.com",
    "googleadservices.com",
    "google-analytics.com",
    "googletagmanager.com",
    "adnxs.com",
    "ads.pubmatic.com",
    "rubiconproject.com",
    "openx.net",
    "criteo.com",
    "taboola.com",
    "outbrain.com",
    "scorecardresearch.com",
    "zedo.com",
    "advertising.com",
    "adroll.com",
    "amazon-adsystem.com",
    "facebook.net",
    "connect.facebook.net",
    "analytics.tiktok.com",
    "ads-twitter.com",
    "hotjar.com",
    "mixpanel.com",
    "segment.io",
    "popads.net",
    "propellerads.com",
}

class AdBlocker(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocked_count = 0

    def interceptRequest(self, info):
        url = info.requestUrl()
        host = url.host().lower()

        parts = host.split(".")
        for i in range(len(parts) - 1):
            domain = ".".join(parts[i:])
            if domain in BLOCKED_DOMAINS:
                info.block(True)
                self.blocked_count += 1
                return


# ---------------------------------------------------------
# 2. YOUTUBE & COSMETIC AD-BLOCK SCRIPT
# ---------------------------------------------------------
YOUTUBE_ADBLOCK_JS = """
(function() {
    'use strict';

    // Hide banner ads, homepage ad slots, and sponsored sidebars via CSS
    const style = document.createElement('style');
    style.textContent = `
        ytd-ad-slot-renderer,
        ytd-banner-promo-renderer,
        ytd-video-masthead-ad-v3-renderer,
        ytd-primetime-promo-renderer,
        ytd-display-ad-renderer,
        ytd-promoted-sparkles-web-renderer,
        ytd-companion-slot-renderer,
        #masthead-ad,
        #player-ads,
        .ytp-ad-overlay-container,
        .ytp-ad-message-container {
            display: none !important;
        }
    `;
    (document.head || document.documentElement).appendChild(style);

    // Auto-skip and fast-forward video ads inside the player
    setInterval(() => {
        if (!window.location.hostname.includes('youtube.com')) return;

        const player = document.querySelector('#movie_player');
        const video = document.querySelector('video');
        const isAdPlaying = player && (
            player.classList.contains('ad-showing') ||
            player.classList.contains('ad-interrupting')
        );

        if (isAdPlaying && video) {
            video.muted = true;
            if (isFinite(video.duration) && video.duration > 0) {
                video.currentTime = video.duration;
            }
            video.playbackRate = 16.0;
        }

        // Click any available Skip button immediately
        const skipSelectors = [
            '.ytp-ad-skip-button',
            '.ytp-ad-skip-button-modern',
            '.ytp-skip-ad-button',
            'button.ytp-ad-overlay-close-button'
        ];
        for (const selector of skipSelectors) {
            const btn = document.querySelector(selector);
            if (btn) {
                btn.click();
            }
        }
    }, 250);
})();
"""


# ---------------------------------------------------------
# 3. CUSTOM WEB PAGE (Handles target="_blank" links)
# ---------------------------------------------------------
class CustomWebPage(QWebEnginePage):
    def __init__(self, profile, browser_window):
        super().__init__(profile, browser_window)
        self.browser_window = browser_window

    def createWindow(self, _type):
        new_view = self.browser_window.add_new_tab(QUrl("about:blank"), "Loading...")
        return new_view.page()


# ---------------------------------------------------------
# 4. MAIN BROWSER WINDOW
# ---------------------------------------------------------
class LiteBrowser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LiteBrowser — Zero Bloat + AdBlock")
        self.resize(1280, 800)

        # Configure clean profile with network blocker + YouTube script
        self.profile = QWebEngineProfile("LiteBrowserProfile", self)
        self.adblocker = AdBlocker(self)
        self.profile.setUrlRequestInterceptor(self.adblocker)
        self._install_cosmetic_scripts()

        # Tab Widget
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.current_tab_changed)
        self.setCentralWidget(self.tabs)

        # Navigation Toolbar
        navbar = QToolBar("Navigation")
        navbar.setMovable(False)
        self.addToolBar(navbar)

        back_btn = QAction("◀", self)
        back_btn.setToolTip("Back")
        back_btn.triggered.connect(lambda: self.current_browser().back())
        navbar.addAction(back_btn)

        forward_btn = QAction("▶", self)
        forward_btn.setToolTip("Forward")
        forward_btn.triggered.connect(lambda: self.current_browser().forward())
        navbar.addAction(forward_btn)

        reload_btn = QAction("↻", self)
        reload_btn.setToolTip("Reload")
        reload_btn.triggered.connect(lambda: self.current_browser().reload())
        navbar.addAction(reload_btn)

        new_tab_btn = QAction("+", self)
        new_tab_btn.setToolTip("New Tab")
        new_tab_btn.triggered.connect(lambda: self.add_new_tab(QUrl("https://duckduckgo.com"), "New Tab"))
        navbar.addAction(new_tab_btn)

        # Address / Search Bar
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("Enter URL or search DuckDuckGo...")
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        navbar.addWidget(self.url_bar)

        # AdBlock Counter Badge
        self.shield_label = QLabel(" 🛡️ Blocked: 0 ")
        self.shield_label.setStyleSheet("color: #4ade80; font-weight: bold; padding: 0 8px;")
        navbar.addWidget(self.shield_label)

        # Minimal Dark Styling
        self.setStyleSheet("""
            QMainWindow { background-color: #18181b; }
            QToolBar { background-color: #27272a; border: none; padding: 6px; spacing: 6px; }
            QToolButton { color: #f4f4f5; font-size: 15px; padding: 4px 8px; border-radius: 4px; }
            QToolButton:hover { background-color: #3f3f46; }
            QLineEdit {
                background-color: #18181b; color: #f4f4f5;
                border: 1px solid #3f3f46; border-radius: 6px;
                padding: 6px 10px; font-size: 14px;
            }
            QLineEdit:focus { border: 1px solid #60a5fa; }
            QTabBar::tab {
                background: #27272a; color: #a1a1aa;
                padding: 8px 16px; border-top-left-radius: 6px; border-top-right-radius: 6px;
                margin-right: 2px;
            }
            QTabBar::tab:selected { background: #18181b; color: #ffffff; }
        """)

        # Open initial tab
        self.add_new_tab(QUrl("https://duckduckgo.com"), "DuckDuckGo")

    def _install_cosmetic_scripts(self):
        script = QWebEngineScript()
        script.setName("YouTubeAdBlocker")
        script.setSourceCode(YOUTUBE_ADBLOCK_JS)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(True)
        self.profile.scripts().insert(script)

    def add_new_tab(self, qurl=None, label="New Tab"):
        if qurl is None:
            qurl = QUrl("https://duckduckgo.com")

        browser = QWebEngineView()
        page = CustomWebPage(self.profile, self)
        browser.setPage(page)
        browser.setUrl(qurl)

        index = self.tabs.addTab(browser, label)
        self.tabs.setCurrentIndex(index)

        browser.urlChanged.connect(lambda q, b=browser: self.update_urlbar(q, b))
        browser.titleChanged.connect(lambda title, b=browser: self.update_tab_title(title, b))
        browser.loadProgress.connect(self.update_shield_count)

        return browser

    def close_tab(self, index):
        if self.tabs.count() > 1:
            widget = self.tabs.widget(index)
            self.tabs.removeTab(index)
            widget.deleteLater()
        else:
            self.close()

    def current_browser(self):
        return self.tabs.currentWidget()

    def current_tab_changed(self, index):
        browser = self.current_browser()
        if browser:
            self.update_urlbar(browser.url(), browser)

    def navigate_to_url(self):
        text = self.url_bar.text().strip()
        if not text:
            return

        if "." in text and " " not in text:
            if not text.startswith(("http://", "https://")):
                text = "https://" + text
            url = QUrl(text)
        else:
            url = QUrl(f"https://duckduckgo.com/?q={text}")

        self.current_browser().setUrl(url)

    def update_urlbar(self, qurl, browser=None):
        if browser != self.current_browser():
            return
        self.url_bar.setText(qurl.toString())
        self.url_bar.setCursorPosition(0)
        self.update_shield_count()

    def update_tab_title(self, title, browser):
        index = self.tabs.indexOf(browser)
        if index != -1:
            short_title = (title[:22] + "...") if len(title) > 25 else title
            self.tabs.setTabText(index, short_title or "New Tab")

    def update_shield_count(self):
        self.shield_label.setText(f" 🛡️ Blocked: {self.adblocker.blocked_count} ")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = LiteBrowser()
    window.show()
    sys.exit(app.exec())
