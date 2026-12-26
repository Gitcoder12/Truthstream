"""FastAPI application for TruthStream."""

from __future__ import annotations

try:
    from fastapi import FastAPI, HTTPException
    from fastapi import status as http_status
    from fastapi.responses import HTMLResponse
    from pydantic import BaseModel, ConfigDict, Field, field_validator
except ImportError as exc:  # pragma: no cover - exercised only when optional deps are missing.
    raise RuntimeError(
        "The API requires FastAPI and Pydantic. Install package dependencies with "
        "`pip install -e .`."
    ) from exc

from truthstream.complaints import (
    AUTHOR_MAX_LENGTH,
    CLAIM_TEXT_MAX_LENGTH,
    CLAIM_TEXT_MIN_LENGTH,
    COMMENT_BODY_MAX_LENGTH,
    COMMENT_BODY_MIN_LENGTH,
    REPORTED_VERDICT_MAX_LENGTH,
    SOURCE_URL_MAX_LENGTH,
    SUMMARY_MAX_LENGTH,
    SUMMARY_MIN_LENGTH,
    CommentStance,
    ComplaintCategory,
    ComplaintNotFoundError,
    ComplaintStatus,
    ComplaintStore,
    normalize_author,
    normalize_optional_verdict,
    validate_optional_https_url,
    validate_text_field,
)
from truthstream.models import StreamItem
from truthstream.pipeline import VerificationPipeline

_WORKBENCH_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>TruthStream — Evidence-Centered Claim Verification</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0b1120;
      --panel: #111827;
      --panel-alt: #1f2937;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --green: #22c55e;
      --red: #ef4444;
      --amber: #f59e0b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    main { max-width: 880px; margin: 0 auto; padding: 2rem 1.25rem 3.5rem; }
    header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 0.75rem;
      margin-bottom: 1rem;
    }
    h1 { margin: 0; font-size: 1.75rem; letter-spacing: -0.02em; }
    h2 { margin: 0 0 0.4rem; font-size: 1.25rem; letter-spacing: -0.01em; }
    nav a { color: var(--accent); text-decoration: none; margin-left: 1rem; font-size: 0.9rem; }
    nav a:hover { text-decoration: underline; }
    .banner {
      background: rgba(245, 158, 11, 0.12);
      border: 1px solid rgba(245, 158, 11, 0.45);
      color: #fde68a;
      border-radius: 10px;
      padding: 0.75rem 1rem;
      font-size: 0.9rem;
      margin-bottom: 1.5rem;
    }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.25rem;
      margin-bottom: 1.25rem;
    }
    .section-divider {
      margin-top: 2.25rem;
      padding-top: 1.5rem;
      border-top: 1px solid var(--border);
    }
    label { display: block; font-size: 0.85rem; color: var(--muted); margin-bottom: 0.35rem; }
    textarea, input[type="text"], input[type="url"], select {
      width: 100%;
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.65rem 0.8rem;
      font: inherit;
      margin-bottom: 0.85rem;
    }
    textarea:focus, input[type="text"]:focus, input[type="url"]:focus, select:focus {
      outline: 2px solid var(--accent);
      border-color: transparent;
    }
    .grid-2 {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 0.85rem;
    }
    .row { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: center; }
    .space-between { justify-content: space-between; }
    button {
      background: var(--accent);
      color: #082f49;
      border: none;
      border-radius: 8px;
      padding: 0.6rem 1.1rem;
      font-weight: 600;
      font-size: 0.92rem;
      cursor: pointer;
    }
    button:disabled { opacity: 0.6; cursor: wait; }
    .chip {
      background: var(--panel-alt);
      color: var(--text);
      border: 1px solid var(--border);
      font-weight: 500;
      font-size: 0.82rem;
      padding: 0.4rem 0.75rem;
    }
    .chip:hover { border-color: var(--accent); }
    .chip-active {
      border-color: var(--accent);
      background: rgba(56, 189, 248, 0.16);
      color: #bae6fd;
    }
    .compact-select {
      width: auto;
      margin-bottom: 0;
      padding: 0.35rem 0.6rem;
      font-size: 0.82rem;
    }
    .error {
      background: rgba(239, 68, 68, 0.14);
      border: 1px solid rgba(239, 68, 68, 0.5);
      color: #fecaca;
      border-radius: 8px;
      padding: 0.75rem 1rem;
      margin-bottom: 1rem;
      display: none;
    }
    .notice {
      background: rgba(34, 197, 94, 0.14);
      border: 1px solid rgba(34, 197, 94, 0.45);
      color: #bbf7d0;
      border-radius: 8px;
      padding: 0.7rem 1rem;
      margin-bottom: 1rem;
      display: none;
    }
    .meta { display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0.6rem 0 0.85rem; }
    .badge {
      display: inline-block;
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--panel-alt);
    }
    .status-likely_true, .status-resolved, .stance-support {
      border-color: var(--green);
      color: #86efac;
    }
    .status-likely_false, .stance-challenge {
      border-color: var(--red);
      color: #fca5a5;
    }
    .status-mixed, .status-insufficient_evidence, .status-open, .status-under_review {
      border-color: var(--amber);
      color: #fde68a;
    }
    .stance-context { border-color: var(--accent); color: #bae6fd; }
    .prov-source_backed { border-color: var(--green); color: #86efac; }
    .prov-demo_or_incomplete, .prov-no_evidence { border-color: var(--amber); color: #fde68a; }
    .meter {
      height: 10px;
      background: var(--panel-alt);
      border-radius: 999px;
      overflow: hidden;
      margin: 0.5rem 0 0.75rem;
    }
    .meter-fill { height: 100%; background: var(--accent); transition: width 0.25s ease; }
    .ev-group { margin-top: 1rem; }
    .ev-group h3 {
      font-size: 0.9rem;
      color: var(--muted);
      margin: 0 0 0.5rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }
    .ev-item {
      background: var(--bg);
      border: 1px solid var(--border);
      border-left-width: 4px;
      border-radius: 8px;
      padding: 0.75rem 0.9rem;
      margin-bottom: 0.6rem;
    }
    .ev-supports { border-left-color: var(--green); }
    .ev-contradicts { border-left-color: var(--red); }
    .ev-neutral { border-left-color: var(--accent); }
    .ev-title { font-weight: 600; margin-bottom: 0.25rem; }
    .ev-meta { font-size: 0.8rem; color: var(--muted); margin-top: 0.35rem; }
    .ev-meta a, .source-link { color: var(--accent); }
    .card-actions {
      margin-top: 1rem;
      padding-top: 0.85rem;
      border-top: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      gap: 0.6rem;
      align-items: center;
      justify-content: space-between;
    }
    .complaint-item {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1rem;
      margin-bottom: 0.85rem;
    }
    .complaint-claim { margin: 0; font-size: 1.02rem; }
    .complaint-summary { margin: 0.55rem 0; white-space: pre-wrap; }
    .thread-panel {
      margin-top: 0.85rem;
      padding-top: 0.85rem;
      border-top: 1px solid var(--border);
      display: none;
    }
    .thread-panel.open { display: block; }
    .comment-item {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.7rem 0.85rem;
      margin-bottom: 0.6rem;
    }
    .comment-body { margin: 0.4rem 0 0; white-space: pre-wrap; }
    .reply-form {
      margin-top: 0.85rem;
      padding: 0.85rem;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
    }
    .muted { color: var(--muted); font-size: 0.88rem; }
  </style>
</head>
<body>
  <main>
    <header>
      <div>
        <h1>TruthStream</h1>
        <div class="muted">Evidence-centered claim verification MVP</div>
      </div>
      <nav>
        <a href="#complaints-section">Complaints &amp; Discussion</a>
        <a href="/docs">OpenAPI Docs</a>
        <a href="/health">Health JSON</a>
      </nav>
    </header>

    <div class="banner">
      <strong>Demo / Heuristic Mode:</strong> The default backend uses an in-memory demonstration
      dataset (not live web fact-checking). Every result reports its <code>provenance.status</code>
      explicitly as decision support, not proof of truth.
    </div>

    <section class="card">
      <form id="verify-form">
        <label for="claim-text">Claim or text snippet to verify</label>
        <textarea
          id="claim-text"
          rows="3"
          maxlength="10000"
          placeholder="Enter a factual claim..."
          required
        ></textarea>

        <label for="claim-source">Optional source label</label>
        <input
          id="claim-source"
          type="text"
          maxlength="500"
          placeholder="e.g. demo, newsroom, social"
        />

        <div class="row" style="margin-bottom: 0.85rem;">
          <span class="muted">Try a demo claim:</span>
          <button
            type="button"
            class="chip demo-chip"
            data-sample="Country X has banned AI systems."
          >AI Ban (Contradicted)</button>
          <button
            type="button"
            class="chip demo-chip"
            data-sample="Recent research on multilingual misinformation is rising."
          >Multilingual Research (Supported)</button>
          <button
            type="button"
            class="chip demo-chip"
            data-sample="The moon has a new public library."
          >Unknown Claim (Insufficient)</button>
        </div>

        <div class="row">
          <button id="submit-btn" type="submit">Verify Claim</button>
          <span class="muted">Calls <code>POST /verify</code></span>
        </div>
      </form>
    </section>

    <div id="error-box" class="error" role="alert"></div>
    <section id="results" aria-live="polite"></section>

    <section id="complaints-section" class="section-divider">
      <h2>Community Complaints &amp; Discussion</h2>
      <p class="muted" style="margin-top: 0;">
        Dispute a verification verdict, flag missing or outdated evidence, and discuss claims with
        verifiable <code>https://</code> source links.
      </p>

      <div class="card">
        <form id="complaint-form">
          <label for="complaint-claim">Disputed claim</label>
          <textarea
            id="complaint-claim"
            rows="2"
            maxlength="10000"
            placeholder="Paste a claim or click 'Dispute / File Complaint' on a result above..."
            required
          ></textarea>

          <div class="grid-2">
            <div>
              <label for="complaint-category">Category</label>
              <select id="complaint-category" required>
                <option value="misleading_context">Misleading context</option>
                <option value="false_claim">False claim</option>
                <option value="outdated_source">Outdated source</option>
                <option value="missing_evidence">Missing evidence</option>
                <option value="bias_or_framing">Bias or framing</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label for="complaint-verdict">Reported verdict (optional)</label>
              <input
                id="complaint-verdict"
                type="text"
                maxlength="100"
                placeholder="e.g. likely_false, mixed, insufficient_evidence"
              />
            </div>
          </div>

          <label for="complaint-summary">Explanation (10–2000 characters)</label>
          <textarea
            id="complaint-summary"
            rows="3"
            minlength="10"
            maxlength="2000"
            placeholder="Explain why the claim or verdict needs review and what is missing..."
            required
          ></textarea>

          <div class="grid-2">
            <div>
              <label for="complaint-source-url">Optional HTTPS source URL</label>
              <input
                id="complaint-source-url"
                type="url"
                maxlength="2048"
                placeholder="https://example.org/primary-source"
              />
            </div>
            <div>
              <label for="complaint-author">Optional name</label>
              <input
                id="complaint-author"
                type="text"
                maxlength="100"
                placeholder="anonymous"
              />
            </div>
          </div>

          <div id="complaint-error-box" class="error" role="alert"></div>
          <div id="complaint-success-box" class="notice" role="status"></div>

          <div class="row">
            <button id="complaint-submit-btn" type="submit">Submit Complaint</button>
            <span class="muted">Calls <code>POST /complaints</code></span>
          </div>
        </form>
      </div>

      <div class="card">
        <div class="row space-between" style="margin-bottom: 1rem;">
          <div
            class="row"
            id="complaint-filters"
            role="group"
            aria-label="Filter complaints by status"
          >
            <button type="button" class="chip chip-active filter-btn" data-status="">All</button>
            <button type="button" class="chip filter-btn" data-status="open">Open</button>
            <button
              type="button"
              class="chip filter-btn"
              data-status="under_review"
            >Under Review</button>
            <button type="button" class="chip filter-btn" data-status="resolved">Resolved</button>
          </div>
          <div class="row">
            <span id="complaints-count" class="badge">0 complaints</span>
            <button type="button" id="refresh-complaints-btn" class="chip">Refresh</button>
          </div>
        </div>
        <div id="complaints-list" aria-live="polite"></div>
      </div>
    </section>
  </main>

  <script>
    const form = document.getElementById("verify-form");
    const textEl = document.getElementById("claim-text");
    const sourceEl = document.getElementById("claim-source");
    const submitBtn = document.getElementById("submit-btn");
    const errorBox = document.getElementById("error-box");
    const resultsEl = document.getElementById("results");

    const complaintsSection = document.getElementById("complaints-section");
    const complaintForm = document.getElementById("complaint-form");
    const complaintClaimEl = document.getElementById("complaint-claim");
    const complaintCategoryEl = document.getElementById("complaint-category");
    const complaintVerdictEl = document.getElementById("complaint-verdict");
    const complaintSummaryEl = document.getElementById("complaint-summary");
    const complaintSourceUrlEl = document.getElementById("complaint-source-url");
    const complaintAuthorEl = document.getElementById("complaint-author");
    const complaintSubmitBtn = document.getElementById("complaint-submit-btn");
    const complaintErrorBox = document.getElementById("complaint-error-box");
    const complaintSuccessBox = document.getElementById("complaint-success-box");
    const complaintsListEl = document.getElementById("complaints-list");
    const complaintsCountEl = document.getElementById("complaints-count");
    const refreshComplaintsBtn = document.getElementById("refresh-complaints-btn");

    let activeStatusFilter = "";

    const VERIFY_STATUS_CLASSES = {
      likely_true: "status-likely_true",
      likely_false: "status-likely_false",
      mixed: "status-mixed",
      insufficient_evidence: "status-insufficient_evidence",
    };

    const PROVENANCE_CLASSES = {
      source_backed: "prov-source_backed",
      demo_or_incomplete: "prov-demo_or_incomplete",
      no_evidence: "prov-no_evidence",
    };

    const COMPLAINT_STATUS_CLASSES = {
      open: "status-open",
      under_review: "status-under_review",
      resolved: "status-resolved",
    };

    const COMPLAINT_STATUS_LABELS = {
      open: "Open",
      under_review: "Under review",
      resolved: "Resolved",
    };

    const CATEGORY_LABELS = {
      misleading_context: "Misleading context",
      false_claim: "False claim",
      outdated_source: "Outdated source",
      missing_evidence: "Missing evidence",
      bias_or_framing: "Bias or framing",
      other: "Other",
    };

    const STANCE_CLASSES = {
      support: "stance-support",
      challenge: "stance-challenge",
      context: "stance-context",
    };

    const STANCE_LABELS = {
      support: "Support",
      challenge: "Challenge",
      context: "Context",
    };

    document.querySelectorAll(".demo-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        textEl.value = btn.dataset.sample || "";
        form.requestSubmit();
      });
    });

    textEl.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        form.requestSubmit();
      }
    });

    function showBox(box, message) {
      box.textContent = message;
      box.style.display = "block";
    }

    function clearBox(box) {
      box.textContent = "";
      box.style.display = "none";
    }

    function formatErrorDetail(data, statusCode) {
      if (data && Array.isArray(data.detail)) {
        return data.detail.map((d) => d.msg || String(d)).join("; ");
      }
      if (data && typeof data.detail === "string" && data.detail) {
        return data.detail;
      }
      return "Request failed with HTTP " + statusCode;
    }

    function isSafeHttpsUrl(value) {
      if (typeof value !== "string" || !value || /\s/.test(value)) {
        return false;
      }
      try {
        const parsed = new URL(value);
        return parsed.protocol === "https:" && Boolean(parsed.hostname);
      } catch {
        return false;
      }
    }

    function createSafeLink(url, label) {
      if (!isSafeHttpsUrl(url)) return null;
      const link = document.createElement("a");
      link.className = "source-link";
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = label;
      return link;
    }

    function createBadge(label, cls) {
      const span = document.createElement("span");
      span.className = cls ? "badge " + cls : "badge";
      span.textContent = label;
      return span;
    }

    function formatTimestamp(isoString) {
      if (!isoString) return "";
      const date = new Date(isoString);
      if (Number.isNaN(date.getTime())) return String(isoString);
      return date.toLocaleString();
    }

    function renderEvidenceGroup(title, items, stanceClass) {
      if (!items || items.length === 0) return null;
      const group = document.createElement("div");
      group.className = "ev-group";
      const heading = document.createElement("h3");
      heading.textContent = title + " (" + items.length + ")";
      group.appendChild(heading);

      items.forEach((ev) => {
        const card = document.createElement("div");
        card.className = "ev-item " + stanceClass;

        const t = document.createElement("div");
        t.className = "ev-title";
        t.textContent = ev.title;
        card.appendChild(t);

        const s = document.createElement("div");
        s.textContent = ev.snippet;
        card.appendChild(s);

        const meta = document.createElement("div");
        meta.className = "ev-meta";
        const cred = Math.round((ev.source.credibility || 0) * 100);
        const rec = Math.round((ev.recency_score || 0) * 100);
        meta.textContent = ev.source.name + " · credibility " + cred + "% · recency " + rec + "%";
        const sourceLink = createSafeLink(ev.source.url, "source");
        if (sourceLink) {
          meta.appendChild(document.createTextNode(" · "));
          meta.appendChild(sourceLink);
        }
        card.appendChild(meta);
        group.appendChild(card);
      });
      return group;
    }

    function prefillComplaintForm(claimText, verdict) {
      clearBox(complaintErrorBox);
      clearBox(complaintSuccessBox);
      complaintClaimEl.value = claimText || "";
      complaintVerdictEl.value = verdict || "";
      complaintsSection.scrollIntoView({ behavior: "smooth", block: "start" });
      complaintSummaryEl.focus();
    }

    function renderResults(items) {
      resultsEl.replaceChildren();
      items.forEach((res) => {
        const card = document.createElement("article");
        card.className = "card";

        const claimTitle = document.createElement("h2");
        claimTitle.style.margin = "0";
        claimTitle.style.fontSize = "1.15rem";
        claimTitle.textContent = res.claim.text;
        card.appendChild(claimTitle);

        const pct = Math.round((res.confidence_score || 0) * 100);
        const meta = document.createElement("div");
        meta.className = "meta";
        meta.appendChild(createBadge("Confidence: " + pct + "%", ""));
        meta.appendChild(
          createBadge("Status: " + res.status, VERIFY_STATUS_CLASSES[res.status] || "")
        );
        if (res.provenance) {
          const provCounts =
            res.provenance.verified_items + "/" + res.provenance.evidence_count + " sourced";
          meta.appendChild(
            createBadge(
              "Provenance: " + res.provenance.status + " (" + provCounts + ")",
              PROVENANCE_CLASSES[res.provenance.status] || ""
            )
          );
        }
        card.appendChild(meta);

        const meter = document.createElement("div");
        meter.className = "meter";
        const fill = document.createElement("div");
        fill.className = "meter-fill";
        fill.style.width = pct + "%";
        meter.appendChild(fill);
        card.appendChild(meter);

        const explanation = document.createElement("p");
        explanation.textContent = res.explanation;
        card.appendChild(explanation);

        if (res.claim.entities && res.claim.entities.length > 0) {
          const entities = document.createElement("div");
          entities.className = "muted";
          entities.textContent = "Extracted entities: " + res.claim.entities.join(", ");
          card.appendChild(entities);
        }

        const groups = [
          renderEvidenceGroup("Supporting Evidence", res.supporting_evidence, "ev-supports"),
          renderEvidenceGroup(
            "Contradicting Evidence",
            res.contradicting_evidence,
            "ev-contradicts"
          ),
          renderEvidenceGroup("Neutral Evidence", res.neutral_evidence, "ev-neutral"),
        ];
        groups.forEach((g) => { if (g) card.appendChild(g); });

        const actions = document.createElement("div");
        actions.className = "card-actions";
        const hint = document.createElement("span");
        hint.className = "muted";
        hint.textContent = "Spot an issue with this verdict or missing evidence?";
        actions.appendChild(hint);

        const disputeBtn = document.createElement("button");
        disputeBtn.type = "button";
        disputeBtn.className = "chip dispute-btn";
        disputeBtn.textContent = "Dispute / File Complaint";
        disputeBtn.addEventListener("click", () => {
          prefillComplaintForm(res.claim.text, res.status);
        });
        actions.appendChild(disputeBtn);
        card.appendChild(actions);

        resultsEl.appendChild(card);
      });
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearBox(errorBox);
      const text = textEl.value.trim();
      if (!text) {
        showBox(errorBox, "Enter a non-empty claim before verifying.");
        return;
      }
      submitBtn.disabled = true;
      try {
        const payload = { text };
        const src = sourceEl.value.trim();
        if (src) payload.source = src;
        const response = await fetch("/verify", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
          showBox(errorBox, formatErrorDetail(data, response.status));
          return;
        }
        renderResults(data);
      } catch (err) {
        showBox(
          errorBox,
          "Could not reach /verify: " + (err && err.message ? err.message : String(err))
        );
      } finally {
        submitBtn.disabled = false;
      }
    });

    function renderThreadComments(container, comments) {
      container.replaceChildren();
      if (!comments || comments.length === 0) {
        const empty = document.createElement("div");
        empty.className = "muted";
        empty.textContent =
          "No replies yet. Add supporting evidence, a challenge, or context below.";
        container.appendChild(empty);
        return;
      }
      comments.forEach((comment) => {
        const item = document.createElement("div");
        item.className = "comment-item";

        const meta = document.createElement("div");
        meta.className = "row";
        meta.appendChild(
          createBadge(
            STANCE_LABELS[comment.stance] || comment.stance,
            STANCE_CLASSES[comment.stance] || ""
          )
        );
        const byline = document.createElement("span");
        byline.className = "muted";
        byline.textContent = comment.author + " · " + formatTimestamp(comment.created_at);
        meta.appendChild(byline);
        const link = createSafeLink(comment.source_url, "source");
        if (link) {
          meta.appendChild(link);
        }
        item.appendChild(meta);

        const body = document.createElement("p");
        body.className = "comment-body";
        body.textContent = comment.body;
        item.appendChild(body);

        container.appendChild(item);
      });
    }

    async function fetchAndRenderThread(complaintId, commentsContainer, toggleBtn, threadErrorBox) {
      clearBox(threadErrorBox);
      commentsContainer.replaceChildren();
      const loading = document.createElement("div");
      loading.className = "muted";
      loading.textContent = "Loading discussion thread...";
      commentsContainer.appendChild(loading);
      try {
        const response = await fetch("/complaints/" + encodeURIComponent(complaintId));
        const data = await response.json();
        if (!response.ok) {
          showBox(threadErrorBox, formatErrorDetail(data, response.status));
          commentsContainer.replaceChildren();
          return;
        }
        const comments = Array.isArray(data.comments) ? data.comments : [];
        toggleBtn.textContent = "Discussion (" + comments.length + ")";
        renderThreadComments(commentsContainer, comments);
      } catch (err) {
        showBox(
          threadErrorBox,
          "Could not load thread: " + (err && err.message ? err.message : String(err))
        );
        commentsContainer.replaceChildren();
      }
    }

    function createComplaintCard(complaint) {
      const card = document.createElement("article");
      card.className = "complaint-item";

      const title = document.createElement("h3");
      title.className = "complaint-claim";
      title.textContent = complaint.claim_text;
      card.appendChild(title);

      const meta = document.createElement("div");
      meta.className = "meta";
      meta.appendChild(
        createBadge(CATEGORY_LABELS[complaint.category] || complaint.category, "")
      );
      const statusBadge = createBadge(
        COMPLAINT_STATUS_LABELS[complaint.status] || complaint.status,
        COMPLAINT_STATUS_CLASSES[complaint.status] || ""
      );
      meta.appendChild(statusBadge);
      if (complaint.reported_verdict) {
        meta.appendChild(createBadge("Verdict: " + complaint.reported_verdict, ""));
      }
      const byline = document.createElement("span");
      byline.className = "muted";
      byline.textContent = "By " + complaint.author + " · " + formatTimestamp(complaint.created_at);
      meta.appendChild(byline);
      card.appendChild(meta);

      const summary = document.createElement("p");
      summary.className = "complaint-summary";
      summary.textContent = complaint.summary;
      card.appendChild(summary);

      const sourceLink = createSafeLink(complaint.source_url, "Supporting HTTPS source");
      if (sourceLink) {
        const sourceRow = document.createElement("div");
        sourceRow.className = "muted";
        sourceRow.style.marginBottom = "0.65rem";
        sourceRow.appendChild(document.createTextNode("Reference: "));
        sourceRow.appendChild(sourceLink);
        card.appendChild(sourceRow);
      }

      const controls = document.createElement("div");
      controls.className = "row space-between";

      const leftControls = document.createElement("div");
      leftControls.className = "row";

      const upvoteBtn = document.createElement("button");
      upvoteBtn.type = "button";
      upvoteBtn.className = "chip";
      upvoteBtn.textContent = "+1 Upvote (" + complaint.upvotes + ")";
      upvoteBtn.addEventListener("click", async () => {
        upvoteBtn.disabled = true;
        try {
          const response = await fetch(
            "/complaints/" + encodeURIComponent(complaint.id) + "/upvote",
            { method: "POST" }
          );
          const data = await response.json();
          if (response.ok) {
            upvoteBtn.textContent = "+1 Upvote (" + data.upvotes + ")";
          }
        } finally {
          upvoteBtn.disabled = false;
        }
      });
      leftControls.appendChild(upvoteBtn);

      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "chip";
      toggleBtn.setAttribute("aria-expanded", "false");
      toggleBtn.textContent = "Discussion (" + complaint.comment_count + ")";
      leftControls.appendChild(toggleBtn);
      controls.appendChild(leftControls);

      const statusSelect = document.createElement("select");
      statusSelect.className = "compact-select";
      statusSelect.setAttribute("aria-label", "Update complaint status");
      ["open", "under_review", "resolved"].forEach((val) => {
        const opt = document.createElement("option");
        opt.value = val;
        opt.textContent = COMPLAINT_STATUS_LABELS[val];
        if (val === complaint.status) opt.selected = true;
        statusSelect.appendChild(opt);
      });
      statusSelect.addEventListener("change", async () => {
        statusSelect.disabled = true;
        try {
          const response = await fetch(
            "/complaints/" + encodeURIComponent(complaint.id) + "/status",
            {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ status: statusSelect.value }),
            }
          );
          if (response.ok) {
            await loadComplaints();
          }
        } finally {
          statusSelect.disabled = false;
        }
      });
      controls.appendChild(statusSelect);
      card.appendChild(controls);

      const threadPanel = document.createElement("div");
      threadPanel.className = "thread-panel";

      const threadErrorBox = document.createElement("div");
      threadErrorBox.className = "error";
      threadErrorBox.setAttribute("role", "alert");
      threadPanel.appendChild(threadErrorBox);

      const commentsContainer = document.createElement("div");
      threadPanel.appendChild(commentsContainer);

      const replyForm = document.createElement("form");
      replyForm.className = "reply-form";

      const replyGrid = document.createElement("div");
      replyGrid.className = "grid-2";

      const stanceWrap = document.createElement("div");
      const stanceLabel = document.createElement("label");
      stanceLabel.textContent = "Reply stance";
      const stanceSelect = document.createElement("select");
      ["support", "challenge", "context"].forEach((val) => {
        const opt = document.createElement("option");
        opt.value = val;
        opt.textContent = STANCE_LABELS[val];
        stanceSelect.appendChild(opt);
      });
      stanceWrap.appendChild(stanceLabel);
      stanceWrap.appendChild(stanceSelect);
      replyGrid.appendChild(stanceWrap);

      const authorWrap = document.createElement("div");
      const authorLabel = document.createElement("label");
      authorLabel.textContent = "Optional name";
      const authorInput = document.createElement("input");
      authorInput.type = "text";
      authorInput.maxLength = 100;
      authorInput.placeholder = "anonymous";
      authorWrap.appendChild(authorLabel);
      authorWrap.appendChild(authorInput);
      replyGrid.appendChild(authorWrap);
      replyForm.appendChild(replyGrid);

      const bodyLabel = document.createElement("label");
      bodyLabel.textContent = "Discussion reply (3–1500 characters)";
      const bodyInput = document.createElement("textarea");
      bodyInput.rows = 2;
      bodyInput.minLength = 3;
      bodyInput.maxLength = 1500;
      bodyInput.required = true;
      bodyInput.placeholder = "Share corroborating evidence, a counter-argument, or context...";
      replyForm.appendChild(bodyLabel);
      replyForm.appendChild(bodyInput);

      const urlLabel = document.createElement("label");
      urlLabel.textContent = "Optional HTTPS source URL";
      const urlInput = document.createElement("input");
      urlInput.type = "url";
      urlInput.maxLength = 2048;
      urlInput.placeholder = "https://example.org/evidence";
      replyForm.appendChild(urlLabel);
      replyForm.appendChild(urlInput);

      const replyBtn = document.createElement("button");
      replyBtn.type = "submit";
      replyBtn.textContent = "Post Reply";
      replyForm.appendChild(replyBtn);

      replyForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        clearBox(threadErrorBox);
        const bodyText = bodyInput.value.trim();
        if (bodyText.length < 3) {
          showBox(threadErrorBox, "Reply must be at least 3 characters.");
          return;
        }
        const payload = { stance: stanceSelect.value, body: bodyText };
        const rawUrl = urlInput.value.trim();
        if (rawUrl) payload.source_url = rawUrl;
        const rawAuthor = authorInput.value.trim();
        if (rawAuthor) payload.author = rawAuthor;

        replyBtn.disabled = true;
        try {
          const response = await fetch(
            "/complaints/" + encodeURIComponent(complaint.id) + "/comments",
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            }
          );
          const data = await response.json();
          if (!response.ok) {
            showBox(threadErrorBox, formatErrorDetail(data, response.status));
            return;
          }
          bodyInput.value = "";
          urlInput.value = "";
          await fetchAndRenderThread(complaint.id, commentsContainer, toggleBtn, threadErrorBox);
        } catch (err) {
          showBox(
            threadErrorBox,
            "Could not post reply: " + (err && err.message ? err.message : String(err))
          );
        } finally {
          replyBtn.disabled = false;
        }
      });

      threadPanel.appendChild(replyForm);
      card.appendChild(threadPanel);

      toggleBtn.addEventListener("click", async () => {
        const willOpen = !threadPanel.classList.contains("open");
        threadPanel.classList.toggle("open", willOpen);
        toggleBtn.setAttribute("aria-expanded", String(willOpen));
        if (willOpen) {
          await fetchAndRenderThread(complaint.id, commentsContainer, toggleBtn, threadErrorBox);
        }
      });

      return card;
    }

    async function loadComplaints() {
      const url = activeStatusFilter
        ? "/complaints?status=" + encodeURIComponent(activeStatusFilter)
        : "/complaints";
      try {
        const response = await fetch(url);
        const data = await response.json();
        if (!response.ok) {
          showBox(complaintErrorBox, formatErrorDetail(data, response.status));
          return;
        }
        const items = Array.isArray(data.complaints) ? data.complaints : [];
        const total =
          typeof data.complaint_count === "number" ? data.complaint_count : items.length;
        complaintsCountEl.textContent = total + (total === 1 ? " complaint" : " complaints");
        complaintsListEl.replaceChildren();
        if (items.length === 0) {
          const empty = document.createElement("div");
          empty.className = "muted";
          empty.textContent =
            "No complaints match this filter yet. File one above to start a discussion.";
          complaintsListEl.appendChild(empty);
          return;
        }
        items.forEach((complaint) => {
          complaintsListEl.appendChild(createComplaintCard(complaint));
        });
      } catch (err) {
        showBox(
          complaintErrorBox,
          "Could not load complaints: " + (err && err.message ? err.message : String(err))
        );
      }
    }

    document.querySelectorAll(".filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeStatusFilter = btn.dataset.status || "";
        document.querySelectorAll(".filter-btn").forEach((other) => {
          other.classList.toggle("chip-active", other === btn);
        });
        loadComplaints();
      });
    });

    refreshComplaintsBtn.addEventListener("click", () => {
      loadComplaints();
    });

    complaintForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearBox(complaintErrorBox);
      clearBox(complaintSuccessBox);

      const claimText = complaintClaimEl.value.trim();
      const summary = complaintSummaryEl.value.trim();
      if (!claimText) {
        showBox(complaintErrorBox, "Enter the disputed claim text.");
        return;
      }
      if (summary.length < 10) {
        showBox(complaintErrorBox, "Explanation must be at least 10 characters.");
        return;
      }

      const payload = {
        claim_text: claimText,
        category: complaintCategoryEl.value,
        summary,
      };
      const verdict = complaintVerdictEl.value.trim();
      if (verdict) payload.reported_verdict = verdict;
      const sourceUrl = complaintSourceUrlEl.value.trim();
      if (sourceUrl) payload.source_url = sourceUrl;
      const author = complaintAuthorEl.value.trim();
      if (author) payload.author = author;

      complaintSubmitBtn.disabled = true;
      try {
        const response = await fetch("/complaints", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
          showBox(complaintErrorBox, formatErrorDetail(data, response.status));
          return;
        }
        complaintForm.reset();
        showBox(complaintSuccessBox, "Complaint submitted and added to the discussion queue.");
        await loadComplaints();
      } catch (err) {
        showBox(
          complaintErrorBox,
          "Could not reach /complaints: " + (err && err.message ? err.message : String(err))
        );
      } finally {
        complaintSubmitBtn.disabled = false;
      }
    });

    loadComplaints();
  </script>
</body>
</html>
"""


class VerifyRequest(BaseModel):
    """Validated request body for the claim-verification endpoint."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"text": "Country X has banned AI systems.", "source": "demo"},
            ]
        }
    )

    text: str = Field(min_length=1, max_length=10_000)
    source: str | None = Field(default=None, max_length=500)

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("text must contain non-whitespace characters")
        return normalized

    @field_validator("source")
    @classmethod
    def normalize_blank_source(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class HealthResponse(BaseModel):
    """Health-check payload."""

    status: str


class SourceResponse(BaseModel):
    """Serialized evidence source metadata."""

    name: str
    url: str | None = None
    credibility: float


class EvidenceResponse(BaseModel):
    """Serialized evidence item."""

    source: SourceResponse
    title: str
    snippet: str
    stance: str
    recency_score: float
    evidence_id: str | None = None
    retrieved_at: str | None = None


class ClaimResponse(BaseModel):
    """Serialized extracted claim."""

    text: str
    entities: list[str]


class ProvenanceResponse(BaseModel):
    """Serialized provenance completeness summary."""

    status: str
    evidence_count: int
    source_count: int
    verified_items: int


class VerificationResultResponse(BaseModel):
    """Serialized verification result for a single extracted claim."""

    claim: ClaimResponse
    confidence_score: float
    status: str
    supporting_evidence: list[EvidenceResponse]
    contradicting_evidence: list[EvidenceResponse]
    neutral_evidence: list[EvidenceResponse]
    explanation: str
    provenance: ProvenanceResponse


class CreateComplaintRequest(BaseModel):
    """Validated request body for filing a complaint or verdict dispute."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "claim_text": "Country X has banned AI systems.",
                    "reported_verdict": "likely_false",
                    "category": "outdated_source",
                    "summary": "A newer regulatory bulletin clarified the scope of the policy.",
                    "source_url": "https://example.org/regulatory-bulletin-2026",
                    "author": "fact_reviewer",
                }
            ]
        }
    )

    claim_text: str = Field(min_length=CLAIM_TEXT_MIN_LENGTH, max_length=CLAIM_TEXT_MAX_LENGTH)
    reported_verdict: str | None = Field(default=None, max_length=REPORTED_VERDICT_MAX_LENGTH)
    category: ComplaintCategory
    summary: str = Field(min_length=SUMMARY_MIN_LENGTH, max_length=SUMMARY_MAX_LENGTH)
    source_url: str | None = Field(default=None, max_length=SOURCE_URL_MAX_LENGTH)
    author: str | None = Field(default=None, max_length=AUTHOR_MAX_LENGTH)

    @field_validator("claim_text")
    @classmethod
    def validate_claim_text(cls, value: str) -> str:
        return validate_text_field(
            "claim_text",
            value,
            min_length=CLAIM_TEXT_MIN_LENGTH,
            max_length=CLAIM_TEXT_MAX_LENGTH,
        )

    @field_validator("reported_verdict")
    @classmethod
    def validate_reported_verdict(cls, value: str | None) -> str | None:
        return normalize_optional_verdict(value)

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, value: str) -> str:
        return validate_text_field(
            "summary",
            value,
            min_length=SUMMARY_MIN_LENGTH,
            max_length=SUMMARY_MAX_LENGTH,
        )

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        return validate_optional_https_url(value)

    @field_validator("author")
    @classmethod
    def validate_author(cls, value: str | None) -> str:
        return normalize_author(value)


class CreateCommentRequest(BaseModel):
    """Validated request body for posting a discussion reply on a complaint."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "stance": "context",
                    "body": "Here is the primary agency notice with the effective dates.",
                    "source_url": "https://example.org/agency-notice",
                    "author": "researcher",
                }
            ]
        }
    )

    stance: CommentStance
    body: str = Field(min_length=COMMENT_BODY_MIN_LENGTH, max_length=COMMENT_BODY_MAX_LENGTH)
    source_url: str | None = Field(default=None, max_length=SOURCE_URL_MAX_LENGTH)
    author: str | None = Field(default=None, max_length=AUTHOR_MAX_LENGTH)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        return validate_text_field(
            "body",
            value,
            min_length=COMMENT_BODY_MIN_LENGTH,
            max_length=COMMENT_BODY_MAX_LENGTH,
        )

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        return validate_optional_https_url(value)

    @field_validator("author")
    @classmethod
    def validate_author(cls, value: str | None) -> str:
        return normalize_author(value)


class UpdateComplaintStatusRequest(BaseModel):
    """Validated request body for updating a complaint's review status."""

    status: ComplaintStatus


class DiscussionCommentResponse(BaseModel):
    """Serialized community discussion reply."""

    id: str
    complaint_id: str
    stance: CommentStance
    body: str
    source_url: str | None = None
    author: str
    created_at: str


class ComplaintSummaryResponse(BaseModel):
    """Serialized complaint summary with discussion comment count."""

    id: str
    claim_text: str
    reported_verdict: str | None = None
    category: ComplaintCategory
    summary: str
    source_url: str | None = None
    author: str
    status: ComplaintStatus
    upvotes: int
    created_at: str
    comment_count: int


class ComplaintResponse(ComplaintSummaryResponse):
    """Serialized complaint with its full discussion thread."""

    comments: list[DiscussionCommentResponse]


class ComplaintListResponse(BaseModel):
    """Serialized filtered complaint listing."""

    complaint_count: int
    complaints: list[ComplaintSummaryResponse]


def create_app(
    verification_pipeline: VerificationPipeline | None = None,
    complaint_store: ComplaintStore | None = None,
) -> FastAPI:
    """Create a configured FastAPI application for TruthStream."""

    active_pipeline = verification_pipeline or VerificationPipeline()
    active_store = complaint_store if complaint_store is not None else ComplaintStore.from_env()
    application = FastAPI(
        title="TruthStream API",
        version="0.1.0",
        description=(
            "MVP API for transparent, evidence-centered claim verification and community "
            "complaints & discussion. Default retrieval uses an in-memory demonstration corpus; "
            "check `provenance.status` on every result."
        ),
    )

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def workbench() -> str:
        """Serve a self-contained browser workbench for local demo verification."""

        return _WORKBENCH_HTML

    @application.get("/health", response_model=HealthResponse)
    def health() -> dict[str, str]:
        """Return service health."""

        return {"status": "ok"}

    @application.post("/verify", response_model=list[VerificationResultResponse])
    def verify(item: VerifyRequest) -> list[dict[str, object]]:
        """Verify claims from an incoming stream item."""

        results = active_pipeline.verify(StreamItem(text=item.text, source=item.source))
        return [result.to_dict() for result in results]

    @application.post(
        "/complaints",
        status_code=http_status.HTTP_201_CREATED,
        response_model=ComplaintResponse,
    )
    def create_complaint(payload: CreateComplaintRequest) -> dict[str, object]:
        """File a new community complaint or verdict dispute."""

        complaint = active_store.create_complaint(
            claim_text=payload.claim_text,
            reported_verdict=payload.reported_verdict,
            category=payload.category,
            summary=payload.summary,
            source_url=payload.source_url,
            author=payload.author,
        )
        return complaint.to_dict()

    @application.get("/complaints", response_model=ComplaintListResponse)
    def list_complaints(
        status: ComplaintStatus | None = None,
        category: ComplaintCategory | None = None,
    ) -> dict[str, object]:
        """List filed complaints newest first with optional status and category filters."""

        complaints = active_store.list_complaints(status=status, category=category)
        return {
            "complaint_count": len(complaints),
            "complaints": [complaint.to_summary_dict() for complaint in complaints],
        }

    @application.get("/complaints/{complaint_id}", response_model=ComplaintResponse)
    def get_complaint(complaint_id: str) -> dict[str, object]:
        """Return a complaint and its full verification discussion thread."""

        complaint = active_store.get_complaint(complaint_id)
        if complaint is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail=f"Complaint '{complaint_id}' not found",
            )
        return complaint.to_dict()

    @application.post(
        "/complaints/{complaint_id}/comments",
        status_code=http_status.HTTP_201_CREATED,
        response_model=DiscussionCommentResponse,
    )
    def add_complaint_comment(
        complaint_id: str,
        payload: CreateCommentRequest,
    ) -> dict[str, object]:
        """Add a support, challenge, or context reply to a complaint thread."""

        try:
            comment = active_store.add_comment(
                complaint_id=complaint_id,
                stance=payload.stance,
                body=payload.body,
                source_url=payload.source_url,
                author=payload.author,
            )
        except ComplaintNotFoundError as exc:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        return comment.to_dict()

    @application.post(
        "/complaints/{complaint_id}/upvote",
        response_model=ComplaintResponse,
    )
    def upvote_complaint(complaint_id: str) -> dict[str, object]:
        """Upvote a complaint to prioritize community review."""

        try:
            complaint = active_store.upvote_complaint(complaint_id)
        except ComplaintNotFoundError as exc:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        return complaint.to_dict()

    @application.patch(
        "/complaints/{complaint_id}/status",
        response_model=ComplaintResponse,
    )
    def update_complaint_status(
        complaint_id: str,
        payload: UpdateComplaintStatusRequest,
    ) -> dict[str, object]:
        """Update a complaint's lifecycle review status."""

        try:
            complaint = active_store.update_status(complaint_id, payload.status)
        except ComplaintNotFoundError as exc:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        return complaint.to_dict()

    return application


pipeline = VerificationPipeline()
app = create_app(pipeline)
