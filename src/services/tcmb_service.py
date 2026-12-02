"""
TCMB Günlük XML & Frankfurter Döviz Servisi
-------------------------------------------
'veri-kaynakları.md' belgesinde tanımlanan iki ücretsiz döviz kaynağını kullanır:
  1. Birincil kaynak : TCMB Günlük XML (BeautifulSoup ile ayrıştırılır)
  2. Yedek kaynak    : Frankfurter API (TCMB erişilemezse otomatik devreye girer)
"""

from __future__ import annotations

from typing import Optional

from bs4 import BeautifulSoup
import httpx

from src.config.settings import (
    FRANKFURTER_LATEST_URL,
    HTTP_TIMEOUT_SECONDS,
    TCMB_DAILY_XML_URL,
)
from src.models.market_models import CurrencyRate


# =============================================================================
# 1. YARDIMCI DÖNÜŞÜM FONKSİYONU
# =============================================================================
def _parse_float(raw_text: Optional[str]) -> Optional[float]:
    """Metin halindeki sayısal değeri güvenle float'a çevirir."""
    if not raw_text:
        return None
    cleaned = raw_text.strip().replace(",", ".")
    try:
        return round(float(cleaned), 4)
    except ValueError:
        return None


# =============================================================================
# 2. TCMB GÜNLÜK XML AYRIŞTIRICI (BeautifulSoup)
# =============================================================================
def parse_tcmb_xml(xml_text: str) -> list[CurrencyRate]:
    """
    TCMB today.xml içeriğini BeautifulSoup kullanarak ayrıştırır.
    USD/TRY, EUR/TRY ve GBP/TRY alış/satış kurlarını döndürür.
    """
    soup = BeautifulSoup(xml_text, "xml")
    target_codes = {"USD", "EUR", "GBP"}
    rates: list[CurrencyRate] = []

    for currency_tag in soup.find_all("Currency"):
        code = (currency_tag.get("CurrencyCode") or currency_tag.get("Kod") or "").upper()
        if code not in target_codes:
            continue

        buying_tag = currency_tag.find("ForexBuying")
        selling_tag = currency_tag.find("ForexSelling")

        buying = _parse_float(buying_tag.text if buying_tag else None)
        selling = _parse_float(selling_tag.text if selling_tag else None)

        if buying is not None or selling is not None:
            rates.append(
                CurrencyRate(
                    code=f"{code}/TRY",
                    buying=buying,
                    selling=selling,
                    source="TCMB XML",
                )
            )

    return rates


def fetch_tcmb_rates(timeout: float = HTTP_TIMEOUT_SECONDS) -> list[CurrencyRate]:
    """TCMB sunucusundan günlük XML dosyasını indirir ve ayrıştırır."""
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        response = client.get(TCMB_DAILY_XML_URL)
        response.raise_for_status()
        rates = parse_tcmb_xml(response.text)
        if not rates:
            raise ValueError("TCMB XML yanıtında beklenen kur verisi bulunamadı.")
        return rates


# =============================================================================
# 3. FRANKFURTER API YEDEK KAYNAĞI
# =============================================================================
def fetch_frankfurter_rates(timeout: float = HTTP_TIMEOUT_SECONDS) -> list[CurrencyRate]:
    """
    TCMB erişilemez olduğunda Frankfurter API üzerinden USD/TRY, EUR/TRY
    ve GBP/TRY kurlarını hesaplar.
    """
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        response = client.get(FRANKFURTER_LATEST_URL)
        response.raise_for_status()
        data = response.json()

    api_rates = data.get("rates", {})
    usd_try = api_rates.get("TRY")
    usd_eur = api_rates.get("EUR")
    usd_gbp = api_rates.get("GBP")

    result: list[CurrencyRate] = []
    if usd_try:
        usd_val = round(float(usd_try), 4)
        result.append(CurrencyRate("USD/TRY", usd_val, usd_val, "Frankfurter API"))

        if usd_eur:
            eur_try = round(usd_val / float(usd_eur), 4)
            result.append(CurrencyRate("EUR/TRY", eur_try, eur_try, "Frankfurter API"))

        if usd_gbp:
            gbp_try = round(usd_val / float(usd_gbp), 4)
            result.append(CurrencyRate("GBP/TRY", gbp_try, gbp_try, "Frankfurter API"))

    if not result:
        raise ValueError("Frankfurter API yanıtında kur verisi bulunamadı.")
    return result


# =============================================================================
# 4. OTOMATİK YEDEKLEMELİ ANA FONKSİYON
# =============================================================================
def fetch_currency_rates_with_fallback() -> tuple[list[CurrencyRate], Optional[str]]:
    """
    Önce TCMB XML'i dener; hata alırsa otomatik olarak Frankfurter API'ye geçer.
    Dönüş: (kur_listesi, uyarı_mesajı_veya_None)
    """
    try:
        return fetch_tcmb_rates(), None
    except Exception as tcmb_err:
        try:
            rates = fetch_frankfurter_rates()
            return rates, f"TCMB erişilemedi, yedek kaynak (Frankfurter) devrede: {tcmb_err}"
        except Exception as fallback_err:
            raise RuntimeError(
                f"Döviz kaynaklarına erişilemedi (TCMB: {tcmb_err} | Frankfurter: {fallback_err})"
            ) from fallback_err
