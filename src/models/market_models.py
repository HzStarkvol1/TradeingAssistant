"""
Veri Modelleri (Data Models)
----------------------------
Uygulama genelinde kullanılan tüm finansal veri yapıları bu dosyada
dataclass olarak tanımlanır. Bu sayede servisler, analiz motoru ve
arayüz arasında tip güvenli ve okunabilir bir veri akışı sağlanır.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


# =============================================================================
# 1. MAKROEKONOMİ VE DÖVİZ MODELLERİ
# =============================================================================
@dataclass
class CurrencyRate:
    """Tek bir döviz kurunun anlık bilgisini tutar."""
    code: str                   # Örn: "USD/TRY", "EUR/TRY"
    buying: Optional[float]     # Alış fiyatı
    selling: Optional[float]    # Satış fiyatı
    source: str                 # Örn: "TCMB XML" veya "Frankfurter API"


@dataclass
class MarketIndicator:
    """Emtia, endeks veya makro gösterge verisi (Altın, VIX, BIST100 vb.)."""
    name: str
    symbol: str
    price: Optional[float]
    change_pct: Optional[float]


@dataclass
class MacroSnapshot:
    """Tüm döviz kurları ve makro göstergelerin anlık özeti."""
    currencies: list[CurrencyRate] = field(default_factory=list)
    indicators: list[MarketIndicator] = field(default_factory=list)
    updated_at: str = ""
    source_status: str = "OK"


# =============================================================================
# 2. UZUN VADELİ (TEMEL ANALİZ) MODELLERİ
# =============================================================================
@dataclass
class SecFiling:
    """SEC EDGAR üzerinden çekilen resmi şirket bildirimi (10-K, 10-Q, Form 4)."""
    form_type: str
    filing_date: str
    description: str


@dataclass
class FundamentalData:
    """Bir hisse senedinin uzun vadeli temel analiz verileri."""
    ticker: str
    display_name: str
    market: str
    currency: str = ""
    current_price: Optional[float] = None
    market_cap: Optional[float] = None

    # Değerleme Çarpanları
    pe_ratio: Optional[float] = None            # F/K (Trailing P/E)
    forward_pe: Optional[float] = None          # İleri F/K (Forward P/E)
    pb_ratio: Optional[float] = None            # PD/DD (Price to Book)
    ps_ratio: Optional[float] = None            # Fiyat/Satış (Price to Sales)
    ev_ebitda: Optional[float] = None           # FD/FAVÖK (EV/EBITDA)
    peg_ratio: Optional[float] = None           # PEG Oranı

    # Kârlılık ve Borçluluk
    roe: Optional[float] = None                 # Özsermaye Kârlılığı (%)
    roa: Optional[float] = None                 # Aktif Kârlılığı (%)
    gross_margin: Optional[float] = None        # Brüt Kâr Marjı (%)
    operating_margin: Optional[float] = None    # Faaliyet Kâr Marjı (%)
    profit_margin: Optional[float] = None       # Net Kâr Marjı (%)
    debt_to_equity: Optional[float] = None      # Borç / Özsermaye
    current_ratio: Optional[float] = None       # Cari Oran

    # Temettü ve Sermaye
    dividend_yield: Optional[float] = None      # Temettü Verimi (%)
    payout_ratio: Optional[float] = None        # Temettü Dağıtma Oranı (%)

    # Analist Beklentileri ve Kurumsal Sahiplik
    target_mean_price: Optional[float] = None   # 12 Aylık Ortalama Hedef Fiyat
    recommendation: str = "-"                   # Al / Tut / Sat özeti
    institutional_pct: Optional[float] = None   # Kurumsal Sahiplik (%)

    # Grafik için yıllık/çeyreklik özet seriler
    revenue_labels: list[str] = field(default_factory=list)
    revenue_values: list[float] = field(default_factory=list)
    net_income_values: list[float] = field(default_factory=list)
    dividend_labels: list[str] = field(default_factory=list)
    dividend_values: list[float] = field(default_factory=list)

    # ABD hisseleri için SEC EDGAR bildirimleri
    sec_filings: list[SecFiling] = field(default_factory=list)

    updated_at: str = ""


# =============================================================================
# 3. KISA VADELİ (TRADE & TEKNİK ANALİZ) MODELLERİ
# =============================================================================
@dataclass
class TechnicalIndicators:
    """Ham OHLCV verisinden uygulama içi hesaplanan teknik indikatörler."""
    ema_9: Optional[float] = None
    ema_21: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    rsi_14: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    bb_upper: Optional[float] = None
    bb_middle: Optional[float] = None
    bb_lower: Optional[float] = None
    atr_14: Optional[float] = None
    vwap: Optional[float] = None
    support_level: Optional[float] = None
    resistance_level: Optional[float] = None
    summary_signal: str = "NÖTR"  # AL / SAT / NÖTR


@dataclass
class ShortTermData:
    """Bir hisse senedinin kısa vadeli trade ve teknik analiz verileri."""
    ticker: str
    display_name: str
    market: str
    currency: str = ""

    # Anlık / Gün içi Fiyat Bilgileri
    last_price: Optional[float] = None
    open_price: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    prev_close: Optional[float] = None
    change_pct: Optional[float] = None
    volume: Optional[int] = None
    avg_volume: Optional[int] = None

    # Uzatılmış Seans (ABD) ve Kısa Vade Metrikleri
    pre_market_price: Optional[float] = None
    post_market_price: Optional[float] = None
    short_percent_of_float: Optional[float] = None

    # Hesaplanan Teknik İndikatörler
    indicators: TechnicalIndicators = field(default_factory=TechnicalIndicators)

    # Grafik için OHLCV kapanış ve hacim serileri
    timestamps: list[str] = field(default_factory=list)
    close_prices: list[float] = field(default_factory=list)
    volumes: list[float] = field(default_factory=list)
    rsi_series: list[float] = field(default_factory=list)

    updated_at: str = ""


# =============================================================================
# 4. SİSTEM VE VERİ AKIŞI SAĞLIK DURUMU
# =============================================================================
@dataclass
class StreamHealthStatus:
    """
    Veri akışında kesinti/hata olup olmadığını izleyen durum modeli.
    Hata durumunda ekranın köşesinde dikkat çekici uyarı göstermek için kullanılır.
    """
    is_healthy: bool = True
    error_message: str = ""
    failed_sources: list[str] = field(default_factory=list)
    last_success_time: Optional[datetime] = None
    retry_attempt: int = 0
    using_cached_data: bool = False
