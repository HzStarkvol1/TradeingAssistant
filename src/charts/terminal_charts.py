"""
Terminal Grafik Motoru (ASCII / Unicode)
----------------------------------------
PowerShell, CMD ve tüm işletim sistemi terminallerinde harici bir tarayıcıya
veya GUI penceresine ihtiyaç duymadan temiz, okunması kolay çizgi ve sütun
grafikleri üretir.

Her fonksiyon saf metin (str) döndürür; böylece Textual panellerine doğrudan
salt okunur (read-only) olarak yerleştirilebilir ve kolayca test edilebilir.
"""

from __future__ import annotations

from typing import Sequence


# =============================================================================
# 1. YARDIMCI SAYI BİÇİMLENDİRME
# =============================================================================
def format_compact_number(value: float) -> str:
    """Büyük finansal sayıları okunabilir formata çevirir (örn: 1.25B, 450.2M)."""
    abs_val = abs(value)
    if abs_val >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.2f}T"
    if abs_val >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}B"
    if abs_val >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if abs_val >= 1_000:
        return f"{value / 1_000:.1f}K"
    return f"{value:.2f}"


# =============================================================================
# 2. ÇİZGİ GRAFİĞİ (FİYAT TRENDİ / RSI)
# =============================================================================
def render_line_chart(
    values: Sequence[float],
    title: str,
    width: int = 56,
    height: int = 8,
    unit: str = "",
) -> str:
    """
    Sayısal bir zaman serisi için terminal uyumlu 2 boyutlu çizgi grafiği çizer.
    """
    if not values or len(values) < 2:
        return f"  {title}\n  (Grafik oluşturmak için yeterli veri yok)"

    # Genişliğe göre örnekleme yap
    if len(values) > width:
        step = len(values) / width
        sampled = [values[int(i * step)] for i in range(width)]
    else:
        sampled = list(values)

    min_val = min(sampled)
    max_val = max(sampled)
    span = max_val - min_val if max_val != min_val else 1.0

    # Boş ızgara oluştur
    grid = [[" " for _ in range(len(sampled))] for _ in range(height)]

    for col, val in enumerate(sampled):
        normalized = (val - min_val) / span
        row = height - 1 - int(round(normalized * (height - 1)))
        row = max(0, min(height - 1, row))
        grid[row][col] = "●"
        # Dikey dolgu (okunabilirliği artırır)
        for fill_r in range(row + 1, height):
            if grid[fill_r][col] == " ":
                grid[fill_r][col] = "│"

    lines = [f"  ▸ {title}  (Min: {min_val:.2f}{unit} | Max: {max_val:.2f}{unit} | Son: {sampled[-1]:.2f}{unit})"]

    for r in range(height):
        axis_val = max_val - (span * r / max(height - 1, 1))
        prefix = f"{axis_val:9.2f} ┤ "
        lines.append(prefix + "".join(grid[r]))

    lines.append(" " * 10 + "└" + "─" * len(sampled))
    return "\n".join(lines)


# =============================================================================
# 3. YATAY SÜTUN GRAFİĞİ (CİRO, NET KÂR, TEMETTÜ)
# =============================================================================
def render_horizontal_bar_chart(
    labels: Sequence[str],
    values: Sequence[float],
    title: str,
    max_bar_width: int = 32,
    compact: bool = True,
) -> str:
    """
    Etiketli finansal veriler (Yıllık Ciro, Net Kâr, Temettü vb.) için
    yatay sütun grafiği çizer.
    """
    if not labels or not values or len(labels) != len(values):
        return f"  {title}\n  (Grafik oluşturmak için yeterli veri yok)"

    max_abs = max((abs(v) for v in values), default=1.0)
    if max_abs == 0:
        max_abs = 1.0

    lines = [f"  ▸ {title}"]
    for label, val in zip(labels, values):
        bar_len = int(round((abs(val) / max_abs) * max_bar_width))
        bar_len = max(1, bar_len) if val != 0 else 0
        bar_char = "█" if val >= 0 else "░"
        val_str = format_compact_number(val) if compact else f"{val:.4f}"
        lines.append(f"  {label:<12} │ {bar_char * bar_len:<{max_bar_width}} {val_str}")

    return "\n".join(lines)


# =============================================================================
# 4. KOMPAKT SPARKLINE (HACİM AKIŞI)
# =============================================================================
def render_sparkline(values: Sequence[float], title: str) -> str:
    """Tek satırlık yüksek okunabilirlikli Unicode sparkline grafiği üretir."""
    if not values:
        return f"  {title}: (Veri yok)"

    blocks = "▁▂▃▄▅▆▇█"
    min_val = min(values)
    max_val = max(values)
    span = max_val - min_val if max_val != min_val else 1.0

    chars = []
    for val in values:
        idx = int(round(((val - min_val) / span) * (len(blocks) - 1)))
        idx = max(0, min(len(blocks) - 1, idx))
        chars.append(blocks[idx])

    return (
        f"  ▸ {title}\n"
        f"    {''.join(chars)}  (Son: {format_compact_number(values[-1])})"
    )
