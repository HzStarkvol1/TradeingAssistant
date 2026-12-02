"""
Yahoo Finance (yfinance) Veri Servisi
-------------------------------------
'veri-kaynakları.md' belgesinde hem BIST (.IS) hem ABD hisseleri hem de
emtia/endeksler için tanımlanan ücretsiz Yahoo Finance kaynağını yönetir.

Sağladığı Veriler:
  1. Uzun Vadeli (Temel Analiz) : Çarpanlar, kârlılık, temettü, gelir/kâr serileri
  2. Kısa Vadeli (Trade/Teknik) : OHLCV mum verileri, hacim, pre/post market, teknik analiz
  3. Makro / Emtia / Endeksler  : Ons Altın, Brent, VIX, DXY, ABD 10Y, BIST 100, S&P 500
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

import yfinance as yf

from src.analytics.technical import compute_all_indicators
from src.config.settings import COMMODITY_AND_INDEX_SYMBOLS, StockSymbol
from src.models.market_models import (
    FundamentalData,
    MarketIndicator,
    ShortTermData,
)


# =============================================================================
# 1. YARDIMCI GÜVENLİ DÖNÜŞÜM FONKSİYONLARI
# =============================================================================
def _safe_float(value: Any, multiplier: float = 1.0, digits: int = 2) -> Optional[float]:
    """None, NaN veya geçersiz değerleri güvenle float'a çevirir."""
    if value is None:
        return None
    try:
        num = float(value)
        if num != num:  # NaN kontrolü
            return None
        return round(num * multiplier, digits)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> Optional[int]:
    """Değeri güvenle tam sayıya çevirir."""
    if value is None:
        return None
    try:
        num = float(value)
        if num != num:
            return None
        return int(num)
    except (TypeError, ValueError):
        return None


def _now_str() -> str:
    return datetime.now().strftime("%d.%m.%Y %H:%M:%S")


# =============================================================================
# 2. UZUN VADELİ (TEMEL ANALİZ) VERİ ÇEKİCİ
# =============================================================================
def fetch_fundamental_data(stock: StockSymbol) -> FundamentalData:
    """
    Seçili hisse senedi için temel analiz verilerini, mali tablo özetlerini
    ve temettü geçmişini Yahoo Finance üzerinden çeker.
    """
    ticker = yf.Ticker(stock.ticker)
    info = ticker.info or {}

    if not info or ("regularMarketPrice" not in info and "currentPrice" not in info and "previousClose" not in info):
        raise ValueError(f"{stock.ticker} için temel analiz verisi alınamadı.")

    current_price = _safe_float(
        info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
    )

    # Gelir ve Net Kâr yıllık serilerini çıkar (grafikler için)
    revenue_labels: list[str] = []
    revenue_values: list[float] = []
    net_income_values: list[float] = []

    try:
        income_stmt = ticker.income_stmt
        if income_stmt is not None and not income_stmt.empty:
            columns = list(reversed(income_stmt.columns[:4]))
            for col in columns:
                year_label = str(col)[:4]
                rev = None
                net = None
                if "Total Revenue" in income_stmt.index:
                    rev = _safe_float(income_stmt.loc["Total Revenue", col], digits=0)
                if "Net Income" in income_stmt.index:
                    net = _safe_float(income_stmt.loc["Net Income", col], digits=0)
                if rev is not None:
                    revenue_labels.append(year_label)
                    revenue_values.append(rev)
                    net_income_values.append(net if net is not None else 0.0)
    except Exception:
        pass

    # Temettü geçmişi (son 5 ödeme)
    dividend_labels: list[str] = []
    dividend_values: list[float] = []
    try:
        dividends = ticker.dividends
        if dividends is not None and len(dividends) > 0:
            tail = dividends.tail(5)
            for idx, val in tail.items():
                dividend_labels.append(str(idx)[:10])
                dividend_values.append(round(float(val), 4))
    except Exception:
        pass

    # Temettü verimi bazen 0.03 bazen 3.0 gelebilir; normalize et
    raw_div_yield = _safe_float(info.get("dividendYield"), digits=4)
    if raw_div_yield is not None and raw_div_yield <= 1.0:
        div_yield_pct = round(raw_div_yield * 100.0, 2)
    else:
        div_yield_pct = _safe_float(raw_div_yield, digits=2)

    return FundamentalData(
        ticker=stock.ticker,
        display_name=stock.display_name,
        market=stock.market,
        currency=str(info.get("currency", "TRY" if stock.market == "BIST" else "USD")),
        current_price=current_price,
        market_cap=_safe_float(info.get("marketCap"), digits=0),
        pe_ratio=_safe_float(info.get("trailingPE")),
        forward_pe=_safe_float(info.get("forwardPE")),
        pb_ratio=_safe_float(info.get("priceToBook")),
        ps_ratio=_safe_float(info.get("priceToSalesTrailing12Months")),
        ev_ebitda=_safe_float(info.get("enterpriseToEbitda")),
        peg_ratio=_safe_float(info.get("pegRatio")),
        roe=_safe_float(info.get("returnOnEquity"), multiplier=100.0),
        roa=_safe_float(info.get("returnOnAssets"), multiplier=100.0),
        gross_margin=_safe_float(info.get("grossMargins"), multiplier=100.0),
        operating_margin=_safe_float(info.get("operatingMargins"), multiplier=100.0),
        profit_margin=_safe_float(info.get("profitMargins"), multiplier=100.0),
        debt_to_equity=_safe_float(info.get("debtToEquity")),
        current_ratio=_safe_float(info.get("currentRatio")),
        dividend_yield=div_yield_pct,
        payout_ratio=_safe_float(info.get("payoutRatio"), multiplier=100.0),
        target_mean_price=_safe_float(info.get("targetMeanPrice")),
        recommendation=str(info.get("recommendationKey", "-")).upper(),
        institutional_pct=_safe_float(info.get("heldPercentInstitutions"), multiplier=100.0),
        revenue_labels=revenue_labels,
        revenue_values=revenue_values,
        net_income_values=net_income_values,
        dividend_labels=dividend_labels,
        dividend_values=dividend_values,
        updated_at=_now_str(),
    )


# =============================================================================
# 3. KISA VADELİ (TRADE & TEKNİK ANALİZ) VERİ ÇEKİCİ
# =============================================================================
def fetch_short_term_data(stock: StockSymbol) -> ShortTermData:
    """
    Seçili hisse senedi için OHLCV mum verilerini çeker ve uygulama içi
    teknik indikatör motoruyla (RSI, MACD, EMA, Bollinger, ATR, VWAP) işler.
    """
    ticker = yf.Ticker(stock.ticker)

    # Son 3 aylık günlük mumlar (SMA 50/200, MACD, RSI ve grafikler için sağlam seri)
    hist = ticker.history(period="3mo", interval="1d")
    if hist is None or hist.empty:
        raise ValueError(f"{stock.ticker} için OHLCV fiyat verisi alınamadı.")

    highs = [float(x) for x in hist["High"].tolist()]
    lows = [float(x) for x in hist["Low"].tolist()]
    closes = [float(x) for x in hist["Close"].tolist()]
    volumes = [float(x) for x in hist["Volume"].tolist()]
    timestamps = [str(idx)[:10] for idx in hist.index]

    indicators, rsi_series = compute_all_indicators(highs, lows, closes, volumes)

    info = {}
    try:
        info = ticker.info or {}
    except Exception:
        info = {}

    last_price = _safe_float(info.get("regularMarketPrice") or closes[-1])
    prev_close = _safe_float(
        info.get("previousClose") or (closes[-2] if len(closes) >= 2 else closes[-1])
    )
    change_pct = None
    if last_price is not None and prev_close and prev_close > 0:
        change_pct = round(((last_price - prev_close) / prev_close) * 100.0, 2)

    return ShortTermData(
        ticker=stock.ticker,
        display_name=stock.display_name,
        market=stock.market,
        currency=str(info.get("currency", "TRY" if stock.market == "BIST" else "USD")),
        last_price=last_price,
        open_price=_safe_float(info.get("open") or hist["Open"].iloc[-1]),
        day_high=_safe_float(info.get("dayHigh") or highs[-1]),
        day_low=_safe_float(info.get("dayLow") or lows[-1]),
        prev_close=prev_close,
        change_pct=change_pct,
        volume=_safe_int(info.get("volume") or volumes[-1]),
        avg_volume=_safe_int(info.get("averageVolume")),
        pre_market_price=_safe_float(info.get("preMarketPrice")),
        post_market_price=_safe_float(info.get("postMarketPrice")),
        short_percent_of_float=_safe_float(info.get("shortPercentOfFloat"), multiplier=100.0),
        indicators=indicators,
        timestamps=timestamps[-30:],
        close_prices=closes[-30:],
        volumes=volumes[-30:],
        rsi_series=rsi_series[-30:],
        updated_at=_now_str(),
    )


# =============================================================================
# 4. MAKRO, EMTİA VE ENDEKS VERİ ÇEKİCİ
# =============================================================================
def fetch_market_indicators() -> list[MarketIndicator]:
    """Ons Altın, Brent Petrol, VIX, DXY, ABD 10Y, BIST 100 ve S&P 500 verilerini çeker."""
    results: list[MarketIndicator] = []

    for label, symbol in COMMODITY_AND_INDEX_SYMBOLS.items():
        try:
            hist = yf.Ticker(symbol).history(period="5d", interval="1d")
            if hist is None or hist.empty:
                continue
            closes = [float(x) for x in hist["Close"].tolist()]
            last_val = round(closes[-1], 2)
            change_pct = None
            if len(closes) >= 2 and closes[-2] > 0:
                change_pct = round(((closes[-1] - closes[-2]) / closes[-2]) * 100.0, 2)
            results.append(
                MarketIndicator(
                    name=label,
                    symbol=symbol,
                    price=last_val,
                    change_pct=change_pct,
                )
            )
        except Exception:
            continue

    if not results:
        raise RuntimeError("Emtia ve endeks verilerine erişilemedi.")
    return results
