"""Research Worker: extracts concise entity queries, fetches full intro extracts, and verifies factual claims."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import re

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, FactualClaim, Production, ResearchSource
from app.providers.factory import get_llm_provider
from app.schemas.llm_outputs import ResearchClaimsOutput

QUERY_STOPWORDS = {
    "why", "how", "what", "when", "where", "who", "did", "does", "the", "a", "an",
    "of", "in", "on", "to", "for", "with", "about", "behind", "truth", "secret",
    "real", "story", "explained", "actually", "really", "really", "were", "was", "is",
}


def extract_search_queries(topic: str) -> list[str]:
    """Derive 1-3 concise Wikipedia/entity search queries from a narrative topic string."""
    cleaned = re.sub(r"[^\w\s'-]", " ", topic or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return []

    queries: list[str] = [cleaned[:120]]
    tokens = [t for t in cleaned.split(" ") if t]
    # Extract capitalized entity spans (e.g., "Operation Northwoods", "MKUltra", "Area 51")
    entity_tokens = [t for t in tokens if (t[0].isupper() or any(c.isdigit() for c in t)) and t.lower() not in QUERY_STOPWORDS]
    if 1 <= len(entity_tokens) <= 5:
        ent_q = " ".join(entity_tokens)
        if ent_q.lower() != cleaned.lower():
            queries.append(ent_q)

    # Extract concise non-stopword keyword query when topic is long
    core_tokens = [t for t in tokens if t.lower() not in QUERY_STOPWORDS and len(t) > 2][:5]
    if core_tokens:
        core_q = " ".join(core_tokens)
        if core_q.lower() not in {q.lower() for q in queries}:
            queries.append(core_q)

    return queries[:3]


class ResearchWorker:
    """Collects primary/authoritative sources (Wikipedia full intro extracts) and verifies claims."""

    worker_name = "research_worker"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def _search_public_sources(self, query: str, limit: int = 4) -> list[dict]:
        """Query Wikipedia generator=search + prop=extracts for rich plain-text intros without inventing URLs."""
        if self.use_mock:
            return [
                {
                    "title": f"Reference Brief: {query}",
                    "url": "https://en.wikipedia.org/wiki/Submarine_communications_cable",
                    "publisher": "Wikipedia / Wikimedia",
                    "source_tier": "authoritative",
                    "summary": f"Verified encyclopedic overview covering key physical principles and documented history of {query}.",
                    "credibility_score": 85.0,
                },
                {
                    "title": f"Technical Engineering Survey: {query}",
                    "url": "https://www.itu.int/en/Pages/default.aspx",
                    "publisher": "International Telecommunication Union",
                    "source_tier": "primary",
                    "summary": f"Primary technical standards and deployment figures related to {query}.",
                    "credibility_score": 92.0,
                },
            ]

        queries = extract_search_queries(query) or [query]
        results: list[dict] = []
        seen_urls: set[str] = set()
        last_exc: Exception | None = None

        for q in queries:
            if len(results) >= limit:
                break
            try:
                resp = httpx.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": q,
                        "gsrlimit": limit,
                        "prop": "extracts|info",
                        "inprop": "url",
                        "exintro": 1,
                        "explaintext": 1,
                        "exchars": 1200,
                        "format": "json",
                    },
                    headers={
                        "User-Agent": "YouTubeAutomationStudio/0.1 (https://github.com/Constantine1-web/YTBAT; python-httpx)"
                    },
                    timeout=10.0,
                )
                resp.raise_for_status()
                pages = resp.json().get("query", {}).get("pages", {})
                sorted_pages = sorted(pages.values(), key=lambda p: p.get("index", 999))
                for page in sorted_pages:
                    title = str(page.get("title", "")).strip()
                    if not title:
                        continue
                    url = str(page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}")
                    if url in seen_urls:
                        continue
                    seen_urls.add(url)
                    extract = re.sub(r"\s+", " ", str(page.get("extract", ""))).strip()
                    results.append(
                        {
                            "title": title,
                            "url": url,
                            "publisher": "Wikipedia",
                            "source_tier": "secondary",
                            "summary": extract[:1200] if extract else f"Wikipedia article covering {title}.",
                            "credibility_score": 78.0,
                        }
                    )
                    if len(results) >= limit:
                        break
            except Exception as exc:
                last_exc = exc
                continue

        if not results or len(results) < limit:
            try:
                from app.workers.trend_scanner import fetch_trending_news_sources

                news_items = fetch_trending_news_sources(query, limit=max(2, limit - len(results)), use_mock=False)
                for n_item in news_items:
                    n_url = str(n_item.get("url") or "")
                    if n_url and n_url not in seen_urls:
                        seen_urls.add(n_url)
                        results.append(n_item)
                        if len(results) >= limit:
                            break
            except Exception:
                pass

        if not results and last_exc is not None:
            raise RuntimeError(f"Source lookup failed for '{query}': {last_exc}") from last_exc
        return results

    def run(self, production: Production) -> tuple[list[ResearchSource], list[FactualClaim]]:
        """Gather sources and extract verified vs speculative factual claims."""
        existing_sources = list(
            self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
        )
        existing_claims = list(
            self.db.scalars(select(FactualClaim).where(FactualClaim.production_id == production.id))
        )
        if existing_sources and existing_claims:
            return existing_sources, existing_claims

        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            idea_id=production.idea_id,
            worker_name=self.worker_name,
            stage="RESEARCHING",
            status="running",
            input_summary={"topic": production.working_topic},
        )
        self.db.add(run)
        self.db.commit()

        try:
            raw_sources = self._search_public_sources(production.working_topic)
            if not raw_sources:
                raise RuntimeError("No credible sources returned; refusing to fabricate citations.")

            saved_sources: list[ResearchSource] = []
            now = datetime.now(timezone.utc)
            for s in raw_sources:
                src = ResearchSource(
                    owner_user_id=production.owner_user_id,
                    idea_id=production.idea_id,
                    production_id=production.id,
                    title=s["title"],
                    url=s["url"],
                    publisher=s.get("publisher"),
                    source_tier=s.get("source_tier", "secondary"),
                    summary=s.get("summary", ""),
                    excerpt=s.get("summary", "")[:500],
                    accessed_at=now,
                    credibility_score=Decimal(str(s.get("credibility_score", 70.0))),
                )
                self.db.add(src)
                saved_sources.append(src)
            self.db.flush()

            # Cross-reference claims using LLM over strictly retrieved source extracts
            from app.cost.hooks import ProviderCostHooks

            cost_engine = CostEngine(self.db)
            llm_hooks = ProviderCostHooks(
                db=self.db,
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                operation_type="text_generation",
                expected_units=1.5,
                scope="research_worker",
                is_mock=self.use_mock,
                record_ledger=True,
            )
            llm = get_llm_provider(use_mock=self.use_mock, cost_hooks=llm_hooks)
            run.provider = llm.provider_name
            run.model = llm.model_name
            estimate = (
                cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=llm.provider_name,
                    model=llm.model_name,
                    operation_type="text_generation",
                    expected_units=1.5,
                    production_id=production.id,
                    is_mock=True,
                )
                if llm.is_mock
                else None
            )

            source_context = [
                {"id": str(s.id), "title": s.title, "url": s.url, "extract": s.summary}
                for s in saved_sources
            ]
            usage_k_tokens = 1.0
            if self.use_mock:
                claims_payload = [
                    {
                        "claim_text": f"Core documented facts about {production.working_topic} are grounded in retrieved sources.",
                        "verification_status": "verified",
                        "supporting_source_ids": [str(saved_sources[0].id)],
                        "conflict_notes": None,
                        "confidence": 90.0,
                    },
                    {
                        "claim_text": f"Long-term edge cases in {production.working_topic} depend on specific environmental conditions.",
                        "verification_status": "verified" if len(saved_sources) > 1 else "speculation",
                        "supporting_source_ids": [str(s.id) for s in saved_sources],
                        "conflict_notes": None,
                        "confidence": 84.0,
                    },
                ]
            else:
                res = llm.generate(
                    prompt=(
                        f"TASK: extract_factual_claims\n"
                        f"Topic: {production.working_topic}\n"
                        f"Retrieved Sources:\n{json.dumps(source_context)}\n\n"
                        f"RULES:\n"
                        f"1. Extract 4-6 concrete, specific factual claims (dates, actors, numbers, documented outcomes) STRICTLY grounded in the provided extracts.\n"
                        f"2. NEVER invent URLs, dates, or facts not present in the extracts.\n"
                        f"3. Every 'verified' claim MUST include one or more exact 'id' strings from the Retrieved Sources in supporting_source_ids.\n"
                        f"4. Distinguish established historical/scientific record ('verified') from contested theories ('disputed') or speculation ('speculation').\n"
                        f"5. Return strict JSON matching schema: "
                        f'{{"claims": [{{"claim_text": str, "verification_status": "verified"|"disputed"|"speculation"|"unverified", '
                        f'"supporting_source_ids": [str], "conflict_notes": str|null, "confidence": number}}]}}.'
                    ),
                    system_instruction="You are a rigorous investigative fact-checker. Never fabricate evidence or overstate certainty.",
                    response_schema=ResearchClaimsOutput,
                )
                parsed = res.parsed_json if isinstance(res.parsed_json, dict) else json.loads(res.text)
                claims_payload = parsed.get("claims", [])
                usage_k_tokens = max(0.1, (res.input_tokens + res.output_tokens) / 1000.0)

            valid_ids = {str(s.id) for s in saved_sources}
            saved_claims: list[FactualClaim] = []
            for c in claims_payload:
                refs = [sid for sid in c.get("supporting_source_ids", []) if sid in valid_ids]
                status_val = c.get("verification_status", "unverified")
                if not refs and status_val == "verified":
                    status_val = "unverified"
                claim = FactualClaim(
                    owner_user_id=production.owner_user_id,
                    idea_id=production.idea_id,
                    production_id=production.id,
                    claim_text=str(c.get("claim_text", "")).strip(),
                    verification_status=status_val,
                    supporting_source_ids=refs,
                    conflict_notes=c.get("conflict_notes"),
                    confidence=Decimal(str(c.get("confidence", 75.0))),
                )
                self.db.add(claim)
                saved_claims.append(claim)

            if llm.is_mock and estimate is not None:
                cost_engine.record_usage(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    provider=llm.provider_name,
                    model=llm.model_name,
                    operation_type="text_generation",
                    usage_units=usage_k_tokens,
                    unit_type="1k_tokens",
                    estimated_cost_usd=estimate.estimated_cost_usd,
                    credit_bucket=estimate.credit_bucket,
                    is_estimated=estimate.is_estimated,
                )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"sources": len(saved_sources), "claims": len(saved_claims)}
            self.db.commit()
            return saved_sources, saved_claims
        except Exception as exc:
            # Roll back uncommitted ResearchSource rows so a failed run never strands 0-claim sources
            run_id = run.id
            self.db.rollback()
            failed_run = self.db.get(AgentRun, run_id)
            if failed_run is not None:
                failed_run.status = "failed"
                failed_run.completed_at = datetime.now(timezone.utc)
                failed_run.error_message = str(exc)
                self.db.commit()
            raise
