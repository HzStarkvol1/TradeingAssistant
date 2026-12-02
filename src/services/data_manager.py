"""
Merkezi Veri Yöneticisi ve Otomatik Hata Kurtarma (Self-Healing) Servisi
------------------------------------------------------------------------
Bu modül tüm veri kaynaklarını (Yahoo Finance, TCMB XML, Frankfurter, SEC EDGAR)
tek noktadan yönetir.

Temel Sorumlulukları:
  1. Verileri asenkron (non-blocking) olarak çekmek — arayüz asla donmaz.
  2. Her başarılı veriyi önbelleğe (bellek + disk) kaydetmek.
  3. Ağ / zaman aşımı / kaynak hatası oluştuğunda:
     - Uygulamanın işleyişini bozmamak,
     - Elde edilen en son geçerli veriyi döndürmeye devam etmek,
     - Sağlık durumunu (StreamHealthStatus) 'aksaklık var' olarak işaretlemek,
     - Arka planda otomatik yeniden deneme ile sorunu gidermeye çalışmak.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from src.config.settings import ALL_STOCKS, StockSymbol
from src.models.market_models import (
    FundamentalData,
    MacroSnapshot,
    ShortTermData,
    StreamHealthStatus,
)
from src.services.cache_store import CacheStore
from src.services.sec_edgar_service import fetch_sec_filings
from src.services.tcmb_service import fetch_currency_rates_with_fallback
from src.services.yahoo_service import (
    fetch_fundamental_data,
    fetch_market_indicators,
    fetch_short_term_data,
)


class MarketDataManager:
    """Tüm piyasa verilerini ve bağlantı sağlığını yöneten arka plan servisi."""

    def __init__(self, cache: Optional[CacheStore] = None) -> None:
        self.cache = cache or CacheStore()
        self.health = StreamHealthStatus()
        self._stock_map: dict[str, StockSymbol] = {s.ticker: s for s in ALL_STOCKS}

    def get_stock(self, ticker: str) -> StockSymbol:
        """Sembol adına göre StockSymbol nesnesini döndürür."""
        if ticker in self._stock_map:
            return self._stock_map[ticker]
        market = "BIST" if ticker.upper().endswith(".IS") else "ABD"
        return StockSymbol(ticker=ticker.upper(), display_name=ticker.upper(), market=market)

    # =========================================================================
    # 1. SAĞLIK DURUMU GÜNCELLEME YARDIMCILARI
    # =========================================================================
    def _record_success(self, source_name: str) -> None:
        """Bir kaynaktan veri başarıyla alındığında sağlık durumunu iyileştirir."""
        if source_name in self.health.failed_sources:
            self.health.failed_sources.remove(source_name)

        self.health.last_success_time = datetime.now()
        if not self.health.failed_sources:
            self.health.is_healthy = True
            self.health.error_message = ""
            self.health.retry_attempt = 0
            self.health.using_cached_data = False

    def _record_failure(self, source_name: str, error: Exception, has_cached: bool) -> None:
        """Hata oluştuğunda sağlık durumunu günceller ve önbellek kullanımını işaretler."""
        if source_name not in self.health.failed_sources:
            self.health.failed_sources.append(source_name)

        self.health.is_healthy = False
        self.health.retry_attempt += 1
        self.health.using_cached_data = has_cached
        self.health.error_message = f"{source_name}: {str(error)[:90]}"

    # =========================================================================
    # 2. MAKRO VE DÖVİZ VERİLERİ
    # =========================================================================
    async def get_macro_snapshot(self) -> Optional[MacroSnapshot]:
        """Döviz kurları (TCMB/Frankfurter) ve emtia/endeks verilerini çeker."""
        cache_key = "macro_snapshot"
        previous: Optional[MacroSnapshot] = self.cache.get_memory(cache_key)

        try:
            currencies, fallback_warning = await asyncio.to_thread(fetch_currency_rates_with_fallback)
            indicators = await asyncio.to_thread(fetch_market_indicators)

            snapshot = MacroSnapshot(
                currencies=currencies,
                indicators=indicators,
                updated_at=datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
                source_status=fallback_warning or "OK",
            )
            self.cache.save(cache_key, snapshot)
            self._record_success("Makro/Döviz")
            return snapshot
        except Exception as err:
            self._record_failure("Makro/Döviz", err, has_cached=previous is not None)
            return previous

    # =========================================================================
    # 3. UZUN VADELİ (TEMEL ANALİZ) VERİLERİ
    # =========================================================================
    async def get_fundamental_data(self, ticker: str) -> Optional[FundamentalData]:
        """Seçili hisse için uzun vadeli temel analiz + SEC EDGAR verilerini çeker."""
        stock = self.get_stock(ticker)
        cache_key = f"fundamental_{stock.ticker}"
        previous: Optional[FundamentalData] = self.cache.get_memory(cache_key)

        try:
            data = await asyncio.to_thread(fetch_fundamental_data, stock)

            # ABD hisseleri için SEC EDGAR resmi bildirimlerini de ekle
            if stock.sec_cik:
                try:
                    data.sec_filings = await asyncio.to_thread(fetch_sec_filings, stock.sec_cik)
                except Exception:
                    # SEC geçici olarak yanıt vermezse önceki bildirimleri koru
                    if previous and previous.sec_filings:
                        data.sec_filings = previous.sec_filings

            self.cache.save(cache_key, data)
            self._record_success(f"Temel({stock.ticker})")
            return data
        except Exception as err:
            self._record_failure(f"Temel({stock.ticker})", err, has_cached=previous is not None)
            return previous

    # =========================================================================
    # 4. KISA VADELİ (TRADE & TEKNİK ANALİZ) VERİLERİ
    # =========================================================================
    async def get_short_term_data(self, ticker: str) -> Optional[ShortTermData]:
        """Seçili hisse için kısa vadeli OHLCV ve teknik indikatör verilerini çeker."""
        stock = self.get_stock(ticker)
        cache_key = f"short_term_{stock.ticker}"
        previous: Optional[ShortTermData] = self.cache.get_memory(cache_key)

        try:
            data = await asyncio.to_thread(fetch_short_term_data, stock)
            self.cache.save(cache_key, data)
            self._record_success(f"KısaVade({stock.ticker})")
            return data
        except Exception as err:
            self._record_failure(f"KısaVade({stock.ticker})", err, has_cached=previous is not None)
            return previous
