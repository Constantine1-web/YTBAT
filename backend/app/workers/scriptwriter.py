"""Scriptwriter worker: high-retention spoken Shorts scripts with word-budget math & analytics feedback."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import re

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.formats import resolve_production_format
from app.cost.engine import CostEngine
from app.db.models import (
    AgentRun,
    ChannelProfile,
    ContentIdea,
    FactualClaim,
    Production,
    ResearchSource,
    ScriptVersion,
)
from app.providers.factory import get_llm_provider
from app.schemas.llm_outputs import ScriptOutput
from app.workers.niche_blueprint import get_channel_niche_blueprint
from app.youtube.algorithm_intel import ChannelAlgorithmAdvisor
from app.youtube.analytics import YouTubeAnalyticsService


KOKORO_EFFECTIVE_WPS = 2.15


def compute_script_word_budget(target_duration_sec: int, words_per_sec: float = KOKORO_EFFECTIVE_WPS) -> tuple[int, int, int]:
    """Return (min_words, target_words, max_words) calibrated to real TTS speaking pace incl. breath pauses."""
    eff_wps = max(1.6, min(float(words_per_sec), KOKORO_EFFECTIVE_WPS))
    target_words = max(32, int(round(max(15, int(target_duration_sec)) * eff_wps)))
    min_words = max(28, int(round(target_words * 0.90)))
    max_words = max(min_words + 6, int(round(target_words * 1.06)))
    return min_words, target_words, max_words


def _normalize_pronunciation_notes(raw_notes) -> dict[str, str]:
    if isinstance(raw_notes, dict):
        return {str(k).strip(): str(v).strip() for k, v in raw_notes.items() if str(k).strip()}
    if isinstance(raw_notes, list):
        out: dict[str, str] = {}
        for item in raw_notes:
            if isinstance(item, dict) and item.get("term"):
                out[str(item["term"]).strip()] = str(item.get("guide", "")).strip()
        return out
    return {}


def join_spoken_script_sections(sections: list[str]) -> str:
    """Ensure every script beat ends with clear punctuation and join with paragraph breaks for natural TTS breath pauses."""
    cleaned: list[str] = []
    for raw in sections:
        part = re.sub(r"\s+", " ", str(raw or "")).strip()
        if not part:
            continue
        if part[-1] not in ".?!:…—\"'”":
            part += "."
        cleaned.append(part)
    return "\n\n".join(cleaned)


class ScriptwriterWorker:
    """Writes natural spoken-word Shorts scripts calibrated to exact speaking duration and channel tone."""

    worker_name = "scriptwriter"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def generate_script(self, production: Production, channel: ChannelProfile, revision_notes: str = "") -> ScriptVersion:
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="SCRIPT_DEVELOPMENT",
            status="running",
            input_summary={"topic": production.working_topic, "revision_notes": revision_notes},
        )
        self.db.add(run)
        self.db.commit()

        try:
            sources = list(
                self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
            )
            claims = list(
                self.db.scalars(select(FactualClaim).where(FactualClaim.production_id == production.id))
            )
            idea = self.db.get(ContentIdea, production.idea_id) if production.idea_id else None
            perf_summary = YouTubeAnalyticsService(self.db).get_channel_performance_summary(production.owner_user_id)
            dna = ChannelAlgorithmAdvisor(self.db, use_mock=self.use_mock).analyze_channel_dna(production.owner_user_id)

            from app.cost.hooks import ProviderCostHooks

            cost_engine = CostEngine(self.db)
            llm_hooks = ProviderCostHooks(
                db=self.db,
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                operation_type="text_generation",
                expected_units=1.8,
                scope="scriptwriter",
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
                    expected_units=1.8,
                    production_id=production.id,
                    is_mock=True,
                )
                if llm.is_mock
                else None
            )

            fmt = resolve_production_format(production)
            target_sec = int(production.target_duration_sec or fmt.default_duration_sec)
            effective_wps = min(float(fmt.words_per_sec), KOKORO_EFFECTIVE_WPS)
            min_words, target_words, max_words = compute_script_word_budget(target_sec, words_per_sec=effective_wps)

            verified_claims = [c.claim_text for c in claims if c.verification_status == "verified"]
            disputed_claims = [c.claim_text for c in claims if c.verification_status in {"disputed", "speculation"}]

            perf_block = ""
            if perf_summary["has_data"]:
                perf_block = (
                    f"\nCHANNEL RETENTION & HOOK INSIGHTS (adapt pacing/hook mechanics ONLY; never clone past scripts):\n"
                    f"{perf_summary['insights']}\n"
                    f"Algorithm DNA: {dna['summary']}\n"
                    f"Top Hooks: {[p['hook'] for p in perf_summary['top_performers'][:3] if p.get('hook')]}\n"
                )
            if idea and isinstance(idea.brief, dict) and idea.brief.get("sequel_to_production_id"):
                perf_block += (
                    f"\nPART 2 SEQUEL ESCALATION MANDATE:\n"
                    f"- Follow-up to Part 1: '{idea.brief.get('parent_title', '')}' (Part 1 views: {idea.brief.get('parent_views', 0)}).\n"
                    f"- Preserve Part 1's exact posting tone ({channel.brand_voice_tone}) & investigative style.\n"
                    f"- Directly answer viewer question: '{idea.brief.get('viewer_question_addressed', '')}'.\n"
                    f"- MUST BEAT PART 1 HOOK ('{idea.brief.get('parent_hook', '')}'): open stronger using callback inspiration: '{idea.brief.get('escalation_hook', '')}'.\n"
                )

            blueprint = get_channel_niche_blueprint(channel)
            pacing = blueprint["pacing_profile"]
            style_refs = ", ".join(s.get("title", "") for s in (blueprint.get("style_sources") or [])[:3] if s.get("title"))
            niche_block = (
                f"NICHE STYLE & HOOK BLUEPRINT:\n"
                f"- Detected Niche Archetype: {blueprint['detected_category']}\n"
                f"- Reference Video Style to Replicate: {blueprint.get('reference_style') or blueprint['detected_category']}\n"
                f"- Style Summary: {blueprint['style_summary']}\n"
                f"- Visual & Narrative Recipe: {blueprint.get('visual_treatment_notes') or blueprint['style_summary']}\n"
                + (f"- Researched Online References: {style_refs}\n" if style_refs else "")
                + f"- Opening Hook Formula (match this exact cadence): {blueprint['hook_formula']}\n"
                f"- Target Rhythm: ~{pacing['avg_scene_duration_sec']}s per visual cut ({pacing['cut_style']})\n"
                f"- Tone Keywords: {blueprint['voice_profile']['tone_keywords']}\n"
                f"- Preferred Music Mood: {blueprint['audio_and_sfx']['music_mood_query']}\n\n"
            )

            is_longform = fmt.script_structure == "chaptered_three_act"
            format_rules = (
                "1. LONG-FORM HOOK (0-12s): Open with a gripping mystery or contradiction in 1-2 crisp sentences, then promise the exact payoff without fluff. "
                "NEVER use 'Welcome back' or 'In today's video'.\n"
                "2. CHAPTERED 3-ACT STRUCTURE: Populate scene_allocations with 6-12 distinct chaptered beats across Act 1 (Setup), Act 2 (Investigation / Escalation), and Act 3 (Revelation / Takeaway).\n"
                if is_longform
                else "1. HOOK (0-2.5s): Cold-open pattern interrupt in <= 14 words. Drop straight into stakes, contrast, or a documented document/fact. "
                "NEVER use 'In today's video', 'Did you know', 'Have you ever wondered', or 'Welcome back'.\n"
            )
            ending_rule = (
                "4. STRONG PAYOFF & OUTRO: Tie all chapters back to the opening question and give a concise closing takeaway.\n"
                if is_longform
                else "4. LOOP-BACK CONCLUSION: End with a crisp 1-sentence payoff whose phrasing naturally loops viewers back to the opening hook.\n"
            )
            prompt = (
                f"TASK: script narration\n"
                f"Format: {fmt.label} ({fmt.aspect_ratio}, {fmt.width}x{fmt.height})\n"
                f"Channel: {channel.channel_name} | Niche: {channel.niche} | Voice Tone: {channel.brand_voice_tone}\n"
                f"Editorial Direction: {channel.editorial_direction}\n"
                f"{niche_block}"
                f"Title: {production.title}\n"
                f"Topic: {production.working_topic}\n"
                f"Editorial Angle: {(idea.editorial_angle if idea and idea.editorial_angle else 'Original investigative commentary')}\n"
                f"Target Duration: {target_sec} seconds -> STRICT WORD BUDGET: {min_words}-{max_words} total spoken words (aim for {target_words}, ~{effective_wps:.2f} words/sec incl. pauses).\n"
                f"Verified Claims: {json.dumps(verified_claims)}\n"
                f"Disputed / Speculative Context (MUST attribute explicitly, never state as absolute fact): {json.dumps(disputed_claims)}\n"
                f"Sources: {[{'title': s.title, 'url': s.url} for s in sources[:5]]}\n"
                f"Owner Revision Notes: {revision_notes or 'None'}\n"
                f"{perf_block}\n"
                f"CRAFT & POLICY RULES:\n"
                f"{format_rules}"
                f"2. SPOKEN PUNCTUATION & READING RHYTHM: Write for a voice actor reading aloud. Use varied punctuation so the voice breathes and inflects naturally — crisp periods at short sentence ends (8-16 words), commas around parenthetical phrases, em-dashes (—) or colons (:) before key reveals, and rhetorical questions (?). Do NOT include phonetic syllable hacks for normal English words in pronunciation_notes; reserve notes strictly for ambiguous codes/numerals (e.g. 'Strontium-90' -> 'Strontium ninety').\n"
                f"3. FACTUAL ATTRIBUTION & YOUTUBE SAFETY: For contested, historical, or conspiracy topics, attribute clearly "
                f"('According to declassified 1962 Pentagon records...', 'Investigators documented...'). Never state unverified theories as 100% proven fact.\n"
                f"{ending_rule}"
                f"5. METADATA & MUSIC: Include a punchy proposed_youtube_title (<= 70 chars), 4-7 relevant proposed_tags, and a concise 2-word music_mood_query (e.g. 'dark suspense', 'electronic ambient').\n"
                f"6. Return strict JSON matching ScriptOutput keys: hook, context, development, supporting_facts, conclusion, "
                f"scene_allocations ([{{beat, text, est_sec}}]), on_screen_text ([str]), pronunciation_notes ([{{term, guide}}]), "
                f"estimated_duration_sec, proposed_youtube_title, proposed_tags, music_mood_query."
            )
            result = llm.generate(
                prompt=prompt,
                system_instruction=(
                    f"You write tight, documentary-grade, human-sounding {fmt.label} narration optimized for "
                    "viewer retention, factual rigor, and YouTube advertiser-friendly policy safety."
                ),
                response_schema=ScriptOutput,
            )
            data = result.parsed_json if isinstance(result.parsed_json, dict) else json.loads(result.text)

            hook = str(data.get("hook", "")).strip()
            context = str(data.get("context", "")).strip()
            development = str(data.get("development", "")).strip()
            supporting_facts = str(data.get("supporting_facts", "")).strip()
            conclusion = str(data.get("conclusion", "")).strip()
            full_narration = join_spoken_script_sections([hook, context, development, supporting_facts, conclusion])

            max_ver = self.db.scalar(
                select(func.coalesce(func.max(ScriptVersion.version_number), 0)).where(
                    ScriptVersion.production_id == production.id
                )
            )
            next_ver = int(max_ver or 0) + 1

            self.db.execute(
                update(ScriptVersion)
                .where(ScriptVersion.production_id == production.id)
                .values(is_active=False)
            )

            scene_allocs = data.get("scene_allocations") or [
                {"beat": "hook", "text": hook, "est_sec": 6},
                {"beat": "context", "text": context, "est_sec": 12},
                {"beat": "development", "text": development, "est_sec": 16},
                {"beat": "supporting_facts", "text": supporting_facts, "est_sec": 11},
                {"beat": "conclusion", "text": conclusion, "est_sec": 8},
            ]
            pron_notes = _normalize_pronunciation_notes(data.get("pronunciation_notes"))
            est_dur = float(data.get("estimated_duration_sec") or round(max(15.0, len(full_narration.split()) / effective_wps), 1))

            script = ScriptVersion(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                version_number=next_ver,
                hook=hook,
                context=context,
                development=development,
                supporting_facts=supporting_facts,
                conclusion=conclusion,
                full_narration=full_narration,
                scene_allocations=scene_allocs,
                on_screen_text=data.get("on_screen_text", []),
                pronunciation_notes=pron_notes,
                estimated_duration_sec=Decimal(str(round(est_dur, 2))),
                source_references=[s.url for s in sources],
                is_active=True,
                created_by=self.worker_name,
            )
            self.db.add(script)

            # Populate proposed YouTube metadata if unset
            if not production.proposed_youtube_title:
                proposed_title = str(data.get("proposed_youtube_title") or production.title).strip()
                production.proposed_youtube_title = proposed_title[:95]
            if not production.proposed_tags and isinstance(data.get("proposed_tags"), list):
                production.proposed_tags = [str(t).strip() for t in data["proposed_tags"] if str(t).strip()][:12]
            if not production.proposed_youtube_description:
                source_lines = "\n".join(f"- {s.title}: {s.url}" for s in sources[:5])
                production.proposed_youtube_description = (
                    f"{hook}\n\nSources:\n{source_lines}" if source_lines else hook
                )

            # Persist optional music mood hint on linked ContentIdea.brief so AudioWorker/MusicFetcher adapts dynamically
            music_mood = str(data.get("music_mood_query", "")).strip()
            if music_mood and idea is not None:
                updated_brief = dict(idea.brief or {})
                updated_brief["music_mood_query"] = music_mood
                idea.brief = updated_brief

            usage_k_tokens = max(0.1, (result.input_tokens + result.output_tokens) / 1000.0)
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
            run.output_summary = {
                "version_number": next_ver,
                "word_count": len(full_narration.split()),
                "target_word_range": f"{min_words}-{max_words}",
                "music_mood_query": music_mood or None,
                "analytics_feedback_used": perf_summary["has_data"],
            }
            self.db.commit()
            self.db.refresh(script)
            return script
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
