"""Evidence provenance assessment for TruthStream outputs.

A confidence score is not proof. Source-backed status requires resolvable source
URLs, retrieval timestamps, and stable evidence identifiers for every cited item.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import urlparse


def is_valid_https_url(url: object) -> bool:
    """Return True when *url* is a whitespace-free HTTPS URL with a valid hostname."""
    if not isinstance(url, str) or not url:
        return False
    if any(ch.isspace() for ch in url):
        return False
    try:
        parsed = urlparse(url)
        _ = parsed.port
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.hostname)


def is_source_backed_evidence(item: dict[str, Any]) -> bool:
    source = item.get("source")
    if not isinstance(source, dict):
        return False
    url = source.get("url")
    evidence_id = item.get("evidence_id")
    retrieved_at = item.get("retrieved_at")
    if not is_valid_https_url(url) or not isinstance(evidence_id, str) or not evidence_id.strip():
        return False
    if not isinstance(retrieved_at, str) or not retrieved_at.strip():
        return False
    if retrieved_at != retrieved_at.strip():
        return False
    try:
        timestamp = datetime.fromisoformat(retrieved_at)
    except ValueError:
        return False
    return timestamp.tzinfo is not None and timestamp.utcoffset() is not None


def provenance_summary(result: dict[str, Any]) -> dict[str, Any]:
    """Classify the provenance completeness of a serialized verification result."""
    groups = (
        "supporting_evidence",
        "contradicting_evidence",
        "neutral_evidence",
    )
    items: list[dict[str, Any]] = []
    for key in groups:
        value = result.get(key, [])
        if isinstance(value, list):
            items.extend(item for item in value if isinstance(item, dict))
    if not items:
        return {
            "status": "no_evidence",
            "evidence_count": 0,
            "source_count": 0,
            "verified_items": 0,
        }
    verified = [item for item in items if is_source_backed_evidence(item)]
    urls = {
        item["source"]["url"]
        for item in verified
        if isinstance(item.get("source"), dict)
    }
    complete = len(verified) == len(items)
    return {
        "status": "source_backed" if complete else "demo_or_incomplete",
        "evidence_count": len(items),
        "source_count": len(urls),
        "verified_items": len(verified),
    }
