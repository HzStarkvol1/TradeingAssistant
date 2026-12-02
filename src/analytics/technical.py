"""
Teknik Analiz İndikatör Hesaplama Motoru
----------------------------------------
'veri-kaynakları.md' belgesindeki mimari öneriye uygun olarak, API istek
limitlerini tüketmeden ham OHLCV (Açılış, Yüksek, Düşük, Kapanış, Hacim)
verilerinden tüm teknik indikatörleri uygulama içinde hesaplar.

Hesaplanan İndikatörler:
  - SMA (Basit Hareketli Ortalama: 50, 200)
  - EMA (Üssel Hareketli Ortalama: 9, 21)
  - RSI (Göreceli Güç Endeksi: 14)
  - MACD (12, 26, 9)
  - Bollinger Bantları (20, 2)
  - ATR (Ortalama Gerçek Aralık: 14)
  - VWAP (Hacim Ağırlıklı Ortalama Fiyat)
  - Otomatik Destek / Direnç Seviyeleri
  - Özet Sinyal (AL / SAT / NÖTR)
"""

from __future__ import annotations

import math
from typing import Optional

from src.models.market_models import TechnicalIndicators


# =============================================================================
# 1. HAREKETLİ ORTALAMALAR (SMA & EMA)
# =============================================================================
def calculate_sma(values: list[float], period: int) -> Optional[float]:
    """Son `period` adet değerin Basit Hareketli Ortalamasını (SMA) hesaplar."""
    if len(values) < period or period <= 0:
        return None
    window = values[-period:]
    return round(sum(window) / period, 4)


def calculate_ema_series(values: list[float], period: int) -> list[float]:
    """Verilen seri için Üssel Hareketli Ortalama (EMA) serisini döndürür."""
    if len(values) < period or period <= 0:
        return []

    multiplier = 2.0 / (period + 1)
    # İlk EMA değeri, ilk `period` elemanının basit ortalamasıdır
    ema_values = [sum(values[:period]) / period]

    for price in values[period:]:
        next_ema = (price - ema_values[-1]) * multiplier + ema_values[-1]
        ema_values.append(next_ema)

    return ema_values


def calculate_ema(values: list[float], period: int) -> Optional[float]:
    """Son EMA değerini döndürür."""
    series = calculate_ema_series(values, period)
    return round(series[-1], 4) if series else None


# =============================================================================
# 2. RSI (GÖRECELİ GÜÇ ENDEKSİ)
# =============================================================================
def calculate_rsi_series(closes: list[float], period: int = 14) -> list[float]:
    """Wilder yöntemiyle RSI serisini hesaplar (grafik ve son değer için)."""
    if len(closes) <= period:
        return []

    gains: list[float] = []
    losses: list[float] = []

    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        gains.append(max(change, 0.0))
        losses.append(abs(min(change, 0.0)))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    rsi_list: list[float] = []
    for i in range(period, len(gains)):
        if avg_loss == 0:
            rsi = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100.0 - (100.0 / (1.0 + rs))
        rsi_list.append(round(rsi, 2))

        # Wilder yumuşatma (smoothing)
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    # Son noktayı da ekle
    if avg_loss == 0:
        rsi_list.append(100.0)
    else:
        rs = avg_gain / avg_loss
        rsi_list.append(round(100.0 - (100.0 / (1.0 + rs)), 2))

    return rsi_list


# =============================================================================
# 3. MACD (12, 26, 9)
# =============================================================================
def calculate_macd(
    closes: list[float],
    fast: int = 12,
    slow: int = 26,
    signal_period: int = 9,
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """MACD çizgisi, Sinyal çizgisi ve Histogram değerlerini hesaplar."""
    if len(closes) < slow + signal_period:
        return None, None, None

    ema_fast = calculate_ema_series(closes, fast)
    ema_slow = calculate_ema_series(closes, slow)

    # İki EMA serisini sondan hizala
    offset = len(ema_fast) - len(ema_slow)
    macd_line = [ema_fast[i + offset] - ema_slow[i] for i in range(len(ema_slow))]

    signal_line = calculate_ema_series(macd_line, signal_period)
    if not signal_line:
        return None, None, None

    last_macd = macd_line[-1]
    last_signal = signal_line[-1]
    last_hist = last_macd - last_signal
    return round(last_macd, 4), round(last_signal, 4), round(last_hist, 4)


# =============================================================================
# 4. BOLLINGER BANTLARI (20, 2)
# =============================================================================
def calculate_bollinger_bands(
    closes: list[float],
    period: int = 20,
    std_dev: float = 2.0,
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """Üst, Orta ve Alt Bollinger Bantlarını döndürür."""
    if len(closes) < period:
        return None, None, None

    window = closes[-period:]
    middle = sum(window) / period
    variance = sum((x - middle) ** 2 for x in window) / period
    sigma = math.sqrt(variance)

    upper = middle + (std_dev * sigma)
    lower = middle - (std_dev * sigma)
    return round(upper, 4), round(middle, 4), round(lower, 4)


# =============================================================================
# 5. ATR (ORTALAMA GERÇEK ARALIK) & VWAP
# =============================================================================
def calculate_atr(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    period: int = 14,
) -> Optional[float]:
    """14 periyotluk Ortalama Gerçek Aralık (ATR) hesaplar."""
    length = min(len(highs), len(lows), len(closes))
    if length <= period:
        return None

    true_ranges: list[float] = []
    for i in range(1, length):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        true_ranges.append(tr)

    recent = true_ranges[-period:]
    return round(sum(recent) / period, 4)


def calculate_vwap(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    volumes: list[float],
) -> Optional[float]:
    """Hacim Ağırlıklı Ortalama Fiyat (VWAP) hesaplar."""
    length = min(len(highs), len(lows), len(closes), len(volumes))
    if length == 0:
        return None

    cumulative_pv = 0.0
    cumulative_vol = 0.0
    for i in range(length):
        typical_price = (highs[i] + lows[i] + closes[i]) / 3.0
        vol = max(volumes[i], 0.0)
        cumulative_pv += typical_price * vol
        cumulative_vol += vol

    if cumulative_vol <= 0:
        return None
    return round(cumulative_pv / cumulative_vol, 4)


# =============================================================================
# 6. DESTEK / DİRENÇ VE ÖZET SİNYAL
# =============================================================================
def calculate_support_resistance(
    highs: list[float],
    lows: list[float],
    lookback: int = 20,
) -> tuple[Optional[float], Optional[float]]:
    """Son `lookback` mumdaki en düşük (destek) ve en yüksek (direnç) seviyeyi bulur."""
    if not highs or not lows:
        return None, None
    support = min(lows[-lookback:])
    resistance = max(highs[-lookback:])
    return round(support, 4), round(resistance, 4)


def build_summary_signal(ind: TechnicalIndicators, last_price: Optional[float]) -> str:
    """
    Hesaplanan indikatörlere göre basit ve şeffaf bir özet sinyal üretir:
    GÜÇLÜ AL / AL / NÖTR / SAT / GÜÇLÜ SAT
    """
    score = 0

    # RSI değerlendirmesi
    if ind.rsi_14 is not None:
        if ind.rsi_14 < 35:
            score += 1
        elif ind.rsi_14 > 65:
            score -= 1

    # MACD değerlendirmesi
    if ind.macd is not None and ind.macd_signal is not None:
        if ind.macd > ind.macd_signal:
            score += 1
        elif ind.macd < ind.macd_signal:
            score -= 1

    # EMA 9 / EMA 21 kesişimi
    if ind.ema_9 is not None and ind.ema_21 is not None:
        if ind.ema_9 > ind.ema_21:
            score += 1
        elif ind.ema_9 < ind.ema_21:
            score -= 1

    # Fiyat vs VWAP
    if last_price is not None and ind.vwap is not None:
        if last_price > ind.vwap:
            score += 1
        elif last_price < ind.vwap:
            score -= 1

    if score >= 3:
        return "GÜÇLÜ AL"
    if score >= 1:
        return "AL"
    if score <= -3:
        return "GÜÇLÜ SAT"
    if score <= -1:
        return "SAT"
    return "NÖTR"


# =============================================================================
# 7. ANA HESAPLAMA FONKSİYONU
# =============================================================================
def compute_all_indicators(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    volumes: list[float],
) -> tuple[TechnicalIndicators, list[float]]:
    """
    Ham OHLCV listelerini alır, tüm teknik indikatörleri ve RSI serisini döndürür.
    """
    rsi_series = calculate_rsi_series(closes, period=14)
    macd_val, macd_sig, macd_hist = calculate_macd(closes)
    bb_up, bb_mid, bb_low = calculate_bollinger_bands(closes)
    support, resistance = calculate_support_resistance(highs, lows)

    indicators = TechnicalIndicators(
        ema_9=calculate_ema(closes, 9),
        ema_21=calculate_ema(closes, 21),
        sma_50=calculate_sma(closes, 50),
        sma_200=calculate_sma(closes, 200),
        rsi_14=rsi_series[-1] if rsi_series else None,
        macd=macd_val,
        macd_signal=macd_sig,
        macd_hist=macd_hist,
        bb_upper=bb_up,
        bb_middle=bb_mid,
        bb_lower=bb_low,
        atr_14=calculate_atr(highs, lows, closes, 14),
        vwap=calculate_vwap(highs, lows, closes, volumes),
        support_level=support,
        resistance_level=resistance,
    )

    last_price = closes[-1] if closes else None
    indicators.summary_signal = build_summary_signal(indicators, last_price)
    return indicators, rsi_series
