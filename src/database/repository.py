"""
SQLite Veritabanı Katmanı (WAL Modu)
------------------------------------
İnternetten veri çekme birimi (IngestionWorker) ile ekrana yazdırma birimi
(Textual UI) arasında tam ayrıştırma (decoupling) sağlayan yerel veritabanıdır.

Akış:
  İnternet (API/Kaynak) ---> IngestionWorker ---> SQLite (WAL) ---> UI ---> Sekme

Neden WAL (Write-Ahead Logging)?
  - Arka plan yazıcısı veritabanına yazarken, arayüz okuyucusu HİÇBİR ZAMAN
    kilitlenmeden (non-blocking) en güncel tarih/saatli veriyi okuyabilir.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Optional

from src.config.settings import get_cache_dir
from src.models.market_models import (
    CurrencyRate,
    FundamentalData,
    MacroSnapshot,
    MarketIndicator,
    SecFiling,
    ShortTermData,
    StreamHealthStatus,
    TechnicalIndicators,
)


class MarketDatabase:
    """Thread-safe, WAL modlu SQLite veri deposu."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (get_cache_dir() / "yatirim_terminali.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        self._local = threading.local()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn: Optional[sqlite3.Connection] = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA temp_store=MEMORY;")
            self._local.conn = conn
        return conn

    def _init_schema(self) -> None:
        """Tabloları ve tarih/saat indekslerini oluşturur."""
        with self._write_lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS short_term_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    fetched_ts REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_short_ticker_ts
                    ON short_term_snapshots (ticker, fetched_ts DESC);

                CREATE TABLE IF NOT EXISTS fundamental_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    fetched_ts REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_fund_ticker_ts
                    ON fundamental_snapshots (ticker, fetched_ts DESC);

                CREATE TABLE IF NOT EXISTS macro_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    payload_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    fetched_ts REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_macro_ts
                    ON macro_snapshots (fetched_ts DESC);

                CREATE TABLE IF NOT EXISTS stream_health (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    is_healthy INTEGER NOT NULL,
                    error_message TEXT NOT NULL,
                    failed_sources_json TEXT NOT NULL,
                    last_success_iso TEXT,
                    retry_attempt INTEGER NOT NULL,
                    using_cached_data INTEGER NOT NULL,
                    updated_ts REAL NOT NULL
                );
                """
            )

    # =========================================================================
    # 1. YAZMA İŞLEMLERİ (YALNIZCA ARKA PLAN VERİ TOPLAYICI KULLANIR)
    # =========================================================================
    def save_short_term(self, data: ShortTermData) -> None:
        now_ts = time.time()
        payload = json.dumps(asdict(data), ensure_ascii=False)
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO short_term_snapshots (ticker, payload_json, recorded_at, fetched_ts)
                VALUES (?, ?, ?, ?)
                """,
                (data.ticker, payload, data.updated_at, now_ts),
            )
            # Eski geçmişi temizle (her hisse için son 20 kayıt yeterli)
            conn.execute(
                """
                DELETE FROM short_term_snapshots
                WHERE ticker = ? AND id NOT IN (
                    SELECT id FROM short_term_snapshots
                    WHERE ticker = ? ORDER BY fetched_ts DESC LIMIT 20
                )
                """,
                (data.ticker, data.ticker),
            )

    def save_fundamental(self, data: FundamentalData) -> None:
        now_ts = time.time()
        payload = json.dumps(asdict(data), ensure_ascii=False)
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO fundamental_snapshots (ticker, payload_json, recorded_at, fetched_ts)
                VALUES (?, ?, ?, ?)
                """,
                (data.ticker, payload, data.updated_at, now_ts),
            )
            conn.execute(
                """
                DELETE FROM fundamental_snapshots
                WHERE ticker = ? AND id NOT IN (
                    SELECT id FROM fundamental_snapshots
                    WHERE ticker = ? ORDER BY fetched_ts DESC LIMIT 10
                )
                """,
                (data.ticker, data.ticker),
            )

    def save_macro(self, snapshot: MacroSnapshot) -> None:
        now_ts = time.time()
        payload = json.dumps(asdict(snapshot), ensure_ascii=False)
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO macro_snapshots (payload_json, recorded_at, fetched_ts)
                VALUES (?, ?, ?)
                """,
                (payload, snapshot.updated_at, now_ts),
            )
            conn.execute(
                """
                DELETE FROM macro_snapshots
                WHERE id NOT IN (
                    SELECT id FROM macro_snapshots ORDER BY fetched_ts DESC LIMIT 20
                )
                """
            )

    def save_health(self, health: StreamHealthStatus) -> None:
        now_ts = time.time()
        last_iso = health.last_success_time.isoformat() if health.last_success_time else None
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO stream_health (
                    id, is_healthy, error_message, failed_sources_json,
                    last_success_iso, retry_attempt, using_cached_data, updated_ts
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    is_healthy = excluded.is_healthy,
                    error_message = excluded.error_message,
                    failed_sources_json = excluded.failed_sources_json,
                    last_success_iso = excluded.last_success_iso,
                    retry_attempt = excluded.retry_attempt,
                    using_cached_data = excluded.using_cached_data,
                    updated_ts = excluded.updated_ts
                """,
                (
                    1 if health.is_healthy else 0,
                    health.error_message,
                    json.dumps(health.failed_sources, ensure_ascii=False),
                    last_iso,
                    health.retry_attempt,
                    1 if health.using_cached_data else 0,
                    now_ts,
                ),
            )

    # =========================================================================
    # 2. OKUMA İŞLEMLERİ (UYGULAMA / UI YALNIZCA BURADAN OKUR - <1 ms)
    # =========================================================================
    def get_latest_short_term(self, ticker: str) -> tuple[Optional[ShortTermData], float]:
        """Veritabanındaki en güncel tarih/saatli kısa vade verisini döndürür."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json, fetched_ts FROM short_term_snapshots
                WHERE ticker = ? ORDER BY fetched_ts DESC LIMIT 1
                """,
                (ticker,),
            ).fetchone()

        if not row:
            return None, 0.0
        raw: dict[str, Any] = json.loads(row["payload_json"])
        ind_raw = raw.pop("indicators", {})
        data = ShortTermData(**raw, indicators=TechnicalIndicators(**ind_raw))
        return data, float(row["fetched_ts"])

    def get_latest_fundamental(self, ticker: str) -> tuple[Optional[FundamentalData], float]:
        """Veritabanındaki en güncel tarih/saatli uzun vade verisini döndürür."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json, fetched_ts FROM fundamental_snapshots
                WHERE ticker = ? ORDER BY fetched_ts DESC LIMIT 1
                """,
                (ticker,),
            ).fetchone()

        if not row:
            return None, 0.0
        raw: dict[str, Any] = json.loads(row["payload_json"])
        filings_raw = raw.pop("sec_filings", [])
        filings = [SecFiling(**item) for item in filings_raw]
        data = FundamentalData(**raw, sec_filings=filings)
        return data, float(row["fetched_ts"])

    def get_latest_macro(self) -> tuple[Optional[MacroSnapshot], float]:
        """Veritabanındaki en güncel tarih/saatli makroekonomi verisini döndürür."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json, fetched_ts FROM macro_snapshots
                ORDER BY fetched_ts DESC LIMIT 1
                """
            ).fetchone()

        if not row:
            return None, 0.0
        raw: dict[str, Any] = json.loads(row["payload_json"])
        currencies = [CurrencyRate(**c) for c in raw.pop("currencies", [])]
        indicators = [MarketIndicator(**m) for m in raw.pop("indicators", [])]
        snapshot = MacroSnapshot(**raw, currencies=currencies, indicators=indicators)
        return snapshot, float(row["fetched_ts"])

    def get_health(self) -> tuple[StreamHealthStatus, float]:
        """Veritabanındaki en güncel veri akışı sağlık durumunu döndürür."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM stream_health WHERE id = 1"
            ).fetchone()

        if not row:
            return StreamHealthStatus(), 0.0

        last_dt = (
            datetime.fromisoformat(row["last_success_iso"])
            if row["last_success_iso"]
            else None
        )
        health = StreamHealthStatus(
            is_healthy=bool(row["is_healthy"]),
            error_message=row["error_message"],
            failed_sources=json.loads(row["failed_sources_json"]),
            last_success_time=last_dt,
            retry_attempt=int(row["retry_attempt"]),
            using_cached_data=bool(row["using_cached_data"]),
        )
        return health, float(row["updated_ts"])
