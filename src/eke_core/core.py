"""Provider-independent synchronous API. A caller supplies one project adapter per engine."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol
from collections import OrderedDict
from copy import deepcopy
from secrets import token_hex
from threading import RLock
import re
import sqlite3


@dataclass(frozen=True)
class SearchFilters:
    title_contains: str = ""
    kind: str = ""
    device_model: str = ""
    firmware_version: str = ""
    document_version: str = ""
    software_version: str = ""
    document_type: str = ""


@dataclass(frozen=True)
class SearchHit:
    record_id: str
    kind: str
    title: str
    location: str
    excerpt: str
    retrieval_method: str
    source_id: int | str | None = None


@dataclass(frozen=True)
class RecordChunk:
    record_id: str
    offset: int
    payload: dict[str, Any] | None = None
    fragment: str | None = None
    next_offset: int | None = None


@dataclass(frozen=True)
class RecordLocation:
    record_id: str
    kind: str
    location: str
    source_id: int | str | None
    document_id: str | None
    document_title: str | None
    page_number: int | None = None
    sheet_name: str | None = None
    row_number: int | None = None
    parent_record_id: str | None = None
    example_record_id: str | None = None
    document_version: str | None = None
    section_path: tuple[str, ...] = ()
    applicability: str = "unknown"


@dataclass(frozen=True)
class EngineStatus:
    backend: str
    models_loaded: tuple[str, ...]
    knowledge_available: bool
    exact_store_available: bool


class ProjectAdapter(Protocol):
    def search(self, query: str, filters: SearchFilters, top_k: int) -> list[SearchHit]: ...
    def read_record(self, record_id: str, offset: int) -> RecordChunk | None: ...
    def describe_record(self, record_id: str) -> RecordLocation | None: ...
    def exact_lookup(self, entity_type: str, fields: Mapping[str, str]) -> dict[str, Any]: ...
    def get_document_metadata(self, document_id: str) -> dict[str, Any] | None: ...
    def get_index_status(self) -> EngineStatus: ...
    def engineering_query(self, query: str, filters: SearchFilters, top_k: int, mode: str) -> dict: ...
    def validate_evidence(self, evidence: Mapping[str, Any], filters: SearchFilters) -> bool: ...
    def expand_context(self, record_id: str, section_id: str | None) -> dict: ...
    def read_section(self, section_id: str) -> dict: ...
    def get_related_records(self, record_id: str) -> list[dict]: ...


class Engine:
    """All file locations, SQL schemas and domain names belong to the adapter."""

    def __init__(self, adapter: ProjectAdapter):
        self.adapter = adapter
        self._receipts = OrderedDict()
        self._receipt_lock = RLock()

    def search_engineering(self, query: str, filters: SearchFilters | None = None, top_k: int = 8,
                           *, mode: str = "lexical", english_query: str | None = None) -> dict:
        if not isinstance(query, str) or len(query) > 2000:
            raise ValueError("Expected a query up to 2000 characters")
        if type(top_k) is not int or not 1 <= top_k <= 100:
            raise ValueError("top_k must be in 1..100")
        if isinstance(filters, Mapping):
            filters = SearchFilters(**filters)
        filters = filters or SearchFilters()
        if not isinstance(filters, SearchFilters) or any(not isinstance(v, str) for v in vars(filters).values()):
            raise ValueError("filters must contain text fields")
        if english_query is not None:
            if (not isinstance(english_query, str) or len(english_query) > 240
                    or not re.fullmatch(r"[A-Za-z0-9 %.,'()\-+/:_<>°±=≤≥µμΩ&?#]*", english_query)
                    or (english_query.strip() and not re.search(r"[A-Za-z]", english_query))
                    or len(re.findall(r"[A-Za-z0-9]+", english_query)) > 64):
                raise ValueError("english_query must be a single English search phrase of up to 240 characters and 64 terms")
            english_query = english_query.strip()
        translated = getattr(self.adapter, "engineering_query_with_english", None) if english_query else None
        if translated:
            result = translated(query.strip(), filters, top_k, mode, english_query=english_query)
        else:
            result = self.adapter.engineering_query(query.strip(), filters, top_k, mode)
        search_id = token_hex(16)
        issued = {}
        for item in result["evidence"]:
            evidence_id = "ev-" + token_hex(12)
            item["evidence_id"] = evidence_id
            issued[evidence_id] = deepcopy(item)
        with self._receipt_lock:
            self._receipts[search_id] = (issued, filters)
            if len(self._receipts) > 64:
                self._receipts.popitem(last=False)
        return dict(result, search_id=search_id, query=query)

    def restore_citation(self, hit: Mapping[str, Any], filters: SearchFilters, search_id: str) -> bool:
        """Recheck a locally persisted receipt before accepting it in a new engine session."""
        if not isinstance(hit, Mapping) or not isinstance(search_id, str) or not re.fullmatch(r"[0-9a-f]{32}", search_id):
            return False
        evidence_id = hit.get("evidence_id")
        if not isinstance(evidence_id, str) or not re.fullmatch(r"ev-[0-9a-f]{24}", evidence_id):
            return False
        try:
            if isinstance(filters, Mapping):
                filters = SearchFilters(**filters)
            if not isinstance(filters, SearchFilters) or not self.adapter.validate_evidence(hit, filters):
                return False
            effective = SearchFilters(**hit["filters"])
            if any(value and getattr(effective, key).casefold() != value.casefold()
                   for key, value in vars(filters).items()):
                return False
        except (KeyError, TypeError, ValueError, OSError, sqlite3.Error, AttributeError):
            return False
        with self._receipt_lock:
            for existing_search, (items, previous_filters) in self._receipts.items():
                if evidence_id in items and (existing_search != search_id or previous_filters != filters
                                             or items[evidence_id] != hit):
                    return False
            if search_id in self._receipts and self._receipts[search_id][1] != filters:
                return False
            issued, _ = self._receipts.setdefault(search_id, ({}, filters))
            issued[evidence_id] = deepcopy(dict(hit))
            if len(self._receipts) > 64:
                self._receipts.popitem(last=False)
            return True

    def verify_citation(self, evidence_id: str, *, search_id: str | None = None,
                        quote: str | None = None, claims: Mapping[str, Any] | None = None) -> dict:
        if not isinstance(evidence_id, str) or (search_id is not None and not isinstance(search_id, str)):
            return {"verified": False, "reason": "invalid_identifier"}
        with self._receipt_lock:
            if search_id is None:
                receipts = self._receipts.values()
            else:
                one = self._receipts.get(search_id)
                receipts = [one] if one is not None else []
            receipt = next(((items[evidence_id], f) for items, f in receipts if evidence_id in items), None)
        if receipt is None:
            return {"verified": False, "reason": "not_issued_by_this_search"}
        item, filters = receipt
        cite_fields = ("record_id", "document_title", "location", "source_hash", "page_number", "sheet_name",
                       "row_number", "section_id", "document_version", "applicability")
        if claims is not None and (not isinstance(claims, Mapping)
                                   or any(k not in cite_fields or item[k] != v for k, v in claims.items())):
            return {"verified": False, "reason": "citation_metadata_mismatch"}
        if quote is not None and (not isinstance(quote, str) or not quote.strip() or quote not in item["excerpt"]):
            return {"verified": False, "reason": "quote_mismatch"}
        try:
            valid = self.adapter.validate_evidence(item, filters)
        except (OSError, sqlite3.Error, ValueError, TimeoutError):
            return {"verified": False, "reason": "source_unavailable"}
        if not valid:
            return {"verified": False, "reason": "source_or_scope_changed"}
        return {"verified": True, "reason": "retrieval_and_excerpt_verified", "evidence_id": evidence_id,
                **{k: item[k] for k in cite_fields}, "verification_scope": "published_record",
                "semantic_support": "requires_review"}

    def build_evidence_bundle(self, search_id: str, evidence_ids: list[str]) -> dict:
        if not isinstance(evidence_ids, (list, tuple)) or len(evidence_ids) > 30:
            raise ValueError("Expected at most 30 issued evidence IDs")
        selected, rejected = [], []
        for key in dict.fromkeys(evidence_ids):
            check = self.verify_citation(key, search_id=search_id)
            with self._receipt_lock:
                receipt = self._receipts.get(search_id)
                if check["verified"] and receipt and key in receipt[0]:
                    selected.append(deepcopy(receipt[0][key]))
                else:
                    rejected.append(key)
        return {"search_id": search_id, "evidence": selected, "rejected": rejected}

    def expand_context(self, record_id: str, *, section_id: str | None = None) -> dict:
        return self.adapter.expand_context(record_id, section_id)

    def read_section(self, section_id: str) -> dict:
        return self.adapter.read_section(section_id)

    def get_related_records(self, record_id: str) -> list[dict]:
        return self.adapter.get_related_records(record_id)

    def get_section_tree(self, document_id: str, *, offset: int = 0, limit: int = 50) -> dict:
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError("Expected nonnegative offset and 1..200 records")
        return self.adapter.get_section_tree(document_id, offset, limit)

    def close(self):
        with self._receipt_lock:
            self._receipts.clear()
        closer = getattr(self.adapter, "close", None)
        if closer:
            closer()

    def search(self, query: str, filters: SearchFilters | None = None, top_k: int = 8) -> list[SearchHit]:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if type(top_k) is not int or not 1 <= top_k <= 100:
            raise ValueError("top_k must be in 1..100")
        return self.adapter.search(query, filters or SearchFilters(), top_k)

    def read_record(self, record_id: str, offset: int = 0) -> RecordChunk | None:
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a nonnegative character offset")
        return self.adapter.read_record(record_id, offset)

    def exact_lookup(self, entity_type: str, fields: Mapping[str, str]) -> dict[str, Any]:
        return self.adapter.exact_lookup(entity_type, fields)

    def describe_record(self, record_id: str) -> RecordLocation | None:
        return self.adapter.describe_record(record_id)

    def get_document_metadata(self, document_id: str) -> dict[str, Any] | None:
        return self.adapter.get_document_metadata(document_id)

    def get_index_status(self) -> EngineStatus:
        return self.adapter.get_index_status()
