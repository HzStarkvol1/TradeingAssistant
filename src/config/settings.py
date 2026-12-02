"""
Uygulama Yapılandırma ve Sabitler Modülü
----------------------------------------
Tüm veri kaynağı adresleri, takip edilen hisseler, yenileme süreleri
ve hata yönetimi parametreleri bu dosyada merkezi olarak tutulur.

ÖNEMLİ KURAL:
Bu uygulamada yalnızca 'veri-kaynakları.md' dosyasında belirtilen
ücretsiz veri kaynakları kullanılır:
  1. Yahoo Finance (yfinance)
  2. TCMB Günlük XML (BeautifulSoup ile ayrıştırılır)
  3. Frankfurter API (Döviz kurları yedeği)
  4. SEC EDGAR API (ABD resmi 10-K, 10-Q, 8-K, Form 4 bildirimleri)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import sys


# =============================================================================
# 1. UYGULAMA GENEL BİLGİLERİ
# =============================================================================
APP_NAME = "Yatırım Terminali"
APP_SUBTITLE = "Uzun & Kısa Vadeli Yatırımcı Bilgi ve Analiz Platformu"
APP_VERSION = "1.0.0"


# =============================================================================
# 2. YENİLEME VE ZAMAN AŞIMI AYARLARI (SANİYE)
# =============================================================================
# Kısa vadeli veriler ve canlı fiyat akışı sık güncellenir
SHORT_TERM_REFRESH_SECONDS = 15

# Uzun vadeli temel analiz verileri (bilanço, çarpanlar, SEC) daha seyrek değişir
LONG_TERM_REFRESH_SECONDS = 120

# Makroekonomi ve döviz kurları yenileme süresi
MACRO_REFRESH_SECONDS = 30

# Ağ istekleri için zaman aşımı (saniye)
HTTP_TIMEOUT_SECONDS = 8.0

# Hata durumunda arka planda otomatik kurtarma (retry) bekleme süreleri (saniye)
RETRY_BASE_DELAY_SECONDS = 5
RETRY_MAX_DELAY_SECONDS = 30


# =============================================================================
# 3. RESMİ VE ÜCRETSİZ VERİ KAYNAĞI ADRESLERİ (veri-kaynakları.md)
# =============================================================================
TCMB_DAILY_XML_URL = "https://www.tcmb.gov.tr/kurlar/today.xml"
FRANKFURTER_LATEST_URL = "https://api.frankfurter.app/latest?from=USD&to=TRY,EUR,GBP"
SEC_EDGAR_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"

# SEC EDGAR API için zorunlu HTTP User-Agent başlığı
SEC_EDGAR_HEADERS = {
    "User-Agent": "YatirimTerminali/1.0 (iletisim@yatirimterminali.local)",
    "Accept-Encoding": "gzip, deflate",
}


# =============================================================================
# 4. TAKİP EDİLEN HİSSELER VE PİYASA SEMBOLLERİ
# =============================================================================
@dataclass(frozen=True)
class StockSymbol:
    """Takip edilen bir hisse senedini tanımlar."""
    ticker: str          # Yahoo Finance sembolü (örn: THYAO.IS, AAPL)
    display_name: str    # Ekranda görünecek kısa ad
    market: str          # "BIST" veya "ABD"
    sec_cik: str = ""    # ABD hisseleri için 10 haneli SEC CIK numarası


# BIST (Türkiye Borsası) varsayılan takip listesi
BIST_STOCKS: tuple[StockSymbol, ...] = (
    StockSymbol("THYAO.IS", "Türk Hava Yolları (THYAO)", "BIST"),
    StockSymbol("ASELS.IS", "Aselsan (ASELS)", "BIST"),
    StockSymbol("TUPRS.IS", "Tüpraş (TUPRS)", "BIST"),
    StockSymbol("BIMAS.IS", "BİM Mağazalar (BIMAS)", "BIST"),
    StockSymbol("AKBNK.IS", "Akbank (AKBNK)", "BIST"),
)

# ABD (NYSE / NASDAQ) varsayılan takip listesi
US_STOCKS: tuple[StockSymbol, ...] = (
    StockSymbol("AAPL", "Apple Inc. (AAPL)", "ABD", "0000320193"),
    StockSymbol("MSFT", "Microsoft Corp. (MSFT)", "ABD", "0000789019"),
    StockSymbol("NVDA", "NVIDIA Corp. (NVDA)", "ABD", "0001045810"),
    StockSymbol("AMZN", "Amazon.com Inc. (AMZN)", "ABD", "0001018724"),
    StockSymbol("GOOGL", "Alphabet Inc. (GOOGL)", "ABD", "0001652044"),
)

ALL_STOCKS: tuple[StockSymbol, ...] = BIST_STOCKS + US_STOCKS

# Emtia, Endeks ve Makro Sembolleri (Yahoo Finance)
COMMODITY_AND_INDEX_SYMBOLS: dict[str, str] = {
    "Ons Altın (USD)": "GC=F",
    "Brent Petrol (USD)": "BZ=F",
    "VIX Korku Endeksi": "^VIX",
    "DXY Dolar Endeksi": "DX-Y.NYB",
    "ABD 10Y Tahvil (%)": "^TNX",
    "BIST 100 Endeksi": "XU100.IS",
    "S&P 500 Endeksi": "^GSPC",
}


# =============================================================================
# 5. ÖNBELLEK (CACHE) DOSYA YOLU
# =============================================================================
def get_cache_dir() -> Path:
    """
    Son geçerli verilerin saklandığı yerel önbellek dizinini döndürür.
    PyInstaller ile tek .exe olarak çalıştırıldığında da güvenle yazılabilir
    bir konum (kullanıcı yerel uygulama verileri) seçilir.
    """
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base_dir = Path(local_app_data) / "YatirimTerminali" / "cache"
    else:
        base_dir = Path.home() / ".yatirim_terminali" / "cache"

    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir


def is_frozen_exe() -> bool:
    """Uygulamanın PyInstaller tek .exe olarak çalışıp çalışmadığını döndürür."""
    return getattr(sys, "frozen", False)
