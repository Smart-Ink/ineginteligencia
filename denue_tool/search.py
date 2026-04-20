"""Higher-level DENUE search logic with pagination, filtering, and enrichment."""

from __future__ import annotations

from dataclasses import replace
import math
import re
from typing import Callable

from denue_tool.client import ApiRequestError, DenueClient, EmptyResultError
from denue_tool.models import DenueRecord, SearchOptions
from denue_tool.normalize import deduplicate_records, municipality_matches, normalize_record


class DenueSearchService:
    """Search service that builds reusable workflows on top of the raw client."""

    def __init__(self, client: DenueClient) -> None:
        self.client = client

    def search_by_name(self, options: SearchOptions) -> list[DenueRecord]:
        """Lookup businesses by name or razon social within an entity."""

        return self._paginated_search(self.client.name_search, options)

    def search_by_keyword(self, options: SearchOptions) -> list[DenueRecord]:
        """Lookup establishments by category/keyword within an entity."""

        return self._paginated_search(self.client.entity_search, options)

    def search_nearby(
        self,
        *,
        query: str,
        latitude: float,
        longitude: float,
        radius_m: int,
        entity: str | None = None,
        municipality: str | None = None,
        only_with_phone: bool = False,
        limit: int = 25,
        enrich: bool = False,
        enrich_limit: int | None = None,
    ) -> list[DenueRecord]:
        """Lookup businesses near a coordinate pair."""

        try:
            payload = self.client.proximity_search(query, latitude, longitude, radius_m)
            records = self._finalize_records(
                payload,
                query=query,
                municipality=municipality,
                only_with_phone=only_with_phone,
                limit=limit,
                enrich=enrich,
                enrich_limit=enrich_limit,
            )
        except ApiRequestError:
            records = self._search_nearby_fallback(
                query=query,
                entity=entity,
                latitude=latitude,
                longitude=longitude,
                radius_m=radius_m,
                municipality=municipality,
                only_with_phone=only_with_phone,
                limit=limit,
                enrich=enrich,
                enrich_limit=enrich_limit,
            )
        if not records:
            raise EmptyResultError(
                f"No DENUE results found for query={query!r} near ({latitude}, {longitude})."
            )
        return records

    def detail(self, denue_id: str | int) -> DenueRecord:
        """Return a normalized detail record for a DENUE id."""

        return normalize_record(self.client.detail(denue_id))

    def _paginated_search(
        self,
        fetch_page: Callable[[str, str | None, int, int], list[dict]],
        options: SearchOptions,
    ) -> list[DenueRecord]:
        """Fetch paginated results until filters leave enough normalized rows."""

        page_size = max(1, self.client.settings.default_page_size)
        pos_ini = 1
        records: list[DenueRecord] = []

        while len(records) < options.limit:
            pos_fin = pos_ini + page_size - 1
            raw_page = fetch_page(options.query, options.entity, pos_ini, pos_fin)
            if not raw_page:
                break

            page_records = self._finalize_records(
                raw_page,
                query=options.query,
                municipality=options.municipality,
                only_with_phone=options.only_with_phone,
                limit=options.limit,
                enrich=options.enrich,
                enrich_limit=options.enrich_limit,
                preexisting=records,
            )
            records = deduplicate_records(page_records)
            if len(raw_page) < page_size:
                break
            pos_ini = pos_fin + 1

        if not records:
            entity_name = self.client.entity_name(options.entity) or options.entity
            raise EmptyResultError(
                f"No DENUE results found for query={options.query!r} in entity={entity_name!r}."
            )
        return records[: options.limit]

    def _search_nearby_fallback(
        self,
        *,
        query: str,
        entity: str | None,
        latitude: float,
        longitude: float,
        radius_m: int,
        municipality: str | None,
        only_with_phone: bool,
        limit: int,
        enrich: bool,
        enrich_limit: int | None,
    ) -> list[DenueRecord]:
        """Fallback nearby search using `buscarEntidad` plus client-side distance filtering."""

        page_size = max(1, self.client.settings.default_page_size)
        radius_km = radius_m / 1000
        pos_ini = 1
        records: list[DenueRecord] = []
        max_pages = max(3, math.ceil(limit / page_size) + 2)
        pages_loaded = 0

        while len(records) < limit and pages_loaded < max_pages:
            pos_fin = pos_ini + page_size - 1
            raw_page = self.client.entity_search(query, entity, pos_ini, pos_fin)
            if not raw_page:
                break

            page_records = [normalize_record(record) for record in raw_page]
            if municipality:
                page_records = [record for record in page_records if municipality_matches(record, municipality)]
            page_records = [
                record
                for record in page_records
                if record.latitude is not None
                and record.longitude is not None
                and self._distance_km(latitude, longitude, record.latitude, record.longitude) <= radius_km
            ]
            page_records = self._post_process_records(
                page_records,
                query=query,
                only_with_phone=only_with_phone,
                limit=limit,
                enrich=enrich,
                enrich_limit=enrich_limit,
                preexisting=records,
            )
            records = deduplicate_records(page_records)
            pages_loaded += 1
            if len(raw_page) < page_size:
                break
            pos_ini = pos_fin + 1

        return records[:limit]

    def _finalize_records(
        self,
        raw_records: list[dict],
        *,
        query: str | None,
        municipality: str | None,
        only_with_phone: bool,
        limit: int,
        enrich: bool,
        enrich_limit: int | None,
        preexisting: list[DenueRecord] | None = None,
    ) -> list[DenueRecord]:
        """Normalize, filter, dedupe, optionally enrich, and cap the result list."""

        normalized = [normalize_record(record) for record in raw_records]
        if municipality:
            normalized = [record for record in normalized if municipality_matches(record, municipality)]
        return self._post_process_records(
            normalized,
            query=query,
            only_with_phone=only_with_phone,
            limit=limit,
            enrich=enrich,
            enrich_limit=enrich_limit,
            preexisting=preexisting,
        )

    def _post_process_records(
        self,
        records: list[DenueRecord],
        *,
        query: str | None,
        only_with_phone: bool,
        limit: int,
        enrich: bool,
        enrich_limit: int | None,
        preexisting: list[DenueRecord] | None = None,
    ) -> list[DenueRecord]:
        """Apply shared ranking, enrichment, phone filter, dedupe, and limiting."""

        processed = list(records)
        if query:
            processed = self._rank_records(processed, query)
        if enrich:
            processed = self._enrich_records(processed, enrich_limit)
        if only_with_phone:
            processed = [record for record in processed if record.phone_available]
        combined = (preexisting or []) + processed
        combined = deduplicate_records(combined)
        return combined[:limit]

    def _rank_records(self, records: list[DenueRecord], query: str) -> list[DenueRecord]:
        """Re-rank DENUE text-search results toward stronger name/activity matches."""

        query_terms = [term for term in re.split(r"\s+", query.casefold().strip()) if term]
        if not query_terms:
            return records
        return sorted(
            records,
            key=lambda record: self._record_score(record, query_terms),
            reverse=True,
        )

    def _record_score(self, record: DenueRecord, query_terms: list[str]) -> tuple[int, int, int, int]:
        """Score a record using exact phrase and token matches across key text fields."""

        haystacks = [
            (record.establishment_name or "").casefold(),
            (record.activity or "").casefold(),
            (record.razon_social or "").casefold(),
        ]
        full_query = " ".join(query_terms)
        exact_phrase = sum(1 for text in haystacks if full_query and full_query in text)
        starts_with = sum(1 for text in haystacks if any(text.startswith(term) for term in query_terms))
        token_hits = sum(text.count(term) for text in haystacks for term in query_terms)
        phone_bonus = 1 if record.phone_available else 0
        return (exact_phrase, starts_with, token_hits, phone_bonus)

    def _enrich_records(
        self,
        records: list[DenueRecord],
        enrich_limit: int | None,
    ) -> list[DenueRecord]:
        """Replace top records with `ficha` data when ids are available."""

        if not records:
            return records
        max_to_enrich = enrich_limit if enrich_limit is not None else len(records)
        enriched_records: list[DenueRecord] = []
        for index, record in enumerate(records):
            if index >= max_to_enrich or not record.denue_id:
                enriched_records.append(record)
                continue
            try:
                detail_record = self.detail(record.denue_id)
            except Exception:
                enriched_records.append(record)
                continue
            enriched_records.append(replace(detail_record, raw={**record.raw, **detail_record.raw}))
        return enriched_records

    @staticmethod
    def _distance_km(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
        """Estimate straight-line distance between two coordinates."""

        radius = 6371.0
        phi_a = math.radians(lat_a)
        phi_b = math.radians(lat_b)
        d_phi = math.radians(lat_b - lat_a)
        d_lambda = math.radians(lon_b - lon_a)
        value = (
            math.sin(d_phi / 2) ** 2
            + math.cos(phi_a) * math.cos(phi_b) * math.sin(d_lambda / 2) ** 2
        )
        return 2 * radius * math.asin(math.sqrt(value))
