"""Thread-safe SQLite-backed store for community complaints and verification discussions."""

from __future__ import annotations

import os
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from uuid import uuid4

from truthstream.provenance import is_valid_https_url

COMPLAINTS_DB_ENV_VAR = "TRUTHSTREAM_COMPLAINTS_DB"

CLAIM_TEXT_MIN_LENGTH = 1
CLAIM_TEXT_MAX_LENGTH = 10_000
SUMMARY_MIN_LENGTH = 10
SUMMARY_MAX_LENGTH = 2_000
COMMENT_BODY_MIN_LENGTH = 3
COMMENT_BODY_MAX_LENGTH = 1_500
AUTHOR_MAX_LENGTH = 100
REPORTED_VERDICT_MAX_LENGTH = 100
SOURCE_URL_MAX_LENGTH = 2_048
DEFAULT_AUTHOR = "anonymous"


class ComplaintCategory(StrEnum):
    """Reason category for disputing a claim or verification result."""

    MISLEADING_CONTEXT = "misleading_context"
    FALSE_CLAIM = "false_claim"
    OUTDATED_SOURCE = "outdated_source"
    MISSING_EVIDENCE = "missing_evidence"
    BIAS_OR_FRAMING = "bias_or_framing"
    OTHER = "other"


class ComplaintStatus(StrEnum):
    """Review lifecycle status for a filed complaint."""

    OPEN = "open"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"


class CommentStance(StrEnum):
    """Stance of a community discussion reply on a complaint."""

    SUPPORT = "support"
    CHALLENGE = "challenge"
    CONTEXT = "context"


class ComplaintNotFoundError(LookupError):
    """Raised when a complaint identifier does not exist in the store."""

    def __init__(self, complaint_id: str) -> None:
        super().__init__(f"Complaint '{complaint_id}' not found")
        self.complaint_id = complaint_id


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def validate_text_field(
    field_name: str,
    value: str,
    *,
    min_length: int,
    max_length: int,
) -> str:
    """Strip *value* and validate its non-whitespace length bounds."""

    normalized = value.strip()
    if len(normalized) < min_length:
        raise ValueError(
            f"{field_name} must contain at least {min_length} non-whitespace characters"
        )
    if len(normalized) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters")
    return normalized


def validate_optional_https_url(value: str | None) -> str | None:
    """Validate an optional HTTPS URL using TruthStream's provenance rules."""

    if value is None:
        return None
    if len(value) > SOURCE_URL_MAX_LENGTH or not is_valid_https_url(value):
        raise ValueError("source_url must be a valid https:// URL without whitespace")
    return value


def normalize_author(value: str | None) -> str:
    """Normalize an optional display name, defaulting to ``'anonymous'``."""

    if value is None:
        return DEFAULT_AUTHOR
    normalized = value.strip()
    if not normalized:
        return DEFAULT_AUTHOR
    if len(normalized) > AUTHOR_MAX_LENGTH:
        raise ValueError(f"author must be at most {AUTHOR_MAX_LENGTH} characters")
    return normalized


def normalize_optional_verdict(value: str | None) -> str | None:
    """Normalize an optional reported verdict string."""

    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > REPORTED_VERDICT_MAX_LENGTH:
        raise ValueError(
            f"reported_verdict must be at most {REPORTED_VERDICT_MAX_LENGTH} characters"
        )
    return normalized


@dataclass(slots=True)
class DiscussionComment:
    """A discussion reply attached to a complaint thread."""

    id: str
    complaint_id: str
    stance: CommentStance
    body: str
    source_url: str | None = None
    author: str = DEFAULT_AUTHOR
    created_at: str = field(default_factory=_utc_now_iso)

    def __post_init__(self) -> None:
        self.id = validate_text_field("id", self.id, min_length=1, max_length=128)
        self.complaint_id = validate_text_field(
            "complaint_id", self.complaint_id, min_length=1, max_length=128
        )
        self.stance = CommentStance(self.stance)
        self.body = validate_text_field(
            "body",
            self.body,
            min_length=COMMENT_BODY_MIN_LENGTH,
            max_length=COMMENT_BODY_MAX_LENGTH,
        )
        self.source_url = validate_optional_https_url(self.source_url)
        self.author = normalize_author(self.author)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation."""

        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "stance": self.stance.value,
            "body": self.body,
            "source_url": self.source_url,
            "author": self.author,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class Complaint:
    """A community complaint or dispute raised against a claim or verdict."""

    id: str
    claim_text: str
    category: ComplaintCategory
    summary: str
    reported_verdict: str | None = None
    source_url: str | None = None
    author: str = DEFAULT_AUTHOR
    status: ComplaintStatus = ComplaintStatus.OPEN
    upvotes: int = 0
    created_at: str = field(default_factory=_utc_now_iso)
    comments: list[DiscussionComment] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.id = validate_text_field("id", self.id, min_length=1, max_length=128)
        self.claim_text = validate_text_field(
            "claim_text",
            self.claim_text,
            min_length=CLAIM_TEXT_MIN_LENGTH,
            max_length=CLAIM_TEXT_MAX_LENGTH,
        )
        self.reported_verdict = normalize_optional_verdict(self.reported_verdict)
        self.category = ComplaintCategory(self.category)
        self.summary = validate_text_field(
            "summary",
            self.summary,
            min_length=SUMMARY_MIN_LENGTH,
            max_length=SUMMARY_MAX_LENGTH,
        )
        self.source_url = validate_optional_https_url(self.source_url)
        self.author = normalize_author(self.author)
        self.status = ComplaintStatus(self.status)
        if isinstance(self.upvotes, bool) or not isinstance(self.upvotes, int) or self.upvotes < 0:
            raise ValueError("upvotes must be an integer >= 0")

    def to_summary_dict(self) -> dict[str, object]:
        """Return a JSON-serializable summary representation with comment count."""

        return {
            "id": self.id,
            "claim_text": self.claim_text,
            "reported_verdict": self.reported_verdict,
            "category": self.category.value,
            "summary": self.summary,
            "source_url": self.source_url,
            "author": self.author,
            "status": self.status.value,
            "upvotes": self.upvotes,
            "created_at": self.created_at,
            "comment_count": len(self.comments),
        }

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable full representation including comments."""

        payload = self.to_summary_dict()
        payload["comments"] = [comment.to_dict() for comment in self.comments]
        return payload


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS complaints (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    claim_text TEXT NOT NULL,
    reported_verdict TEXT,
    category TEXT NOT NULL,
    summary TEXT NOT NULL,
    source_url TEXT,
    author TEXT NOT NULL,
    status TEXT NOT NULL,
    upvotes INTEGER NOT NULL DEFAULT 0 CHECK (upvotes >= 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS discussion_comments (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    complaint_id TEXT NOT NULL,
    stance TEXT NOT NULL,
    body TEXT NOT NULL,
    source_url TEXT,
    author TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (complaint_id) REFERENCES complaints (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_complaints_status_category
    ON complaints (status, category);

CREATE INDEX IF NOT EXISTS idx_comments_complaint_id
    ON discussion_comments (complaint_id);
"""


class ComplaintStore:
    """Thread-safe SQLite store for complaints and verification discussion threads.

    Defaults to an isolated in-memory database (``":memory:"``). Pass a file path
    or use :meth:`from_env` with ``TRUTHSTREAM_COMPLAINTS_DB`` for persistence.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        normalized_path = ":memory:" if db_path is None else str(db_path).strip() or ":memory:"
        self._db_path = normalized_path
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.executescript(_SCHEMA_SQL)

    @classmethod
    def from_env(cls) -> ComplaintStore:
        """Create a store configured by ``TRUTHSTREAM_COMPLAINTS_DB`` (default in-memory)."""

        raw_path = os.environ.get(COMPLAINTS_DB_ENV_VAR, "").strip()
        return cls(raw_path or ":memory:")

    @property
    def db_path(self) -> str:
        """Return the configured SQLite database path or ``':memory:'``."""

        return self._db_path

    def close(self) -> None:
        """Close the underlying SQLite connection."""

        with self._lock:
            self._conn.close()

    def __enter__(self) -> ComplaintStore:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def create_complaint(
        self,
        claim_text: str,
        category: ComplaintCategory | str,
        summary: str,
        *,
        reported_verdict: str | None = None,
        source_url: str | None = None,
        author: str | None = None,
    ) -> Complaint:
        """Validate and persist a new complaint."""

        complaint = Complaint(
            id=str(uuid4()),
            claim_text=claim_text,
            reported_verdict=reported_verdict,
            category=ComplaintCategory(category),
            summary=summary,
            source_url=source_url,
            author=normalize_author(author),
            status=ComplaintStatus.OPEN,
            upvotes=0,
            created_at=_utc_now_iso(),
            comments=[],
        )
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO complaints (
                    id, claim_text, reported_verdict, category, summary,
                    source_url, author, status, upvotes, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    complaint.id,
                    complaint.claim_text,
                    complaint.reported_verdict,
                    complaint.category.value,
                    complaint.summary,
                    complaint.source_url,
                    complaint.author,
                    complaint.status.value,
                    complaint.upvotes,
                    complaint.created_at,
                ),
            )
        return complaint

    def list_complaints(
        self,
        *,
        status: ComplaintStatus | str | None = None,
        category: ComplaintCategory | str | None = None,
    ) -> list[Complaint]:
        """Return complaints ordered newest first, optionally filtered by status/category."""

        clauses: list[str] = []
        params: list[str] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(ComplaintStatus(status).value)
        if category is not None:
            clauses.append("category = ?")
            params.append(ComplaintCategory(category).value)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = (
            "SELECT id, claim_text, reported_verdict, category, summary, "
            "source_url, author, status, upvotes, created_at "
            f"FROM complaints {where_sql} ORDER BY seq DESC"
        )

        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
            if not rows:
                return []
            complaint_ids = [str(row["id"]) for row in rows]
            comments_by_complaint = self._fetch_comments_for_ids(complaint_ids)
            return [
                self._row_to_complaint(row, comments_by_complaint.get(str(row["id"]), []))
                for row in rows
            ]

    def get_complaint(self, complaint_id: str) -> Complaint | None:
        """Return a complaint with its full discussion thread, or ``None`` if absent."""

        with self._lock:
            row = self._conn.execute(
                """
                SELECT id, claim_text, reported_verdict, category, summary,
                       source_url, author, status, upvotes, created_at
                FROM complaints
                WHERE id = ?
                """,
                (complaint_id,),
            ).fetchone()
            if row is None:
                return None
            comments = self._fetch_comments_for_ids([complaint_id]).get(complaint_id, [])
            return self._row_to_complaint(row, comments)

    def add_comment(
        self,
        complaint_id: str,
        stance: CommentStance | str,
        body: str,
        *,
        source_url: str | None = None,
        author: str | None = None,
    ) -> DiscussionComment:
        """Append a validated discussion comment to an existing complaint."""

        comment = DiscussionComment(
            id=str(uuid4()),
            complaint_id=complaint_id,
            stance=CommentStance(stance),
            body=body,
            source_url=source_url,
            author=normalize_author(author),
            created_at=_utc_now_iso(),
        )
        with self._lock, self._conn:
            exists = self._conn.execute(
                "SELECT 1 FROM complaints WHERE id = ?",
                (complaint_id,),
            ).fetchone()
            if exists is None:
                raise ComplaintNotFoundError(complaint_id)
            self._conn.execute(
                """
                INSERT INTO discussion_comments (
                    id, complaint_id, stance, body, source_url, author, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    comment.id,
                    comment.complaint_id,
                    comment.stance.value,
                    comment.body,
                    comment.source_url,
                    comment.author,
                    comment.created_at,
                ),
            )
        return comment

    def upvote_complaint(self, complaint_id: str) -> Complaint:
        """Atomically increment a complaint's upvote count and return the updated record."""

        with self._lock, self._conn:
            cursor = self._conn.execute(
                "UPDATE complaints SET upvotes = upvotes + 1 WHERE id = ?",
                (complaint_id,),
            )
            if cursor.rowcount == 0:
                raise ComplaintNotFoundError(complaint_id)
            updated = self.get_complaint(complaint_id)
            if updated is None:  # pragma: no cover - guarded by lock + transaction.
                raise ComplaintNotFoundError(complaint_id)
            return updated

    def update_status(
        self,
        complaint_id: str,
        status: ComplaintStatus | str,
    ) -> Complaint:
        """Update the review lifecycle status of an existing complaint."""

        target_status = ComplaintStatus(status)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "UPDATE complaints SET status = ? WHERE id = ?",
                (target_status.value, complaint_id),
            )
            if cursor.rowcount == 0:
                raise ComplaintNotFoundError(complaint_id)
            updated = self.get_complaint(complaint_id)
            if updated is None:  # pragma: no cover - guarded by lock + transaction.
                raise ComplaintNotFoundError(complaint_id)
            return updated

    def count_complaints(
        self,
        *,
        status: ComplaintStatus | str | None = None,
        category: ComplaintCategory | str | None = None,
    ) -> int:
        """Return the number of complaints matching optional status/category filters."""

        clauses: list[str] = []
        params: list[str] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(ComplaintStatus(status).value)
        if category is not None:
            clauses.append("category = ?")
            params.append(ComplaintCategory(category).value)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            row = self._conn.execute(
                f"SELECT COUNT(*) AS cnt FROM complaints {where_sql}",
                params,
            ).fetchone()
            return int(row["cnt"]) if row is not None else 0

    def _fetch_comments_for_ids(
        self,
        complaint_ids: list[str],
    ) -> dict[str, list[DiscussionComment]]:
        if not complaint_ids:
            return {}
        placeholders = ", ".join("?" for _ in complaint_ids)
        rows = self._conn.execute(
            f"""
            SELECT id, complaint_id, stance, body, source_url, author, created_at
            FROM discussion_comments
            WHERE complaint_id IN ({placeholders})
            ORDER BY seq ASC
            """,
            complaint_ids,
        ).fetchall()
        grouped: dict[str, list[DiscussionComment]] = {}
        for row in rows:
            comment = DiscussionComment(
                id=str(row["id"]),
                complaint_id=str(row["complaint_id"]),
                stance=CommentStance(str(row["stance"])),
                body=str(row["body"]),
                source_url=None if row["source_url"] is None else str(row["source_url"]),
                author=str(row["author"]),
                created_at=str(row["created_at"]),
            )
            grouped.setdefault(comment.complaint_id, []).append(comment)
        return grouped

    @staticmethod
    def _row_to_complaint(
        row: sqlite3.Row,
        comments: list[DiscussionComment],
    ) -> Complaint:
        return Complaint(
            id=str(row["id"]),
            claim_text=str(row["claim_text"]),
            reported_verdict=(
                None if row["reported_verdict"] is None else str(row["reported_verdict"])
            ),
            category=ComplaintCategory(str(row["category"])),
            summary=str(row["summary"]),
            source_url=None if row["source_url"] is None else str(row["source_url"]),
            author=str(row["author"]),
            status=ComplaintStatus(str(row["status"])),
            upvotes=int(row["upvotes"]),
            created_at=str(row["created_at"]),
            comments=comments,
        )
