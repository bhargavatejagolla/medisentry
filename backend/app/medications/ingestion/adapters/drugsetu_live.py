from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings

from .base import ExternalLookupItem, LiveLookupResult


class DrugSetuLiveAdapter:
    """Permitted live-only DrugSetu lookup adapter (no bulk PostgreSQL replication)."""

    source_name = "drugsetu_live"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.drugsetu_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.drugsetu_api_key
        self.timeout_seconds = timeout_seconds or settings.ingestion_http_timeout_seconds
        self._client = client

    def search(self, query: str, *, search_type: str = "all", limit: int = 10) -> LiveLookupResult:
        cleaned = query.strip()
        if not cleaned:
            return LiveLookupResult(
                source_name=self.source_name,
                query=query,
                available=False,
                error_message="Search query cannot be empty.",
            )
        if not self.api_key:
            return LiveLookupResult(
                source_name=self.source_name,
                query=cleaned,
                available=False,
                error_message="DRUGSETU_API_KEY is not configured.",
            )

        url = f"{self.base_url}/medicines/search"
        headers = {"X-API-Key": self.api_key}
        params: dict[str, str | int] = {"q": cleaned, "type": search_type, "limit": limit}

        try:
            if self._client is not None:
                resp = self._client.get(url, headers=headers, params=params, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url, headers=headers, params=params)
            if resp.status_code in (401, 403, 429):
                return LiveLookupResult(
                    source_name=self.source_name,
                    query=cleaned,
                    available=False,
                    error_message=f"DrugSetu lookup unavailable (HTTP {resp.status_code}).",
                )
            resp.raise_for_status()
            payload: dict[str, Any] = resp.json()
        except httpx.HTTPError as exc:
            return LiveLookupResult(
                source_name=self.source_name,
                query=cleaned,
                available=False,
                error_message=f"DrugSetu lookup failed: {exc}",
            )

        raw_data = payload.get("data")
        if isinstance(raw_data, list):
            raw_items: list[Any] = raw_data
        else:
            raw_results = payload.get("results")
            raw_items = raw_results if isinstance(raw_results, list) else []

        items: list[ExternalLookupItem] = []
        for entry in raw_items[:limit]:
            if not isinstance(entry, dict):
                continue
            items.append(
                ExternalLookupItem(
                    source_name=self.source_name,
                    source_record_id=str(entry.get("id")) if entry.get("id") is not None else None,
                    brand_name=_str_or_none(entry.get("brand_name") or entry.get("name")),
                    generic_name=_str_or_none(entry.get("generic_name")),
                    salt_composition=_str_or_none(entry.get("salt_composition") or entry.get("composition")),
                    manufacturer_name=_str_or_none(entry.get("manufacturer") or entry.get("manufacturer_name")),
                    pack_size=_str_or_none(entry.get("pack_size")),
                    price_inr=_str_or_none(entry.get("price")),
                    raw_payload=entry,
                )
            )

        return LiveLookupResult(
            source_name=self.source_name,
            query=cleaned,
            available=True,
            items=items,
        )


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
