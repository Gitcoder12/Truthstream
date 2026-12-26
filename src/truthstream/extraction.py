"""Lightweight claim extraction for the MVP.

This module intentionally uses deterministic heuristics so the first version works
without external model keys. It can later be replaced by an NLP model behind the
same interface.
"""

import re

from truthstream.models import Claim, StreamItem

_ABBREVIATIONS = (
    "Dr",
    "Mr",
    "Mrs",
    "Ms",
    "Prof",
    "Sr",
    "Jr",
    "St",
    "vs",
    "etc",
    "Inc",
    "Ltd",
    "Corp",
    "Gov",
    "Sen",
    "Rep",
)
_SENTENCE_RE = re.compile(
    "".join(rf"(?<!\b{abbr}\.)" for abbr in _ABBREVIATIONS) + r"(?<!\b[A-Z]\.)(?<=[.!?])\s+"
)
_ENTITY_RE = re.compile(r"\b[A-Z][A-Za-z0-9&.-]*(?:\s+[A-Z][A-Za-z0-9&.-]*)*\b")
_FACTUAL_CUE_RE = re.compile(
    r"\b(?:is|are|was|were|has|have|will|announced|banned|reported|increased|decreased)\b",
    re.IGNORECASE,
)
_NON_ENTITIES = frozenset(
    {
        "A",
        "All",
        "An",
        "Every",
        "First",
        "He",
        "Here",
        "It",
        "Many",
        "Most",
        "New",
        "No",
        "Recent",
        "Second",
        "She",
        "Some",
        "That",
        "The",
        "There",
        "These",
        "They",
        "This",
        "Those",
        "We",
        "Yes",
    }
)


class ClaimExtractor:
    """Extract concise factual claims from stream items."""

    def extract(self, item: StreamItem) -> list[Claim]:
        sentences = [part.strip() for part in _SENTENCE_RE.split(item.text) if part.strip()]
        claims: list[Claim] = []

        for sentence in sentences:
            if _FACTUAL_CUE_RE.search(sentence):
                claims.append(Claim(text=sentence, entities=self._entities(sentence)))

        if not claims and item.text.strip():
            text = item.text.strip()
            claims.append(Claim(text=text, entities=self._entities(text)))

        return claims

    @staticmethod
    def _entities(text: str) -> list[str]:
        entities: list[str] = []
        for match in _ENTITY_RE.findall(text):
            cleaned = match.rstrip(".")
            if not cleaned or cleaned in _NON_ENTITIES:
                continue
            if cleaned not in entities:
                entities.append(cleaned)
        return entities
