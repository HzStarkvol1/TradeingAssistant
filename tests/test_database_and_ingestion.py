"""SQLite veritabanı ve ayrıştırılmış asenkron veri toplayıcı testleri."""

from unittest.mock import patch
import time
import pytest

from src.config.settings import StockSymbol
from src.database.repository import MarketDatabase
from src.models.market_models import ShortTermData, TechnicalIndicators
from src.services.ingestion_worker import AsyncIngestionWorker


def test_database_returns_latest_record_by_timestamp(tmp_path):
    db = MarketDatabase(db_path=tmp_path / "test.db")

    old_data = ShortTermData(
        ticker="THYAO.IS",
        display_name="THYAO",
        market="BIST",
        currency="TRY",
        last_price=300.0,
        indicators=TechnicalIndicators(rsi_14=48.0),
        updated_at="02.12.2026 13:00:00",
    )
    new_data = ShortTermData(
        ticker="THYAO.IS",
        display_name="THYAO",
        market="BIST",
        currency="TRY",
        last_price=315.5,
        indicators=TechnicalIndicators(rsi_14=61.0),
        updated_at="02.12.2026 13:05:00",
    )

    db.save_short_term(old_data)
    time.sleep(0.02)
    db.save_short_term(new_data)

    latest, ts = db.get_latest_short_term("THYAO.IS")
    assert latest is not None
    assert latest.last_price == 315.5
    assert latest.updated_at == "02.12.2026 13:05:00"
    assert ts > 0


@pytest.mark.asyncio
async def test_ingestion_worker_writes_to_db_and_preserves_on_error(tmp_path):
    db = MarketDatabase(db_path=tmp_path / "test_ingest.db")
    worker = AsyncIngestionWorker(db=db, initial_ticker="THYAO.IS")
    stock = StockSymbol("THYAO.IS", "THYAO", "BIST")

    valid_short = ShortTermData(
        ticker="THYAO.IS",
        display_name="THYAO",
        market="BIST",
        currency="TRY",
        last_price=312.0,
        indicators=TechnicalIndicators(rsi_14=55.0, summary_signal="AL"),
        updated_at="02.12.2026 14:00:00",
    )

    # 1. Başarılı çekim -> veritabanına yazılmalı
    with patch("src.services.ingestion_worker.fetch_short_term_data", return_value=valid_short):
        await worker.ingest_short_term(stock)

    saved, _ = db.get_latest_short_term("THYAO.IS")
    health, _ = db.get_health()
    assert saved is not None and saved.last_price == 312.0
    assert health.is_healthy is True

    # 2. Ağ hatası -> DB'deki son geçerli veri korunmalı, health uyarıya geçmeli
    with patch(
        "src.services.ingestion_worker.fetch_short_term_data",
        side_effect=TimeoutError("Ağ zaman aşımı"),
    ):
        await worker.ingest_short_term(stock)

    still_saved, _ = db.get_latest_short_term("THYAO.IS")
    health_err, _ = db.get_health()
    assert still_saved is not None and still_saved.last_price == 312.0
    assert health_err.is_healthy is False
    assert health_err.using_cached_data is True

    # 3. Kurtarma -> health tekrar sağlıklı olmalı
    with patch("src.services.ingestion_worker.fetch_short_term_data", return_value=valid_short):
        await worker.ingest_short_term(stock)

    health_ok, _ = db.get_health()
    assert health_ok.is_healthy is True
    assert health_ok.using_cached_data is False


def test_manual_refresh_debounce_coalescing(tmp_path):
    db = MarketDatabase(db_path=tmp_path / "debounce.db")
    worker = AsyncIngestionWorker(db=db)

    # Art arda 10 kez 'r' tetiklendiğinde çökmeden birleştirilmeli
    for _ in range(10):
        worker.request_manual_refresh()
    assert worker._force_refresh_flag.is_set()
