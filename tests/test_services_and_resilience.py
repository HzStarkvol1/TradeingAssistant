"""Servisler, BeautifulSoup XML ayrıştırma, önbellek ve hata kurtarma testleri."""

from unittest.mock import patch
import pytest

from src.models.market_models import FundamentalData, ShortTermData, TechnicalIndicators
from src.services.cache_store import CacheStore
from src.services.data_manager import MarketDataManager
from src.services.tcmb_service import parse_tcmb_xml


SAMPLE_TCMB_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Tarih_Date Tarih="02.12.2026">
    <Currency CrossOrder="0" Kod="USD" CurrencyCode="USD">
        <ForexBuying>34.5120</ForexBuying>
        <ForexSelling>34.5740</ForexSelling>
    </Currency>
    <Currency CrossOrder="9" Kod="EUR" CurrencyCode="EUR">
        <ForexBuying>36.4100</ForexBuying>
        <ForexSelling>36.4800</ForexSelling>
    </Currency>
</Tarih_Date>
"""


def test_tcmb_xml_parsing_with_beautifulsoup():
    rates = parse_tcmb_xml(SAMPLE_TCMB_XML)
    assert len(rates) == 2
    assert rates[0].code == "USD/TRY"
    assert rates[0].buying == 34.512
    assert rates[0].source == "TCMB XML"
    assert rates[1].code == "EUR/TRY"


@pytest.mark.asyncio
async def test_data_manager_keeps_last_valid_data_on_failure_and_recovers(tmp_path):
    cache = CacheStore(cache_dir=tmp_path)
    manager = MarketDataManager(cache=cache)

    valid_short = ShortTermData(
        ticker="THYAO.IS",
        display_name="Türk Hava Yolları (THYAO)",
        market="BIST",
        currency="TRY",
        last_price=310.5,
        indicators=TechnicalIndicators(rsi_14=55.0, summary_signal="AL"),
        close_prices=[300.0, 305.0, 310.5],
        volumes=[100000.0, 120000.0, 150000.0],
        rsi_series=[50.0, 52.0, 55.0],
        updated_at="02.12.2026 13:40:00",
    )

    # 1. Başarılı veri çekimi
    with patch("src.services.data_manager.fetch_short_term_data", return_value=valid_short):
        result = await manager.get_short_term_data("THYAO.IS")
        assert result is not None
        assert result.last_price == 310.5
        assert manager.health.is_healthy is True

    # 2. Ağ / zaman aşımı hatası -> Son geçerli veri korunmalı, sağlık uyarısı açılmalı
    with patch(
        "src.services.data_manager.fetch_short_term_data",
        side_effect=TimeoutError("Bağlantı zaman aşımı"),
    ):
        fallback_result = await manager.get_short_term_data("THYAO.IS")
        assert fallback_result is not None
        assert fallback_result.last_price == 310.5  # Son geçerli veri korundu!
        assert manager.health.is_healthy is False
        assert manager.health.using_cached_data is True
        assert manager.health.retry_attempt == 1

    # 3. Arka planda bağlantı düzeldi -> Sağlık durumu otomatik normale dönmeli
    with patch("src.services.data_manager.fetch_short_term_data", return_value=valid_short):
        recovered = await manager.get_short_term_data("THYAO.IS")
        assert recovered is not None
        assert manager.health.is_healthy is True
        assert manager.health.using_cached_data is False
        assert manager.health.retry_attempt == 0
