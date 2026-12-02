"""
Ayrıştırılmış Asenkron Veri Toplayıcı (Backend Ingestion Server)
----------------------------------------------------------------
Mimari Akış:
  İnternet (API/Kaynak) ---> AsyncIngestionWorker ---> SQLite Veritabanı ---> UI

Bu servis:
  1. Arayüzden (Textual) TAMAMEN bağımsız bir arka plan iş parçacığında (thread)
     ve kendi asyncio döngüsünde çalışır. Böylece arayüz asla donmaz.
  2. İnternetten çektiği verileri doğrudan arayüze göndermez; yalnızca
     SQLite veritabanına (tarih/saat damgasıyla) asenkron olarak kaydeder.
  3. Single-Flight & Coalescing (İstek Birleştirme): Kullanıcı 'r' tuşuna
     art arda defalarca bassa bile ağ istekleri üst üste binmez; tek bir
     kontrollü yenileme döngüsü çalışır.
  4. Hata / zaman aşımı durumunda veritabanındaki son geçerli kayıtları korur,
     sağlık tablosunu günceller ve arka planda otomatik kurtarma yapar.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import threading
import time
from typing import Optional

from src.config.settings import (
    ALL_STOCKS,
    LONG_TERM_REFRESH_SECONDS,
    MACRO_REFRESH_SECONDS,
    RETRY_BASE_DELAY_SECONDS,
    SHORT_TERM_REFRESH_SECONDS,
    StockSymbol,
)
from src.database.repository import MarketDatabase
from src.models.market_models import MacroSnapshot, StreamHealthStatus
from src.services.sec_edgar_service import fetch_sec_filings
from src.services.tcmb_service import fetch_currency_rates_with_fallback
from src.services.yahoo_service import (
    fetch_fundamental_data,
    fetch_market_indicators,
    fetch_short_term_data,
)


class AsyncIngestionWorker:
    """İnternet -> Veritabanı akışını yöneten bağımsız arka plan sunucusu."""

    def __init__(
        self,
        db: MarketDatabase,
        initial_ticker: str = ALL_STOCKS[0].ticker,
    ) -> None:
        self.db = db
        self._stock_map: dict[str, StockSymbol] = {s.ticker: s for s in ALL_STOCKS}
        self._active_ticker: str = initial_ticker
        self._ticker_lock = threading.Lock()

        # Durdurma ve manuel yenileme sinyalleri (coalescing için)
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._force_refresh_flag = threading.Event()
        self._last_manual_request_ts: float = 0.0

        # Sağlık durumu
        self._health = StreamHealthStatus()
        self._thread: Optional[threading.Thread] = None

        # Zaman takipçileri (gereksiz ağ çağrısını önlemek için)
        self._last_short_ts: dict[str, float] = {}
        self._last_fund_ts: dict[str, float] = {}
        self._last_macro_ts: float = 0.0

    # =========================================================================
    # 1. YAŞAM DÖNGÜSÜ (BAŞLAT / DURDUR / HİSSE DEĞİŞTİR / YENİLE)
    # =========================================================================
    def start(self) -> None:
        """Arka plan veri toplama sunucusunu bağımsız bir daemon thread'de başlatır."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_thread_entry,
            name="MarketIngestionServer",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Arka plan sunucusunu temiz şekilde durdurur."""
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def set_active_ticker(self, ticker: str) -> None:
        """Aktif hisseyi günceller ve gerekiyorsa arka plan çekimini tetikler."""
        with self._ticker_lock:
            self._active_ticker = ticker
        self._wake_event.set()

    def request_manual_refresh(self) -> None:
        """
        Kullanıcı 'r' tuşuna bastığında çağrılır.
        Anında döner (0 ms bloklama). Art arda gelen basışları tek bir
        yenileme isteğinde birleştirir (debounce + coalescing).
        """
        now = time.monotonic()
        # 1 saniye içinde gelen mükerrer 'r' basışlarını birleştir
        if now - self._last_manual_request_ts < 1.0:
            return
        self._last_manual_request_ts = now
        self._force_refresh_flag.set()
        self._wake_event.set()

    def _get_active_stock(self) -> StockSymbol:
        with self._ticker_lock:
            ticker = self._active_ticker
        if ticker in self._stock_map:
            return self._stock_map[ticker]
        market = "BIST" if ticker.upper().endswith(".IS") else "ABD"
        return StockSymbol(ticker=ticker.upper(), display_name=ticker.upper(), market=market)

    # =========================================================================
    # 2. SAĞLIK DURUMU GÜNCELLEME (VERİTABANINA YAZAR)
    # =========================================================================
    def _record_success(self, source_name: str) -> None:
        if source_name in self._health.failed_sources:
            self._health.failed_sources.remove(source_name)
        self._health.last_success_time = datetime.now()
        if not self._health.failed_sources:
            self._health.is_healthy = True
            self._health.error_message = ""
            self._health.retry_attempt = 0
            self._health.using_cached_data = False
        self.db.save_health(self._health)

    def _record_failure(self, source_name: str, error: Exception, has_db_data: bool) -> None:
        if source_name not in self._health.failed_sources:
            self._health.failed_sources.append(source_name)
        self._health.is_healthy = False
        self._health.retry_attempt += 1
        self._health.using_cached_data = has_db_data
        self._health.error_message = f"{source_name}: {str(error)[:90]}"
        self.db.save_health(self._health)

    # =========================================================================
    # 3. ASENKRON VERİ ÇEKME VE VERİTABANINA KAYDETME GÖREVLERİ
    # =========================================================================
    async def ingest_short_term(self, stock: StockSymbol) -> None:
        """Kısa vadeli veriyi internetten çeker ve SQLite veritabanına yazar."""
        try:
            data = await asyncio.to_thread(fetch_short_term_data, stock)
            self.db.save_short_term(data)
            self._last_short_ts[stock.ticker] = time.monotonic()
            self._record_success(f"KısaVade({stock.ticker})")
        except Exception as err:
            existing, _ = self.db.get_latest_short_term(stock.ticker)
            self._record_failure(f"KısaVade({stock.ticker})", err, has_db_data=existing is not None)

    async def ingest_fundamental(self, stock: StockSymbol) -> None:
        """Uzun vadeli temel analiz + SEC verisini çeker ve veritabanına yazar."""
        try:
            data = await asyncio.to_thread(fetch_fundamental_data, stock)
            if stock.sec_cik:
                try:
                    data.sec_filings = await asyncio.to_thread(fetch_sec_filings, stock.sec_cik)
                except Exception:
                    existing, _ = self.db.get_latest_fundamental(stock.ticker)
                    if existing and existing.sec_filings:
                        data.sec_filings = existing.sec_filings
            self.db.save_fundamental(data)
            self._last_fund_ts[stock.ticker] = time.monotonic()
            self._record_success(f"Temel({stock.ticker})")
        except Exception as err:
            existing, _ = self.db.get_latest_fundamental(stock.ticker)
            self._record_failure(f"Temel({stock.ticker})", err, has_db_data=existing is not None)

    async def ingest_macro(self) -> None:
        """Döviz (TCMB/Frankfurter) ve makro göstergeleri çeker ve veritabanına yazar."""
        try:
            currencies, fallback_warn = await asyncio.to_thread(fetch_currency_rates_with_fallback)
            indicators = await asyncio.to_thread(fetch_market_indicators)
            snapshot = MacroSnapshot(
                currencies=currencies,
                indicators=indicators,
                updated_at=datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
                source_status=fallback_warn or "OK",
            )
            self.db.save_macro(snapshot)
            self._last_macro_ts = time.monotonic()
            self._record_success("Makro/Döviz")
        except Exception as err:
            existing, _ = self.db.get_latest_macro()
            self._record_failure("Makro/Döviz", err, has_db_data=existing is not None)

    # =========================================================================
    # 4. ARKA PLAN DÖNGÜSÜ (SINGLE-FLIGHT)
    # =========================================================================
    def _run_thread_entry(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._worker_loop())
        finally:
            loop.close()

    async def _worker_loop(self) -> None:
        """Sürekli çalışan, çakışmasız (single-flight) veri toplama döngüsü."""
        while not self._stop_event.is_set():
            stock = self._get_active_stock()
            now = time.monotonic()
            forced = self._force_refresh_flag.is_set()
            if forced:
                self._force_refresh_flag.clear()

            tasks = []

            short_due = forced or (
                now - self._last_short_ts.get(stock.ticker, 0.0) >= SHORT_TERM_REFRESH_SECONDS
            )
            fund_due = forced or (
                now - self._last_fund_ts.get(stock.ticker, 0.0) >= LONG_TERM_REFRESH_SECONDS
            )
            macro_due = forced or (
                now - self._last_macro_ts >= MACRO_REFRESH_SECONDS
            )

            # Eğer akışta hata varsa otomatik kurtarma için tümünü tekrar dene
            if not self._health.is_healthy:
                short_due = True
                fund_due = True
                macro_due = True

            if short_due:
                tasks.append(self.ingest_short_term(stock))
            if fund_due:
                tasks.append(self.ingest_fundamental(stock))
            if macro_due:
                tasks.append(self.ingest_macro())

            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

            # Bir sonraki döngüye kadar bekle (sinyal gelirse hemen uyan)
            wait_seconds = RETRY_BASE_DELAY_SECONDS if not self._health.is_healthy else 1.0
            self._wake_event.wait(timeout=wait_seconds)
            self._wake_event.clear()
