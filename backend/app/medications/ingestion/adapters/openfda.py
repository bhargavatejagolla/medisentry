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


class OpenFDAAdapter:
    """Targeted US regulatory enrichment adapter for openFDA (/drug/ndc.json & /drug/label.json)."""

    source_name = "openfda"
    license_name = "Public Domain (US FDA openFDA)"
    disclaimer_note = (
        "Do not rely on openFDA to make decisions regarding medical care. "
        "Data is not clinically validated by FDA for automated prescribing."
    )

    def __init__(
        self,
        *,
        search_query: str = 'active_ingredients.name:"metformin"',
        endpoint: str = "ndc",
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self.search_query = search_query
        self.endpoint = endpoint
        self.base_url = (base_url or settings.openfda_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.openfda_api_key
        self.timeout_seconds = timeout_seconds or settings.ingestion_http_timeout_seconds
        self._client = client

    def fetch_records(self, *, limit: int | None = None) -> AdapterFetchResult:
        capped_limit = min(max(limit or 25, 1), 100)
        url = f"{self.base_url}/{self.endpoint}.json"
        params: dict[str, str | int] = {"search": self.search_query, "limit": capped_limit}
        if self.api_key:
            params["api_key"] = self.api_key

        warnings: list[str] = []
        payload: dict[str, Any] = {}
        try:
            if self._client is not None:
                resp = self._client.get(url, params=params, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url, params=params)
            if resp.status_code == 404:
                return AdapterFetchResult(
                    source_name=self.source_name,
                    source_release=None,
                    source_uri=url,
                    license_name=self.license_name,
                    checksum_sha256=None,
                    records=[],
                    warnings=["openFDA returned 404 (no matching records)."],
                )
            resp.raise_for_status()
            payload = resp.json()
        except httpx.HTTPError as exc:
            return AdapterFetchResult(
                source_name=self.source_name,
                source_release=None,
                source_uri=url,
                license_name=self.license_name,
                checksum_sha256=None,
                records=[],
                warnings=[f"openFDA request failed: {exc}"],
            )

        raw_meta = payload.get("meta")
        meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        last_updated = str(meta.get("last_updated")) if meta.get("last_updated") else None
        raw_results = payload.get("results")
        results: list[Any] = raw_results if isinstance(raw_results, list) else []

        records: list[StagedReferenceRecord] = []
        for idx, item in enumerate(results, start=1):
            if not isinstance(item, dict):
                continue
            if self.endpoint == "ndc":
                rec = self._parse_ndc_item(idx, item, last_updated, url)
            else:
                rec = self._parse_label_item(idx, item, last_updated, url)
            if rec is not None:
                records.append(rec)

        checksum = hashlib.sha256(
            json.dumps(results, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return AdapterFetchResult(
            source_name=self.source_name,
            source_release=last_updated,
            source_uri=url,
            license_name=self.license_name,
            checksum_sha256=checksum,
            records=records,
            warnings=warnings,
        )

    def _parse_ndc_item(
        self, idx: int, item: dict[str, Any], release: str | None, url: str
    ) -> StagedReferenceRecord | None:
        ndc = str(item.get("product_ndc") or "").strip()
        brand = str(item.get("brand_name") or item.get("generic_name") or "").strip()
        if not ndc and not brand:
            return None

        ingredients: list[ParsedIngredient] = []
        for ing in item.get("active_ingredients") or []:
            if isinstance(ing, dict) and ing.get("name"):
                name = " ".join(str(ing["name"]).split())
                strength = " ".join(str(ing.get("strength") or "").split()) or None
                ingredients.append(
                    ParsedIngredient(
                        raw_text=f"{name} ({strength})" if strength else name,
                        canonical_name=name,
                        strength_text=strength,
                    )
                )

        claims: list[TerminologyClaim] = []
        if ndc:
            claims.append(
                TerminologyClaim(
                    terminology_system="ndc",
                    terminology_code=ndc,
                    target_scope="product",
                    display=brand or ndc,
                    mapping_method="openfda_ndc",
                )
            )
        raw_openfda = item.get("openfda")
        openfda_meta: dict[str, Any] = raw_openfda if isinstance(raw_openfda, dict) else {}
        for rxcui in openfda_meta.get("rxcui") or []:
            claims.append(
                TerminologyClaim(
                    terminology_system="rxnorm",
                    terminology_code=str(rxcui),
                    target_scope="concept",
                    display=brand or None,
                    mapping_method="openfda_rxcui",
                )
            )
        for unii in openfda_meta.get("unii") or []:
            claims.append(
                TerminologyClaim(
                    terminology_system="unii",
                    terminology_code=str(unii),
                    target_scope="ingredient",
                    mapping_method="openfda_unii",
                )
            )

        routes = item.get("route") or []
        route = str(routes[0]).strip() if isinstance(routes, list) and routes else None
        dosage_form = str(item.get("dosage_form") or "").strip() or None
        labeler = str(item.get("labeler_name") or "").strip() or None

        return StagedReferenceRecord(
            row_number=idx,
            source_name=self.source_name,
            source_record_id=ndc or f"openfda-ndc-{idx}",
            product_name=brand,
            ingredients=tuple(ingredients),
            raw_payload=item,
            manufacturer_name=labeler,
            dosage_form=dosage_form,
            route=route,
            is_brand=str(item.get("marketing_category") or "").upper() != "ANDA",
            source_url=url,
            source_release=release,
            license_name=self.license_name,
            attribution_note=self.disclaimer_note,
            terminology_claims=tuple(claims),
        )

    def _parse_label_item(
        self, idx: int, item: dict[str, Any], release: str | None, url: str
    ) -> StagedReferenceRecord | None:
        raw_openfda = item.get("openfda")
        openfda_meta: dict[str, Any] = raw_openfda if isinstance(raw_openfda, dict) else {}
        set_ids = openfda_meta.get("spl_set_id") or []
        brands = openfda_meta.get("brand_name") or openfda_meta.get("generic_name") or []
        generics = openfda_meta.get("generic_name") or []
        record_id = str(set_ids[0]) if set_ids else str(item.get("id") or f"openfda-label-{idx}")
        product_name = str(brands[0]) if brands else record_id

        ingredients = tuple(
            ParsedIngredient(raw_text=str(g), canonical_name=str(g))
            for g in generics
            if str(g).strip()
        )
        claims: list[TerminologyClaim] = []
        for set_id in set_ids:
            claims.append(
                TerminologyClaim(
                    terminology_system="dailymed_spl_setid",
                    terminology_code=str(set_id),
                    target_scope="product",
                    display=product_name,
                    mapping_method="openfda_label",
                )
            )
        for ndc in openfda_meta.get("product_ndc") or []:
            claims.append(
                TerminologyClaim(
                    terminology_system="ndc",
                    terminology_code=str(ndc),
                    target_scope="product",
                    display=product_name,
                    mapping_method="openfda_label",
                )
            )

        return StagedReferenceRecord(
            row_number=idx,
            source_name=self.source_name,
            source_record_id=record_id,
            product_name=product_name,
            ingredients=ingredients,
            raw_payload=item,
            source_url=url,
            source_release=release,
            license_name=self.license_name,
            attribution_note=self.disclaimer_note,
            terminology_claims=tuple(claims),
        )
