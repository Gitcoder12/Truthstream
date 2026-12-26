import pytest

from truthstream.evidence import InMemoryEvidenceRetriever
from truthstream.models import Evidence, EvidenceStance, Source
from truthstream.pipeline import VerificationPipeline

pytest.importorskip("fastapi")


def test_health_endpoint() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_workbench_root_serves_demo_ui() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Demo / Heuristic Mode" in response.text
    assert "/verify" in response.text
    assert "/docs" in response.text


def test_verify_endpoint() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    client = TestClient(app)
    response = client.post("/verify", json={"text": "Country X has banned AI systems."})

    assert response.status_code == 200
    body = response.json()
    assert body[0]["claim"]["text"] == "Country X has banned AI systems."
    assert body[0]["status"] == "likely_false"
    assert body[0]["provenance"] == {
        "status": "demo_or_incomplete",
        "evidence_count": 2,
        "source_count": 0,
        "verified_items": 0,
    }


def test_verify_endpoint_accepts_blank_source_and_returns_no_evidence_provenance() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    response = TestClient(app).post(
        "/verify",
        json={"text": "The moon has a new public library.", "source": "   "},
    )

    assert response.status_code == 200
    body = response.json()
    assert body[0]["status"] == "insufficient_evidence"
    assert body[0]["provenance"]["status"] == "no_evidence"


def test_verify_endpoint_rejects_missing_text() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    response = TestClient(app).post("/verify", json={"source": "test"})

    assert response.status_code == 422


def test_verify_endpoint_rejects_blank_text() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    response = TestClient(app).post("/verify", json={"text": "   "})

    assert response.status_code == 422


def test_verify_endpoint_rejects_oversized_text() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    response = TestClient(app).post("/verify", json={"text": "a" * 10_001})

    assert response.status_code == 422


def test_create_app_supports_injected_source_backed_pipeline() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import create_app

    retriever = InMemoryEvidenceRetriever(
        evidence=[
            Evidence(
                source=Source(
                    name="Official Bulletin",
                    url="https://example.org/bulletins/2026-ai",
                    credibility=0.95,
                ),
                title="AI audit guidance published",
                snippet="Agencies published mandatory audit guidance for AI deployments.",
                stance=EvidenceStance.SUPPORTS,
                recency_score=0.9,
                evidence_id="bulletin-2026-01",
                retrieved_at="2026-12-26T10:00:00Z",
            )
        ]
    )
    custom_app = create_app(VerificationPipeline(retriever=retriever))
    response = TestClient(custom_app).post(
        "/verify",
        json={"text": "Agencies published mandatory audit guidance."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body[0]["status"] == "likely_true"
    assert body[0]["provenance"] == {
        "status": "source_backed",
        "evidence_count": 1,
        "source_count": 1,
        "verified_items": 1,
    }


def test_workbench_root_includes_complaints_and_discussion_controls() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import app

    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert "Community Complaints &amp; Discussion" in response.text
    assert "Dispute / File Complaint" in response.text
    assert "/complaints" in response.text


def test_create_app_supports_injected_complaint_store() -> None:
    from fastapi.testclient import TestClient

    from truthstream.api import create_app
    from truthstream.complaints import ComplaintCategory, ComplaintStore

    with ComplaintStore() as store:
        seeded = store.create_complaint(
            claim_text="Country X has banned AI systems.",
            category=ComplaintCategory.OUTDATED_SOURCE,
            summary="Seeded complaint verifying injected store wiring in create_app.",
        )
        custom_app = create_app(complaint_store=store)
        response = TestClient(custom_app).get("/complaints")

    assert response.status_code == 200
    body = response.json()
    assert body["complaint_count"] == 1
    assert body["complaints"][0]["id"] == seeded.id

