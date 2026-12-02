"""Teknik analiz indikatör hesaplama testleri."""

from src.analytics.technical import (
    calculate_atr,
    calculate_bollinger_bands,
    calculate_ema,
    calculate_macd,
    calculate_rsi_series,
    calculate_sma,
    calculate_vwap,
    compute_all_indicators,
)


def test_sma_and_ema_basic():
    prices = [float(i) for i in range(1, 31)]
    assert calculate_sma(prices, 5) == 28.0
    ema9 = calculate_ema(prices, 9)
    assert ema9 is not None and 25.0 < ema9 < 30.0


def test_rsi_and_macd_and_bollinger():
    # Yükselen trend
    closes = [100.0 + i * 1.5 for i in range(60)]
    highs = [c + 1.0 for c in closes]
    lows = [c - 1.0 for c in closes]
    volumes = [1000.0 + i * 10 for i in range(60)]

    rsi = calculate_rsi_series(closes, 14)
    assert len(rsi) > 0
    assert rsi[-1] > 70.0  # Güçlü yükselişte RSI yüksek olmalı

    macd, sig, hist = calculate_macd(closes)
    assert macd is not None and sig is not None and hist is not None

    upper, mid, lower = calculate_bollinger_bands(closes)
    assert upper is not None and mid is not None and lower is not None
    assert upper > mid > lower

    atr = calculate_atr(highs, lows, closes)
    assert atr is not None and atr > 0

    vwap = calculate_vwap(highs, lows, closes, volumes)
    assert vwap is not None and vwap > 100.0

    ind, rsi_ser = compute_all_indicators(highs, lows, closes, volumes)
    assert ind.ema_9 is not None
    assert ind.sma_50 is not None
    assert ind.support_level is not None and ind.resistance_level is not None
    assert ind.summary_signal in {"GÜÇLÜ AL", "AL", "NÖTR", "SAT", "GÜÇLÜ SAT"}
    assert len(rsi_ser) > 0
