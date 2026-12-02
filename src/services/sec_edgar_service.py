"""
SEC EDGAR Resmi Bildirim Servisi
--------------------------------
'veri-kaynakları.md' belgesinde belirtilen resmi ve ücretsiz SEC EDGAR API'sini
kullanarak ABD borsasındaki şirketlerin son 10-K, 10-Q, 8-K ve Form 4
bildirimlerini çeker. API anahtarı gerektirmez, yalnızca User-Agent başlığı yeterlidir.
"""

from __future__ import annotations

import httpx

from src.config.settings import (
    HTTP_TIMEOUT_SECONDS,
    SEC_EDGAR_HEADERS,
    SEC_EDGAR_SUBMISSIONS_URL,
)
from src.models.market_models import SecFiling


def fetch_sec_filings(
    cik: str,
    limit: int = 6,
    timeout: float = HTTP_TIMEOUT_SECONDS,
) -> list[SecFiling]:
    """
    Verilen 10 haneli SEC CIK numarası için son resmi bildirimleri döndürür.
    """
    if not cik:
        return []

    padded_cik = cik.zfill(10)
    url = SEC_EDGAR_SUBMISSIONS_URL.format(cik=padded_cik)

    with httpx.Client(
        headers=SEC_EDGAR_HEADERS,
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        response = client.get(url)
        response.raise_for_status()
        payload = response.json()

    recent = payload.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    descriptions = recent.get("primaryDocDescription", [])

    target_forms = {"10-K", "10-Q", "8-K", "4"}
    filings: list[SecFiling] = []

    for form, filing_date, desc in zip(forms, dates, descriptions):
        if form not in target_forms:
            continue
        label = desc.strip() if isinstance(desc, str) and desc.strip() else f"SEC {form} Bildirimi"
        filings.append(
            SecFiling(
                form_type=form,
                filing_date=filing_date,
                description=label[:60],
            )
        )
        if len(filings) >= limit:
            break

    return filings
