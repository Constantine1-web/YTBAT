"""Research Worker: gathers credible sources, verifies claims, and never invents citations."""

from datetime import datetime, timezone
from decimal import Decimal
import json
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, FactualClaim, Production, ResearchSource
from app.providers.factory import get_llm_provider


class ResearchWorker:
    """Collects primary/authoritative sources (Wikipedia/Wikimedia/Crossref/user URLs) and verifies claims."""

    worker_name = "research_worker"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def _search_public_sources(self, query: str, limit: int = 4) -> list[dict]:
        """Query open public knowledge APIs without inventing URLs."""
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

        results: list[dict] = []
        try:
            resp = httpx.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "srlimit": limit,
                    "format": "json",
                },
                headers={"User-Agent": "YouTubeAutomationStudio/0.1 (research-worker)"},
                timeout=8.0,
            )
            resp.raise_for_status()
            items = resp.json().get("query", {}).get("search", [])
            for item in items:
                title = item.get("title", "")
                if not title:
                    continue
                slug = title.replace(" ", "_")
                snippet = (
                    item.get("snippet", "")
                    .replace('<span class="searchmatch">', "")
                    .replace("</span>", "")
                )
                results.append(
                    {
                        "title": title,
                        "url": f"https://en.wikipedia.org/wiki/{slug}",
                        "publisher": "Wikipedia",
                        "source_tier": "secondary",
                        "summary": snippet,
                        "credibility_score": 78.0,
                    }
                )
        except Exception as exc:
            # Never fabricate fallback URLs on network failure; caller inspects empty sources
            raise RuntimeError(f"Source lookup failed for '{query}': {exc}") from exc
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
                    accessed_at=now,
                    credibility_score=Decimal(str(s.get("credibility_score", 70.0))),
                )
                self.db.add(src)
                saved_sources.append(src)
            self.db.flush()

            # Cross-reference claims using LLM over strictly retrieved sources
            llm = get_llm_provider(use_mock=self.use_mock)
            cost_engine = CostEngine(self.db)
            estimate = cost_engine.check_preflight_budget(
                owner_user_id=production.owner_user_id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                expected_units=1.2,
                production_id=production.id,
                is_mock=llm.is_mock,
            )

            source_context = [
                {"id": str(s.id), "title": s.title, "url": s.url, "summary": s.summary}
                for s in saved_sources
            ]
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
                        f"Extract 3-5 factual claims about '{production.working_topic}' strictly from these sources:\n"
                        f"{json.dumps(source_context)}\n"
                        "Never invent URLs or facts. Mark unbacked statements as 'speculation' or 'unverified'. "
                        "Return JSON: {'claims': [{'claim_text': str, 'verification_status': 'verified'|'disputed'|'speculation'|'unverified', "
                        "'supporting_source_ids': [str], 'conflict_notes': str|null, 'confidence': number}]}"
                    ),
                    system_instruction="You are a rigorous fact-checking research analyst.",
                    response_schema={"type": "object"},
                )
                parsed = res.parsed_json if isinstance(res.parsed_json, dict) else json.loads(res.text)
                claims_payload = parsed.get("claims", [])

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

            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                usage_units=1.0,
                unit_type="1k_tokens",
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=True,
            )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"sources": len(saved_sources), "claims": len(saved_claims)}
            self.db.commit()
            return saved_sources, saved_claims
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
