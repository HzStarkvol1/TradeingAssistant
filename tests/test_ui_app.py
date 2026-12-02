"""Textual terminal arayüzü entegrasyon ve stres (hızlı sekme + r yenileme) testleri."""

from datetime import datetime
import time
import pytest

from src.database.repository import MarketDatabase
from src.models.market_models import (
    CurrencyRate,
    FundamentalData,
    MacroSnapshot,
    MarketIndicator,
    ShortTermData,
    StreamHealthStatus,
    TechnicalIndicators,
)
from src.ui.app import YatirimTerminaliApp
from src.ui.widgets import ClockWidget, LongTermView, ShortTermView, StreamAlertWidget


def _seed_database(tmp_path) -> MarketDatabase:
    db = MarketDatabase(db_path=tmp_path / "ui_test.db")

    db.save_fundamental(
        FundamentalData(
            ticker="THYAO.IS",
            display_name="Türk Hava Yolları (THYAO)",
            market="BIST",
            currency="TRY",
            current_price=310.5,
            pe_ratio=4.8,
            pb_ratio=0.95,
            roe=22.5,
            revenue_labels=["2023", "2024"],
            revenue_values=[500_000_000_000, 620_000_000_000],
            net_income_values=[90_000_000_000, 110_000_000_000],
            dividend_labels=["2024-05-01"],
            dividend_values=[5.25],
            updated_at="02.12.2026 14:00:00",
        )
    )
    db.save_short_term(
        ShortTermData(
            ticker="THYAO.IS",
            display_name="Türk Hava Yolları (THYAO)",
            market="BIST",
            currency="TRY",
            last_price=310.5,
            change_pct=1.45,
            indicators=TechnicalIndicators(ema_9=308.0, ema_21=304.0, rsi_14=58.2, summary_signal="AL"),
            close_prices=[300.0, 303.0, 307.0, 310.5],
            volumes=[1_000_000, 1_200_000, 1_500_000, 1_800_000],
            rsi_series=[50.0, 53.0, 56.0, 58.2],
            updated_at="02.12.2026 14:00:00",
        )
    )
    db.save_macro(
        MacroSnapshot(
            currencies=[CurrencyRate("USD/TRY", 34.5, 34.6, "TCMB XML")],
            indicators=[MarketIndicator("VIX Korku Endeksi", "^VIX", 14.2, -1.1)],
            updated_at="02.12.2026 14:00:00",
        )
    )
    db.save_health(StreamHealthStatus(is_healthy=True, last_success_time=datetime.now()))
    return db


@pytest.mark.asyncio
async def test_ui_reads_from_db_and_handles_rapid_tab_and_refresh_stress(tmp_path):
    db = _seed_database(tmp_path)
    app = YatirimTerminaliApp(db=db, auto_start_worker=False)

    async with app.run_test() as pilot:
        await pilot.pause(0.1)

        # 1. Saat bileşeni ve her iki sekme mevcut olmalı
        assert app.query_one("#clock-widget", ClockWidget) is not None
        long_view = app.query_one("#long-term-view", LongTermView)
        short_view = app.query_one("#short-term-view", ShortTermView)

        # 2. Grafikler sekmenin en alt bölümünde yer almalı
        assert "charts-section" in long_view.children[-1].classes
        assert "charts-section" in short_view.children[-1].classes

        # 3. STRES TESTİ: Hızlı sekme geçişi ve art arda 'r' yenileme
        start = time.perf_counter()
        await pilot.press(*(["2", "r", "1", "r"] * 5))
        elapsed = time.perf_counter() - start
        # Donma olmadan tamamlanmalı ve son aktif sekme 'tab-long' olmalı
        assert elapsed < 10.0
        assert app.query_one("#main-tabs").active == "tab-long"

        # 4. DB üzerinden gelen sağlık uyarısı ekranda dikkat çekici rozete yansımalı
        alert = app.query_one("#stream-alert", StreamAlertWidget)
        assert "healthy" in alert.classes

        db.save_health(
            StreamHealthStatus(
                is_healthy=False,
                error_message="Zaman aşımı",
                retry_attempt=2,
                using_cached_data=True,
            )
        )
        app._sync_from_database()
        assert "warning" in alert.classes
        assert "healthy" not in alert.classes
