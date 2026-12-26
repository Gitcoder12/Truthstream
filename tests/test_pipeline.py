import math

import pytest

from truthstream.evidence import InMemoryEvidenceRetriever
from truthstream.extraction import ClaimExtractor
from truthstream.models import Evidence, EvidenceStance, Source, StreamItem, VerificationStatus
from truthstream.pipeline import VerificationPipeline
from truthstream.scoring import score_evidence


def test_pipeline_contradicts_unsupported_ai_ban_claim() -> None:
    results = VerificationPipeline().verify(StreamItem(text="Country X has banned AI systems."))

    assert len(results) == 1
    assert results[0].status == VerificationStatus.LIKELY_FALSE
    assert results[0].confidence_score == 0
    assert len(results[0].contradicting_evidence) == 2
    assert results[0].claim.entities == ["Country X", "AI"]


def test_pipeline_reports_insufficient_evidence_for_unknown_claim() -> None:
    results = VerificationPipeline().verify(StreamItem(text="The moon has a new public library."))

    assert len(results) == 1
    assert results[0].status == VerificationStatus.INSUFFICIENT_EVIDENCE
    assert results[0].confidence_score == 0.5
    assert results[0].claim.entities == []


def test_common_stopwords_do_not_trigger_false_positive_evidence_match() -> None:
    results = VerificationPipeline().verify(StreamItem(text="Cats are cute."))

    assert len(results) == 1
    assert results[0].status == VerificationStatus.INSUFFICIENT_EVIDENCE
    assert results[0].confidence_score == 0.5
    assert results[0].supporting_evidence == []
    assert results[0].contradicting_evidence == []


def test_empty_evidence_list_does_not_fall_back_to_demo_corpus() -> None:
    pipeline = VerificationPipeline(retriever=InMemoryEvidenceRetriever(evidence=[]))
    results = pipeline.verify(StreamItem(text="Country X has banned AI systems."))

    assert len(results) == 1
    assert results[0].status == VerificationStatus.INSUFFICIENT_EVIDENCE
    assert results[0].contradicting_evidence == []


def test_claim_extractor_preserves_abbreviations_and_punctuation_cues() -> None:
    extractor = ClaimExtractor()
    claims = extractor.extract(
        StreamItem(text="Dr. Smith announced a new audit. Yes, it has.")
    )

    assert [claim.text for claim in claims] == [
        "Dr. Smith announced a new audit.",
        "Yes, it has.",
    ]
    assert "Dr. Smith" in claims[0].entities


def test_models_reject_invalid_ranges_and_booleans() -> None:
    with pytest.raises(ValueError, match="credibility"):
        Source(name="Bad", credibility=True)

    with pytest.raises(ValueError, match="credibility"):
        Source(name="Bad", credibility=math.nan)

    with pytest.raises(ValueError, match="recency_score"):
        Evidence(
            source=Source(name="Ok"),
            title="Title",
            snippet="Snippet",
            stance=EvidenceStance.NEUTRAL,
            recency_score=1.5,
        )

    item = StreamItem(text="Valid claim.", source="   ")
    assert item.source is None


def test_scoring_handles_neutral_zero_weight_and_mixed_evidence() -> None:
    neutral_item = Evidence(
        source=Source(name="Archive", credibility=0.8),
        title="Background note",
        snippet="Context without stance.",
        stance=EvidenceStance.NEUTRAL,
    )
    confidence, status, explanation = score_evidence([neutral_item])
    assert confidence == 0.5
    assert status == VerificationStatus.INSUFFICIENT_EVIDENCE
    assert "1 neutral item(s)" in explanation

    zero_weight_support = Evidence(
        source=Source(name="Unverified", credibility=0.0),
        title="Zero weight",
        snippet="Should not divide by zero.",
        stance=EvidenceStance.SUPPORTS,
    )
    confidence, status, _ = score_evidence([zero_weight_support])
    assert confidence == 0.5
    assert status == VerificationStatus.INSUFFICIENT_EVIDENCE

    mixed = [
        Evidence(
            source=Source(name="Source A", credibility=0.8),
            title="Supports",
            snippet="Supporting detail",
            stance=EvidenceStance.SUPPORTS,
            recency_score=1.0,
        ),
        Evidence(
            source=Source(name="Source B", credibility=0.8),
            title="Contradicts",
            snippet="Contradicting detail",
            stance=EvidenceStance.CONTRADICTS,
            recency_score=1.0,
        ),
    ]
    confidence, status, _ = score_evidence(mixed)
    assert confidence == 0.5
    assert status == VerificationStatus.MIXED
