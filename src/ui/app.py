"""
Ana Textual Terminal Uygulaması (Yatırım Terminali)
---------------------------------------------------
Tam Ayrıştırılmış (Decoupled) Mimari:
  İnternet (API/Kaynak) ---> AsyncIngestionWorker ---> SQLite (WAL) ---> UI ---> Sekme

Bu arayüz sınıfı İNTERNETE HİÇBİR ZAMAN DOĞRUDAN İSTEK ATMAZ.
Yalnızca yerel SQLite veritabanındaki en güncel tarih/saatli kayıtları (<1 ms)
okur ve yalnızca veri gerçekten değiştiğinde (dirty-check) ilgili paneli günceller.
Bu sayede hızlı sekme geçişleri ve art arda 'r' yenilemelerinde sıfır donma sağlanır.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Footer, Select, Static, TabbedContent, TabPane

from src.config.settings import (
    ALL_STOCKS,
    APP_NAME,
    APP_SUBTITLE,
)
from src.database.repository import MarketDatabase
from src.services.ingestion_worker import AsyncIngestionWorker
from src.ui.widgets import (
    ClockWidget,
    LongTermView,
    ShortTermView,
    StreamAlertWidget,
)


def _resolve_css_path() -> Path:
    """Normal çalışma ve PyInstaller tek .exe için CSS dosya yolunu çözer."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "src" / "ui" / "styles.tcss"
        if bundled.exists():
            return bundled
    return Path(__file__).with_name("styles.tcss")


class YatirimTerminaliApp(App[None]):
    """Yatırım Terminali ana Textual uygulaması (yalnızca veritabanından okur)."""

    TITLE = APP_NAME
    SUB_TITLE = APP_SUBTITLE
    CSS_PATH = str(_resolve_css_path())

    BINDINGS = [
        Binding("1", "show_tab('tab-long')", "Uzun Vade", show=True),
        Binding("2", "show_tab('tab-short')", "Kısa Vade", show=True),
        Binding("r", "manual_refresh", "Yenile", show=True),
        Binding("q", "quit", "Çıkış", show=True),
    ]

    def __init__(
        self,
        db: Optional[MarketDatabase] = None,
        worker: Optional[AsyncIngestionWorker] = None,
        auto_start_worker: bool = True,
    ) -> None:
        super().__init__()
        self.db = db or MarketDatabase()
        self.selected_ticker: str = ALL_STOCKS[0].ticker
        self.worker = worker or AsyncIngestionWorker(
            db=self.db,
            initial_ticker=self.selected_ticker,
        )
        self._auto_start_worker = auto_start_worker

        # Gereksiz yeniden çizimleri önleyen zaman damgası takipçileri (Dirty-Check)
        self._rendered_ticker: str = ""
        self._rendered_short_ts: float = -1.0
        self._rendered_fund_ts: float = -1.0
        self._rendered_macro_ts: float = -1.0
        self._rendered_health_ts: float = -1.0

    # =========================================================================
    # 1. ARAYÜZ YERLEŞİMİ (COMPOSE)
    # =========================================================================
    def compose(self) -> ComposeResult:
        with Horizontal(id="top-bar"):
            yield Static(f"📈 {APP_NAME}  —  [dim]{APP_SUBTITLE}[/dim]", id="app-title")
            yield ClockWidget(id="clock-widget")

        stock_options = [
            (f"[{s.market}] {s.display_name}", s.ticker) for s in ALL_STOCKS
        ]
        with Horizontal(id="alert-bar"):
            yield Static("Hisse:", id="stock-selector-label")
            yield Select(
                options=stock_options,
                value=self.selected_ticker,
                allow_blank=False,
                id="stock-select",
            )
            yield StreamAlertWidget(
                "● CANLI VERİ AKIŞI BAŞLATILIYOR...",
                id="stream-alert",
                classes="healthy",
            )

        with TabbedContent(initial="tab-long", id="main-tabs"):
            with TabPane("Uzun Vadeli (Temel Analiz)", id="tab-long"):
                yield LongTermView(id="long-term-view")
            with TabPane("Kısa Vadeli (Trade & Teknik)", id="tab-short"):
                yield ShortTermView(id="short-term-view")

        yield Footer()

    # =========================================================================
    # 2. YAŞAM DÖNGÜSÜ: ARKA PLAN SUNUCUSU + HAFİF VERİTABANI OKUYUCU
    # =========================================================================
    def on_mount(self) -> None:
        if self._auto_start_worker:
            self.worker.start()

        # İlk açılışta veritabanındaki mevcut son verileri anında (<1 ms) yükle
        self._sync_from_database(force=True)

        # Her 0.5 saniyede bir yalnızca veritabanını kontrol et (sıfır ağ yükü)
        self.set_interval(0.5, self._sync_from_database)

    def on_unmount(self) -> None:
        if self._auto_start_worker:
            self.worker.stop()

    # =========================================================================
    # 3. VERİTABANINDAN OKUMA VE DIRTY-CHECK İLE EKRANA YANSITMA
    # =========================================================================
    def _sync_from_database(self, force: bool = False) -> None:
        """
        Yalnızca SQLite veritabanından en güncel tarih/saatli kayıtları okur.
        Zaman damgası değişmemişse paneli tekrar çizmez (yüksek performans).
        """
        ticker = self.selected_ticker
        ticker_changed = force or (ticker != self._rendered_ticker)

        # 1. Kısa Vadeli Sekme Verisi
        short_data, short_ts = self.db.get_latest_short_term(ticker)
        if ticker_changed or short_ts != self._rendered_short_ts:
            self.query_one("#short-term-view", ShortTermView).render_data(short_data)
            self._rendered_short_ts = short_ts

        # 2. Uzun Vadeli Sekme Verisi + Makro
        fund_data, fund_ts = self.db.get_latest_fundamental(ticker)
        macro_data, macro_ts = self.db.get_latest_macro()
        if (
            ticker_changed
            or fund_ts != self._rendered_fund_ts
            or macro_ts != self._rendered_macro_ts
        ):
            self.query_one("#long-term-view", LongTermView).render_data(
                fund_data, macro_data
            )
            self._rendered_fund_ts = fund_ts
            self._rendered_macro_ts = macro_ts

        # 3. Veri Akışı Sağlık / Uyarı Durumu
        health, health_ts = self.db.get_health()
        if force or health_ts != self._rendered_health_ts:
            self.query_one("#stream-alert", StreamAlertWidget).update_health(health)
            self._rendered_health_ts = health_ts

        self._rendered_ticker = ticker

    # =========================================================================
    # 4. KULLANICI ETKİLEŞİMLERİ (ANLIK VE DONMASIZ)
    # =========================================================================
    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "stock-select" and isinstance(event.value, str):
            self.selected_ticker = event.value
            self.worker.set_active_ticker(self.selected_ticker)
            self._sync_from_database(force=True)

    def action_show_tab(self, tab_id: str) -> None:
        """Sekme geçişi tamamen bellek/DOM üzerindendir; 0 ms sürer."""
        self.query_one("#main-tabs", TabbedContent).active = tab_id

    def action_manual_refresh(self) -> None:
        """
        'r' tuşu: Arka plan sunucusuna birleştirilmiş (debounced) sinyal gönderir.
        Veritabanındaki zaman damgası değişmediyse gereksiz yeniden çizim yapmaz.
        """
        self.worker.request_manual_refresh()
        self._sync_from_database(force=False)
