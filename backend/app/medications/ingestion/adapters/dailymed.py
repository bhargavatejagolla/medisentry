from __future__ import annotations

import hashlib
import json
from typing import Any

import httpx

from app.core.config import get_settings

from .base import (
    AdapterFetchResult,
    ParsedIngredient,
    StagedReferenceRecord,
    TerminologyClaim,
)


class DailyMedAdapter:
    """Targeted DailyMed v2 adapter for SPL metadata, SETID provenance, and packaging."""

    source_name = "dailymed"
    license_name = "Public Domain (NLM DailyMed)"
    attribution_note = "Source: NLM DailyMed REST v2 SPL metadata."

    def __init__(
        self,
        *,
        drug_name: str = "metformin",
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self.drug_name = drug_name
        self.base_url = (base_url or settings.dailymed_base_url).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.ingestion_http_timeout_seconds
        self._client = client

    def fetch_records(self, *, limit: int | None = None) -> AdapterFetchResult:
        page_size = min(max(limit or 20, 1), 100)
        url = f"{self.base_url}/spls.json"
        params: dict[str, str | int] = {"drug_name": self.drug_name, "pagesize": page_size}

        try:
            if self._client is not None:
                resp = self._client.get(url, params=params, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url, params=params)
            resp.raise_for_status()
            payload: dict[str, Any] = resp.json()
        except httpx.HTTPError as exc:
            return AdapterFetchResult(
                source_name=self.source_name,
                source_release=None,
                source_uri=url,
                license_name=self.license_name,
                checksum_sha256=None,
                records=[],
                warnings=[f"DailyMed request failed: {exc}"],
            )

        raw_data = payload.get("data")
        data: list[Any] = raw_data if isinstance(raw_data, list) else []
        records: list[StagedReferenceRecord] = []
        for idx, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                continue
            setid = str(item.get("setid") or "").strip()
            title = " ".join(str(item.get("title") or "").split()).strip()
            spl_version = str(item.get("spl_version") or "").strip() or None
            published_date = str(item.get("published_date") or "").strip() or None
            if not setid or not title:
                continue

            claims = (
                TerminologyClaim(
                    terminology_system="dailymed_spl_setid",
                    terminology_code=setid,
                    target_scope="product",
                    display=title[:255],
                    mapping_method="dailymed_spl_v2",
                ),
            )
            records.append(
                StagedReferenceRecord(
                    row_number=idx,
                    source_name=self.source_name,
                    source_record_id=setid,
                    product_name=title[:255],
                    ingredients=(
                        ParsedIngredient(
                            raw_text=self.drug_name,
                            canonical_name=self.drug_name.strip().title(),
                        ),
                    ),
                    raw_payload=item,
                    source_url=f"{self.base_url}/spls/{setid}.json",
                    source_release=f"spl_v{spl_version}" if spl_version else published_date,
                    license_name=self.license_name,
                    attribution_note=self.attribution_note,
                    terminology_claims=claims,
                )
            )

        checksum = hashlib.sha256(
            json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return AdapterFetchResult(
            source_name=self.source_name,
            source_release=None,
            source_uri=url,
            license_name=self.license_name,
            checksum_sha256=checksum,
            records=records,
        )
