"""
Yerel Önbellek (Cache) Deposu
-----------------------------
Ağ kesintisi veya kaynak hatası yaşandığında veri kaybını önlemek için
elde edilen en son geçerli verileri hem bellekte hem de diskte (JSON) saklar.
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import threading
from typing import Any, Optional

from src.config.settings import get_cache_dir


class CacheStore:
    """Thread-safe bellek + disk önbellek yöneticisi."""

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self._cache_dir = cache_dir or get_cache_dir()
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory: dict[str, Any] = {}
        self._lock = threading.Lock()

    def _file_path(self, key: str) -> Path:
        safe_name = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in key)
        return self._cache_dir / f"{safe_name}.json"

    def save(self, key: str, value: Any) -> None:
        """Veriyi belleğe kaydeder ve diske atomik olarak yazar."""
        with self._lock:
            self._memory[key] = value
            try:
                payload = asdict(value) if hasattr(value, "__dataclass_fields__") else value
                target = self._file_path(key)
                temp_file = target.with_suffix(".tmp")
                temp_file.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                temp_file.replace(target)
            except Exception:
                # Disk yazma hatası uygulama akışını asla durdurmamalıdır
                pass

    def get_memory(self, key: str) -> Optional[Any]:
        """Bellekteki son geçerli nesneyi döndürür."""
        with self._lock:
            return self._memory.get(key)

    def load_disk_json(self, key: str) -> Optional[dict[str, Any]]:
        """Diskte kayıtlı JSON verisini döndürür (uygulama ilk açılışında faydalıdır)."""
        with self._lock:
            target = self._file_path(key)
            if not target.exists():
                return None
            try:
                return json.loads(target.read_text(encoding="utf-8"))
            except Exception:
                return None
