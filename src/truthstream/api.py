"""FastAPI application for TruthStream."""

from __future__ import annotations

try:
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse
    from pydantic import BaseModel, ConfigDict, Field, field_validator
except ImportError as exc:  # pragma: no cover - exercised only when optional deps are missing.
    raise RuntimeError(
        "The API requires FastAPI and Pydantic. Install package dependencies with "
        "`pip install -e .`."
    ) from exc

from truthstream.models import StreamItem
from truthstream.pipeline import VerificationPipeline

_WORKBENCH_HTML = """<!doctype html>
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
    main { max-width: 880px; margin: 0 auto; padding: 2rem 1.25rem 3rem; }
    header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 0.75rem;
      margin-bottom: 1rem;
    }
    h1 { margin: 0; font-size: 1.75rem; letter-spacing: -0.02em; }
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
    label { display: block; font-size: 0.85rem; color: var(--muted); margin-bottom: 0.35rem; }
    textarea, input[type="text"] {
      width: 100%;
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.7rem 0.85rem;
      font: inherit;
      margin-bottom: 0.85rem;
    }
    textarea:focus, input[type="text"]:focus {
      outline: 2px solid var(--accent);
      border-color: transparent;
    }
    .row { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: center; }
    button {
      background: var(--accent);
      color: #082f49;
      border: none;
      border-radius: 8px;
      padding: 0.6rem 1.1rem;
      font-weight: 600;
      font-size: 0.95rem;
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
    .error {
      background: rgba(239, 68, 68, 0.14);
      border: 1px solid rgba(239, 68, 68, 0.5);
      color: #fecaca;
      border-radius: 8px;
      padding: 0.75rem 1rem;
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
    .status-likely_true { border-color: var(--green); color: #86efac; }
    .status-likely_false { border-color: var(--red); color: #fca5a5; }
    .status-mixed, .status-insufficient_evidence { border-color: var(--amber); color: #fde68a; }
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
    .ev-meta a { color: var(--accent); }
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
            class="chip"
            data-sample="Country X has banned AI systems."
          >AI Ban (Contradicted)</button>
          <button
            type="button"
            class="chip"
            data-sample="Recent research on multilingual misinformation is rising."
          >Multilingual Research (Supported)</button>
          <button
            type="button"
            class="chip"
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
  </main>

  <script>
    const form = document.getElementById("verify-form");
    const textEl = document.getElementById("claim-text");
    const sourceEl = document.getElementById("claim-source");
    const submitBtn = document.getElementById("submit-btn");
    const errorBox = document.getElementById("error-box");
    const resultsEl = document.getElementById("results");

    document.querySelectorAll(".chip").forEach((btn) => {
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

    function showError(message) {
      errorBox.textContent = message;
      errorBox.style.display = "block";
    }

    function clearError() {
      errorBox.textContent = "";
      errorBox.style.display = "none";
    }

    function createBadge(label, cls) {
      const span = document.createElement("span");
      span.className = "badge " + cls;
      span.textContent = label;
      return span;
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
        if (ev.source.url && ev.source.url.startsWith("https://")) {
          meta.appendChild(document.createTextNode(" · "));
          const link = document.createElement("a");
          link.href = ev.source.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = "source";
          meta.appendChild(link);
        }
        card.appendChild(meta);
        group.appendChild(card);
      });
      return group;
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
        meta.appendChild(createBadge("Status: " + res.status, "status-" + res.status));
        if (res.provenance) {
          const provCounts =
            res.provenance.verified_items + "/" + res.provenance.evidence_count + " sourced";
          meta.appendChild(
            createBadge(
              "Provenance: " + res.provenance.status + " (" + provCounts + ")",
              "prov-" + res.provenance.status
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
        resultsEl.appendChild(card);
      });
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearError();
      const text = textEl.value.trim();
      if (!text) {
        showError("Enter a non-empty claim before verifying.");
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
          const detail = Array.isArray(data.detail)
            ? data.detail.map((d) => d.msg).join("; ")
            : (data.detail || "Request failed with HTTP " + response.status);
          showError(detail);
          return;
        }
        renderResults(data);
      } catch (err) {
        showError("Could not reach /verify: " + (err && err.message ? err.message : String(err)));
      } finally {
        submitBtn.disabled = false;
      }
    });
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


def create_app(verification_pipeline: VerificationPipeline | None = None) -> FastAPI:
    """Create a configured FastAPI application for TruthStream."""

    active_pipeline = verification_pipeline or VerificationPipeline()
    application = FastAPI(
        title="TruthStream API",
        version="0.1.0",
        description=(
            "MVP API for transparent, evidence-centered claim verification. "
            "Default retrieval uses an in-memory demonstration corpus; check "
            "`provenance.status` on every result."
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

    return application


pipeline = VerificationPipeline()
app = create_app(pipeline)
