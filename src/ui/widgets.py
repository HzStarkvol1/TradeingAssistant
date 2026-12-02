"""
Textual Özel Arayüz Bileşenleri (Widgets)
-----------------------------------------
Bu modül uygulamanın yeniden kullanılabilir ve salt okunur arayüz bileşenlerini
içerir:
  1. ClockWidget       : Ekranın sağ üst köşesinde canlı tarih & saat gösterir.
  2. StreamAlertWidget : Veri akışı sağlığını ve kesinti uyarılarını gösterir.
  3. LongTermView      : Uzun vadeli temel analiz verileri + alt kısımda grafikler.
  4. ShortTermView     : Kısa vadeli trade/teknik veriler + alt kısımda grafikler.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from textual.containers import VerticalScroll
from textual.widgets import Static

from src.charts.terminal_charts import (
    format_compact_number,
    render_horizontal_bar_chart,
    render_line_chart,
    render_sparkline,
)
from src.models.market_models import (
    FundamentalData,
    MacroSnapshot,
    ShortTermData,
    StreamHealthStatus,
)


# =============================================================================
# YARDIMCI BİÇİMLENDİRME FONKSİYONLARI
# =============================================================================
def _fmt(value: Optional[float], suffix: str = "", digits: int = 2) -> str:
    if value is None:
        return "-"
    return f"{value:,.{digits}f}{suffix}"


def _fmt_compact(value: Optional[float], currency: str = "") -> str:
    if value is None:
        return "-"
    suffix = f" {currency}" if currency else ""
    return f"{format_compact_number(value)}{suffix}"


# =============================================================================
# 1. CANLI TARİH VE SAAT BİLEŞENİ
# =============================================================================
class ClockWidget(Static):
    """Uygulamanın köşesinde saniye bazlı güncel tarih ve saat gösterir."""

    def on_mount(self) -> None:
        self.update_clock()
        self.set_interval(1.0, self.update_clock)

    def update_clock(self) -> None:
        now = datetime.now().strftime("%d.%m.%Y  %H:%M:%S")
        self.update(f"Tarih/Saat: {now}")


# =============================================================================
# 2. DİKKAT ÇEKİCİ VERİ AKIŞI UYARI BİLEŞENİ
# =============================================================================
class StreamAlertWidget(Static):
    """
    Veri akışı sağlıklıysa yeşil durum rozeti; ağ/zaman aşımı/kaynak hatası
    oluştuğunda kırmızı dikkat çekici uyarı rozeti gösterir.
    """

    def update_health(self, health: StreamHealthStatus) -> None:
        if health.is_healthy:
            self.remove_class("warning")
            self.add_class("healthy")
            last_str = (
                health.last_success_time.strftime("%H:%M:%S")
                if health.last_success_time
                else "--:--:--"
            )
            self.update(f"● CANLI VERİ AKIŞI AKTİF (Son Güncelleme: {last_str})")
        else:
            self.remove_class("healthy")
            self.add_class("warning")
            cache_note = (
                "Son geçerli veriler gösteriliyor"
                if health.using_cached_data
                else "İlk veri bekleniyor"
            )
            self.update(
                f"⚠ VERİ AKIŞINDA AKSAKLIK! {cache_note} | "
                f"Arka planda onarılıyor (Deneme #{health.retry_attempt})"
            )


# =============================================================================
# 3. UZUN VADELİ (TEMEL ANALİZ) SALT OKUNUR GÖRÜNÜM
# =============================================================================
class LongTermView(VerticalScroll):
    """
    Uzun vadeli yatırımcılar için temel analiz, değerleme çarpanları,
    kârlılık, temettü, SEC bildirimleri ve makroekonomi verilerini sunar.
    Grafikler bu sekmenin en alt kısmında ayrı bir bölümde yer alır.
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._data_panel = Static("Uzun vadeli temel analiz verileri yükleniyor...", classes="section-card")
        self._macro_panel = Static("Makroekonomi ve döviz verileri yükleniyor...", classes="section-card")
        self._charts_panel = Static("Grafikler hazırlanıyor...", classes="charts-section")

    def compose(self):
        yield self._data_panel
        yield self._macro_panel
        yield self._charts_panel

    def render_data(
        self,
        fundamental: Optional[FundamentalData],
        macro: Optional[MacroSnapshot],
    ) -> None:
        # 1. Temel Analiz Verileri Bölümü
        if fundamental is None:
            self._data_panel.update(
                "[bold yellow]Uzun Vadeli Temel Analiz Verisi Bekleniyor...[/bold yellow]\n"
                "Veri kaynağına bağlanılıyor."
            )
        else:
            f = fundamental
            cur = f.currency
            lines = [
                f"[bold cyan]═══ UZUN VADELİ TEMEL ANALİZ : {f.display_name} [{f.market}] ═══[/bold cyan]",
                f"Güncel Fiyat: [bold white]{_fmt(f.current_price)} {cur}[/bold white]   |   "
                f"Piyasa Değeri: [bold]{_fmt_compact(f.market_cap, cur)}[/bold]   |   "
                f"Güncelleme: {f.updated_at}",
                "",
                "[bold #58a6ff]1. DEĞERLEME ÇARPANLARI[/bold #58a6ff]",
                f"  • F/K (Trailing P/E) : {_fmt(f.pe_ratio):<12}  • İleri F/K (Fwd P/E): {_fmt(f.forward_pe)}",
                f"  • PD/DD (P/B)        : {_fmt(f.pb_ratio):<12}  • Fiyat/Satış (P/S)  : {_fmt(f.ps_ratio)}",
                f"  • FD/FAVÖK (EV/EBITDA): {_fmt(f.ev_ebitda):<11}  • PEG Oranı          : {_fmt(f.peg_ratio)}",
                "",
                "[bold #58a6ff]2. KÂRLILIK & BORÇLULUK[/bold #58a6ff]",
                f"  • Özsermaye Kârl. (ROE): {_fmt(f.roe, '%'):<10}  • Aktif Kârl. (ROA)  : {_fmt(f.roa, '%')}",
                f"  • Brüt Kâr Marjı       : {_fmt(f.gross_margin, '%'):<10}  • Faaliyet Marjı     : {_fmt(f.operating_margin, '%')}",
                f"  • Net Kâr Marjı        : {_fmt(f.profit_margin, '%'):<10}  • Cari Oran          : {_fmt(f.current_ratio)}",
                f"  • Borç / Özsermaye     : {_fmt(f.debt_to_equity)}",
                "",
                "[bold #58a6ff]3. TEMETTÜ & ANALİST BEKLENTİLERİ[/bold #58a6ff]",
                f"  • Temettü Verimi       : {_fmt(f.dividend_yield, '%'):<10}  • Dağıtma Oranı      : {_fmt(f.payout_ratio, '%')}",
                f"  • 12A Hedef Fiyat Ort. : {_fmt(f.target_mean_price)} {cur:<6}  • Analist Konsensüs  : [bold]{f.recommendation}[/bold]",
                f"  • Kurumsal Sahiplik    : {_fmt(f.institutional_pct, '%')}",
            ]

            if f.sec_filings:
                lines.append("")
                lines.append("[bold #58a6ff]4. RESMİ KURUMSAL BİLDİRİMLER (SEC EDGAR)[/bold #58a6ff]")
                for filing in f.sec_filings[:5]:
                    lines.append(
                        f"  • [{filing.filing_date}] Form {filing.form_type:<5} — {filing.description}"
                    )

            self._data_panel.update("\n".join(lines))

        # 2. Makroekonomi ve Döviz Bölümü
        if macro is not None:
            m_lines = [
                f"[bold cyan]═══ MAKROEKONOMİ & DÖVİZ KURLARI (Güncelleme: {macro.updated_at}) ═══[/bold cyan]",
                "[bold #58a6ff]Döviz Kurları (TCMB XML / Frankfurter):[/bold #58a6ff]",
            ]
            for rate in macro.currencies:
                m_lines.append(
                    f"  • {rate.code:<8}  Alış: {_fmt(rate.buying, '', 4):<10}  "
                    f"Satış: {_fmt(rate.selling, '', 4):<10}  [dim]({rate.source})[/dim]"
                )
            m_lines.append("")
            m_lines.append("[bold #58a6ff]Küresel & Yerel Makro Göstergeler (Yahoo Finance):[/bold #58a6ff]")
            for ind in macro.indicators:
                chg = _fmt(ind.change_pct, "%") if ind.change_pct is not None else "-"
                m_lines.append(f"  • {ind.name:<22} : {_fmt(ind.price):<12}  Değişim: {chg}")
            self._macro_panel.update("\n".join(m_lines))

        # 3. GRAFİKLER BÖLÜMÜ (SEKMENİN EN ALTINDA AYRI PARAGRAF)
        chart_blocks = [
            "[bold #79c0ff]══════════════════════════════════════════════════════════════════════[/bold #79c0ff]",
            "[bold #79c0ff]  UZUN VADELİ GRAFİKLER VE GÖRSEL ANALİZ (ALT BÖLÜM)                 [/bold #79c0ff]",
            "[bold #79c0ff]══════════════════════════════════════════════════════════════════════[/bold #79c0ff]",
            "",
        ]
        if fundamental is not None:
            chart_blocks.append(
                render_horizontal_bar_chart(
                    fundamental.revenue_labels,
                    fundamental.revenue_values,
                    title=f"Yıllık Toplam Ciro ({fundamental.currency})",
                )
            )
            chart_blocks.append("")
            chart_blocks.append(
                render_horizontal_bar_chart(
                    fundamental.revenue_labels,
                    fundamental.net_income_values,
                    title=f"Yıllık Net Kâr ({fundamental.currency})",
                )
            )
            chart_blocks.append("")
            chart_blocks.append(
                render_horizontal_bar_chart(
                    fundamental.dividend_labels,
                    fundamental.dividend_values,
                    title=f"Son Temettü Ödemeleri ({fundamental.currency})",
                    compact=False,
                )
            )
        else:
            chart_blocks.append("  Grafikler için temel analiz verisi bekleniyor...")

        self._charts_panel.update("\n".join(chart_blocks))


# =============================================================================
# 4. KISA VADELİ (TRADE & TEKNİK ANALİZ) SALT OKUNUR GÖRÜNÜM
# =============================================================================
class ShortTermView(VerticalScroll):
    """
    Kısa vadeli yatırımcılar için anlık fiyat, hacim, teknik indikatörler
    (EMA, SMA, RSI, MACD, Bollinger, ATR, VWAP, Destek/Direnç) ve özet sinyal sunar.
    Grafikler bu sekmenin en alt kısmında ayrı bir bölümde yer alır.
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._data_panel = Static("Kısa vadeli trade ve teknik veriler yükleniyor...", classes="section-card")
        self._charts_panel = Static("Grafikler hazırlanıyor...", classes="charts-section")

    def compose(self):
        yield self._data_panel
        yield self._charts_panel

    def render_data(self, short_term: Optional[ShortTermData]) -> None:
        if short_term is None:
            self._data_panel.update(
                "[bold yellow]Kısa Vadeli Trade & Teknik Analiz Verisi Bekleniyor...[/bold yellow]\n"
                "Veri kaynağına bağlanılıyor."
            )
            self._charts_panel.update("  Grafikler için fiyat verisi bekleniyor...")
            return

        s = short_term
        ind = s.indicators
        cur = s.currency
        chg_color = "green" if (s.change_pct or 0) >= 0 else "red"

        lines = [
            f"[bold cyan]═══ KISA VADELİ TRADE & TEKNİK ANALİZ : {s.display_name} [{s.market}] ═══[/bold cyan]",
            f"Son Fiyat: [bold white]{_fmt(s.last_price)} {cur}[/bold white]   |   "
            f"Değişim: [bold {chg_color}]{_fmt(s.change_pct, '%')}[/bold {chg_color}]   |   "
            f"Özet Sinyal: [bold yellow]{ind.summary_signal}[/bold yellow]   |   "
            f"Güncelleme: {s.updated_at}",
            "",
            "[bold #58a6ff]1. GÜN İÇİ FİYAT VE HACİM ÖZETİ[/bold #58a6ff]",
            f"  • Açılış         : {_fmt(s.open_price):<12}  • Önceki Kapanış : {_fmt(s.prev_close)}",
            f"  • Gün İçi Yüksek : {_fmt(s.day_high):<12}  • Gün İçi Düşük  : {_fmt(s.day_low)}",
            f"  • İşlem Hacmi    : {_fmt_compact(s.volume):<12}  • Ort. Hacim     : {_fmt_compact(s.avg_volume)}",
        ]

        if s.pre_market_price is not None or s.post_market_price is not None or s.short_percent_of_float is not None:
            lines.append(
                f"  • Pre-Market     : {_fmt(s.pre_market_price):<12}  "
                f"• After-Hours    : {_fmt(s.post_market_price):<12}  "
                f"• Short Interest : {_fmt(s.short_percent_of_float, '%')}"
            )

        lines.extend([
            "",
            "[bold #58a6ff]2. HAREKETLİ ORTALAMALAR & TREND[/bold #58a6ff]",
            f"  • EMA (9)        : {_fmt(ind.ema_9):<12}  • EMA (21)       : {_fmt(ind.ema_21)}",
            f"  • SMA (50)       : {_fmt(ind.sma_50):<12}  • SMA (200)      : {_fmt(ind.sma_200)}",
            f"  • VWAP           : {_fmt(ind.vwap):<12}  • ATR (14)       : {_fmt(ind.atr_14)}",
            "",
            "[bold #58a6ff]3. MOMENTUM, VOLATİLİTE & DESTEK/DİRENÇ[/bold #58a6ff]",
            f"  • RSI (14)       : {_fmt(ind.rsi_14):<12}  • MACD / Sinyal  : {_fmt(ind.macd)} / {_fmt(ind.macd_signal)}",
            f"  • Bollinger Üst  : {_fmt(ind.bb_upper):<12}  • Bollinger Alt  : {_fmt(ind.bb_lower)}",
            f"  • Destek (20G)   : {_fmt(ind.support_level):<12}  • Direnç (20G)   : {_fmt(ind.resistance_level)}",
        ])

        self._data_panel.update("\n".join(lines))

        # GRAFİKLER BÖLÜMÜ (SEKMENİN EN ALTINDA AYRI PARAGRAF)
        chart_blocks = [
            "[bold #79c0ff]══════════════════════════════════════════════════════════════════════[/bold #79c0ff]",
            "[bold #79c0ff]  KISA VADELİ GRAFİKLER VE GÖRSEL ANALİZ (ALT BÖLÜM)                  [/bold #79c0ff]",
            "[bold #79c0ff]══════════════════════════════════════════════════════════════════════[/bold #79c0ff]",
            "",
            render_line_chart(
                s.close_prices,
                title=f"Fiyat Trendi - Son {len(s.close_prices)} Kapanış ({cur})",
                unit=f" {cur}",
            ),
            "",
            render_line_chart(
                s.rsi_series,
                title="RSI (14) Momentum Grafiği (30: Aşırı Satım | 70: Aşırı Alım)",
                height=6,
            ),
            "",
            render_sparkline(s.volumes, title="Günlük İşlem Hacmi Akışı"),
        ]
        self._charts_panel.update("\n".join(chart_blocks))
