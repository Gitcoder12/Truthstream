from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from truthstream.complaints import (
    COMPLAINTS_DB_ENV_VAR,
    CommentStance,
    Complaint,
    ComplaintCategory,
    ComplaintNotFoundError,
    ComplaintStatus,
    ComplaintStore,
)


def test_store_lifecycle_in_memory() -> None:
    with ComplaintStore() as store:
        assert store.db_path == ":memory:"
        assert store.count_complaints() == 0

        first = store.create_complaint(
            claim_text="Country X has banned AI systems.",
            reported_verdict="likely_false",
            category=ComplaintCategory.OUTDATED_SOURCE,
            summary="A 2026 regulatory notice narrowed the policy scope significantly.",
            source_url="https://example.org/notices/2026-ai",
            author="  ",
        )
        assert first.author == "anonymous"
        assert first.status is ComplaintStatus.OPEN
        assert first.upvotes == 0
        assert first.created_at.endswith("Z")
        assert first.comments == []

        second = store.create_complaint(
            claim_text="Recent research on multilingual misinformation is rising.",
            category="missing_evidence",
            summary="Missing non-English peer-reviewed studies from 2025 and 2026.",
            author="analyst_1",
        )

        listed = store.list_complaints()
        assert [item.id for item in listed] == [second.id, first.id]
        assert store.count_complaints() == 2

        comment_1 = store.add_comment(
            first.id,
            CommentStance.CONTEXT,
            "Linking the official PDF summary.",
            source_url="https://example.org/notices/2026-ai.pdf",
            author="editor",
        )
        comment_2 = store.add_comment(
            first.id,
            "challenge",
            "Section 4 still applies only to public-sector procurement.",
            author="   ",
        )
        assert comment_2.author == "anonymous"

        upvoted = store.upvote_complaint(first.id)
        assert upvoted.upvotes == 1

        reviewed = store.update_status(first.id, ComplaintStatus.UNDER_REVIEW)
        assert reviewed.status is ComplaintStatus.UNDER_REVIEW

        fetched = store.get_complaint(first.id)
        assert fetched is not None
        assert fetched.upvotes == 1
        assert fetched.status is ComplaintStatus.UNDER_REVIEW
        assert [c.id for c in fetched.comments] == [comment_1.id, comment_2.id]
        assert [c.stance for c in fetched.comments] == [
            CommentStance.CONTEXT,
            CommentStance.CHALLENGE,
        ]

        assert [c.id for c in store.list_complaints(status="under_review")] == [first.id]
        assert [c.id for c in store.list_complaints(category="missing_evidence")] == [second.id]
        assert store.list_complaints(status="resolved") == []
        assert store.get_complaint("nonexistent-id") is None


def test_store_sqlite_persistence_across_restarts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "nested" / "complaints.sqlite3"
    monkeypatch.setenv(COMPLAINTS_DB_ENV_VAR, str(db_file))

    with ComplaintStore.from_env() as store_a:
        assert store_a.db_path == str(db_file)
        created = store_a.create_complaint(
            claim_text="Solar output doubled in Region Y.",
            reported_verdict="mixed",
            category=ComplaintCategory.MISLEADING_CONTEXT,
            summary="Installed capacity doubled, whereas metered output grew by 42%.",
            source_url="https://grid.example.org/report-2026",
            author="energy_reviewer",
        )
        store_a.upvote_complaint(created.id)
        store_a.upvote_complaint(created.id)
        store_a.update_status(created.id, ComplaintStatus.RESOLVED)
        added_comment = store_a.add_comment(
            created.id,
            CommentStance.SUPPORT,
            "Confirmed against Table 3 in the annual grid operator bulletin.",
            source_url="https://grid.example.org/table-3",
            author="auditor",
        )

    assert db_file.exists()

    with ComplaintStore.from_env() as store_b:
        restored = store_b.get_complaint(created.id)
        assert restored is not None
        assert restored.claim_text == "Solar output doubled in Region Y."
        assert restored.reported_verdict == "mixed"
        assert restored.category is ComplaintCategory.MISLEADING_CONTEXT
        assert restored.status is ComplaintStatus.RESOLVED
        assert restored.upvotes == 2
        assert restored.author == "energy_reviewer"
        assert len(restored.comments) == 1
        assert restored.comments[0].id == added_comment.id
        assert restored.comments[0].stance is CommentStance.SUPPORT
        assert restored.comments[0].source_url == "https://grid.example.org/table-3"


def test_store_thread_safe_concurrent_upvotes() -> None:
    with ComplaintStore() as store:
        created = store.create_complaint(
            claim_text="Concurrent upvote check",
            category=ComplaintCategory.OTHER,
            summary="Testing atomic concurrent upvote increments under thread contention.",
        )

        def worker(_: int) -> None:
            store.upvote_complaint(created.id)

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(worker, range(24)))

        fetched = store.get_complaint(created.id)
        assert fetched is not None
        assert fetched.upvotes == 24


def test_store_not_found_and_domain_validation() -> None:
    with ComplaintStore() as store:
        with pytest.raises(ComplaintNotFoundError):
            store.upvote_complaint("missing")
        with pytest.raises(ComplaintNotFoundError):
            store.update_status("missing", ComplaintStatus.RESOLVED)
        with pytest.raises(ComplaintNotFoundError):
            store.add_comment("missing", CommentStance.SUPPORT, "Valid comment body")

    with pytest.raises(ValueError, match="upvotes"):
        Complaint(
            id="c1",
            claim_text="Claim",
            category=ComplaintCategory.OTHER,
            summary="A valid summary with more than ten characters.",
            upvotes=True,
        )

    with pytest.raises(ValueError, match="upvotes"):
        Complaint(
            id="c2",
            claim_text="Claim",
            category=ComplaintCategory.OTHER,
            summary="A valid summary with more than ten characters.",
            upvotes=-1,
        )


def test_api_complaints_full_workflow() -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from truthstream.api import create_app

    with ComplaintStore() as store:
        client = TestClient(create_app(complaint_store=store))

        # Initially empty
        initial = client.get("/complaints")
        assert initial.status_code == 200
        assert initial.json() == {"complaint_count": 0, "complaints": []}

        # Create two complaints
        create_1 = client.post(
            "/complaints",
            json={
                "claim_text": "Country X has banned AI systems.",
                "reported_verdict": "likely_false",
                "category": "outdated_source",
                "summary": "The cited draft bill was amended last month with narrower scope.",
                "source_url": "https://example.org/amendment-2026",
            },
        )
        assert create_1.status_code == 201
        c1 = create_1.json()
        assert c1["author"] == "anonymous"
        assert c1["status"] == "open"
        assert c1["upvotes"] == 0
        assert c1["comment_count"] == 0
        assert c1["comments"] == []

        create_2 = client.post(
            "/complaints",
            json={
                "claim_text": "The moon has a new public library.",
                "category": "false_claim",
                "summary": "Clearly satirical claim that should be flagged as false.",
                "author": "moderator",
            },
        )
        assert create_2.status_code == 201
        c2 = create_2.json()

        # Add discussion comments to c1
        reply_1 = client.post(
            f"/complaints/{c1['id']}/comments",
            json={
                "stance": "support",
                "body": "Confirmed via the parliamentary record.",
                "source_url": "https://example.org/record/123",
                "author": "reviewer_a",
            },
        )
        assert reply_1.status_code == 201
        assert reply_1.json()["stance"] == "support"

        reply_2 = client.post(
            f"/complaints/{c1['id']}/comments",
            json={
                "stance": "challenge",
                "body": "The amendment is not yet in force.",
            },
        )
        assert reply_2.status_code == 201
        assert reply_2.json()["author"] == "anonymous"

        reply_3 = client.post(
            f"/complaints/{c1['id']}/comments",
            json={
                "stance": "context",
                "body": "Effective date is scheduled for Q3.",
                "author": "policy_desk",
            },
        )
        assert reply_3.status_code == 201

        # Upvote and update status on c1
        upvoted = client.post(f"/complaints/{c1['id']}/upvote")
        assert upvoted.status_code == 200
        assert upvoted.json()["upvotes"] == 1

        patched = client.patch(
            f"/complaints/{c1['id']}/status",
            json={"status": "under_review"},
        )
        assert patched.status_code == 200
        assert patched.json()["status"] == "under_review"

        # GET /complaints lists newest first with comment_count
        listed = client.get("/complaints")
        assert listed.status_code == 200
        list_body = listed.json()
        assert list_body["complaint_count"] == 2
        assert [item["id"] for item in list_body["complaints"]] == [c2["id"], c1["id"]]
        assert list_body["complaints"][1]["comment_count"] == 3

        # Status and category filtering
        by_status = client.get("/complaints", params={"status": "under_review"})
        assert by_status.status_code == 200
        assert by_status.json()["complaint_count"] == 1
        assert by_status.json()["complaints"][0]["id"] == c1["id"]

        by_category = client.get("/complaints", params={"category": "false_claim"})
        assert by_category.status_code == 200
        assert by_category.json()["complaint_count"] == 1
        assert by_category.json()["complaints"][0]["id"] == c2["id"]

        by_both_empty = client.get(
            "/complaints",
            params={"status": "resolved", "category": "false_claim"},
        )
        assert by_both_empty.status_code == 200
        assert by_both_empty.json() == {"complaint_count": 0, "complaints": []}

        # GET /complaints/{id} returns full discussion thread
        detail = client.get(f"/complaints/{c1['id']}")
        assert detail.status_code == 200
        detail_body = detail.json()
        assert detail_body["comment_count"] == 3
        assert [c["stance"] for c in detail_body["comments"]] == [
            "support",
            "challenge",
            "context",
        ]


def test_api_complaints_404_handling() -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from truthstream.api import create_app

    with ComplaintStore() as store:
        client = TestClient(create_app(complaint_store=store))

        assert client.get("/complaints/unknown-id").status_code == 404
        assert client.post("/complaints/unknown-id/upvote").status_code == 404
        assert (
            client.patch(
                "/complaints/unknown-id/status",
                json={"status": "resolved"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/complaints/unknown-id/comments",
                json={"stance": "context", "body": "Checking missing complaint."},
            ).status_code
            == 404
        )


@pytest.mark.parametrize(
    "bad_url",
    [
        "javascript:alert(1)",
        "http://example.org/insecure",
        "https://example.org/with space",
        "https://:80/missing-host",
        "   ",
        "",
    ],
)
def test_api_rejects_invalid_source_urls(bad_url: str) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from truthstream.api import create_app

    with ComplaintStore() as store:
        client = TestClient(create_app(complaint_store=store))

        resp = client.post(
            "/complaints",
            json={
                "claim_text": "Claim with unsafe source URL.",
                "category": "bias_or_framing",
                "summary": "Testing strict HTTPS URL validation on complaint submission.",
                "source_url": bad_url,
            },
        )
        assert resp.status_code == 422

        created = client.post(
            "/complaints",
            json={
                "claim_text": "Valid claim for comment URL test.",
                "category": "other",
                "summary": "Valid complaint summary for testing reply URL validation.",
            },
        )
        assert created.status_code == 201
        complaint_id = created.json()["id"]

        comment_resp = client.post(
            f"/complaints/{complaint_id}/comments",
            json={
                "stance": "context",
                "body": "Trying an invalid URL in a discussion reply.",
                "source_url": bad_url,
            },
        )
        assert comment_resp.status_code == 422


def test_api_length_and_enum_validation() -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from truthstream.api import create_app

    with ComplaintStore() as store:
        client = TestClient(create_app(complaint_store=store))

        # Blank claim
        assert (
            client.post(
                "/complaints",
                json={
                    "claim_text": "   ",
                    "category": "other",
                    "summary": "This summary has more than ten characters.",
                },
            ).status_code
            == 422
        )

        # Too-short summary (raw and whitespace-padded)
        assert (
            client.post(
                "/complaints",
                json={"claim_text": "Claim", "category": "other", "summary": "too short"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/complaints",
                json={"claim_text": "Claim", "category": "other", "summary": "   short   "},
            ).status_code
            == 422
        )

        # Oversized summary (>2000)
        assert (
            client.post(
                "/complaints",
                json={"claim_text": "Claim", "category": "other", "summary": "x" * 2001},
            ).status_code
            == 422
        )

        # Invalid category and query filter
        assert (
            client.post(
                "/complaints",
                json={
                    "claim_text": "Claim",
                    "category": "made_up_category",
                    "summary": "Valid summary exceeding ten characters.",
                },
            ).status_code
            == 422
        )
        assert client.get("/complaints", params={"status": "not_a_status"}).status_code == 422

        created = client.post(
            "/complaints",
            json={
                "claim_text": "Claim for comment length tests",
                "category": "other",
                "summary": "Valid summary exceeding ten characters.",
            },
        ).json()
        cid = created["id"]

        # Comment body too short, whitespace-padded too short, oversized, invalid stance
        assert (
            client.post(
                f"/complaints/{cid}/comments",
                json={"stance": "support", "body": "no"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/complaints/{cid}/comments",
                json={"stance": "support", "body": "  hi  "},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/complaints/{cid}/comments",
                json={"stance": "support", "body": "y" * 1501},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/complaints/{cid}/comments",
                json={"stance": "invalid", "body": "Valid body text"},
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"/complaints/{cid}/status",
                json={"status": "archived"},
            ).status_code
            == 422
        )


def test_workbench_html_is_xss_safe_and_exposes_complaints_ui() -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from truthstream.api import create_app

    xss_payload = '<script>alert("xss")</script><img src=x onerror=alert(1)>'

    with ComplaintStore() as store:
        client = TestClient(create_app(complaint_store=store))

        # Store raw XSS-like strings in complaints & comments; API stores data literally
        created = client.post(
            "/complaints",
            json={
                "claim_text": xss_payload,
                "category": "misleading_context",
                "summary": f"Testing safe handling of {xss_payload}",
                "author": xss_payload,
            },
        )
        assert created.status_code == 201
        cid = created.json()["id"]

        reply = client.post(
            f"/complaints/{cid}/comments",
            json={"stance": "context", "body": xss_payload, "author": xss_payload},
        )
        assert reply.status_code == 201

        page = client.get("/")
        assert page.status_code == 200
        html = page.text

        # Workbench exposes Complaints & Discussion controls
        assert "Community Complaints &amp; Discussion" in html
        assert "Dispute / File Complaint" in html
        assert 'id="complaint-form"' in html
        assert 'id="complaints-list"' in html

        # Never embeds stored user payloads unescaped in server-rendered HTML
        assert xss_payload not in html

        # Never uses unsafe HTML injection sinks in inline workbench script
        for unsafe_sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            assert unsafe_sink not in html
