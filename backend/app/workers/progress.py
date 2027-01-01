"""Deterministic real-time production progress and evidence-based rolling ETA calculator."""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

# Ordered pipeline stages with baseline fallback weights ONLY used for progress bar weighting
# (ETA labels report rolling IQR-filtered p50-p80 ranges from completed AgentRuns, or "Estimating…").
PIPELINE_STAGE_ORDER: tuple[tuple[str, str, int], ...] = (
    ("IDEA_CREATED", "Picking Topic", 5),
    ("RESEARCHING", "Researching Facts", 15),
    ("EDITORIAL_EVALUATION", "Checking Originality", 10),
    ("SCRIPT_DEVELOPMENT", "Writing Script", 12),
    ("STORYBOARD_GENERATION", "Planning Storyboard & Cuts", 12),
    ("MEDIA_GENERATION", "Generating Visuals", 220),
    ("AUDIO_PRODUCTION", "Generating Narration & Music", 60),
    ("CAPTIONING", "Generating Word Captions", 65),
    ("VIDEO_EDITING", "Editing, Effects & Render", 345),
    ("QUALITY_ASSURANCE", "QA & Policy Check", 30),
)

STAGE_INDEX_MAP: dict[str, int] = {key: idx for idx, (key, _, _) in enumerate(PIPELINE_STAGE_ORDER)}
ACTIVE_STATES: frozenset[str] = frozenset(STAGE_INDEX_MAP.keys()) | frozenset({"YOUTUBE_PROCESSING"})
COMPLETED_STATES: frozenset[str] = frozenset(
    {
        "AWAITING_PRODUCTION_APPROVAL",
        "APPROVED_FOR_UPLOAD",
        "UPLOADED_AS_PRIVATE",
        "AWAITING_PUBLICATION_APPROVAL",
        "PUBLICATION_APPROVED",
        "SCHEDULED",
        "PUBLISHED",
    }
)
PAUSED_OR_STOPPED_STATES: frozenset[str] = frozenset(
    {
        "AWAITING_OWNER_ACTION",
        "FAILED",
        "PAUSED",
        "BUDGET_EXCEEDED",
        "CANCELLED",
    }
)

MIN_ETA_SAMPLES = 5
ROLLING_SAMPLE_LIMIT = 20


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * max(0.0, min(1.0, p))
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def filter_iqr_outliers(samples: list[float]) -> list[float]:
    """Exclude extreme cold-start/stall outliers above Q3 + 3*IQR."""
    clean = sorted(float(s) for s in samples if s is not None and float(s) > 0.0)
    if len(clean) < 4:
        return clean
    q1 = _percentile(clean, 0.25)
    q3 = _percentile(clean, 0.75)
    iqr = max(0.0, q3 - q1)
    upper = q3 + 3.0 * iqr
    kept = [s for s in clean if s <= upper]
    return kept if kept else clean


def format_eta_seconds(seconds: int) -> str:
    """Format seconds into concise creator-friendly duration text."""
    sec = max(0, int(round(seconds)))
    if sec == 0:
        return "0s"
    if sec < 60:
        return f"~{sec}s"
    mins, rem = divmod(sec, 60)
    if rem == 0:
        return f"~{mins}m"
    return f"~{mins}m {rem:02d}s"


def format_eta_range(min_sec: int | None, max_sec: int | None) -> str:
    if min_sec is None or max_sec is None:
        return "Estimating…"
    lo = max(0, int(round(min_sec)))
    hi = max(lo, int(round(max_sec)))
    if hi == 0:
        return "0s"
    if hi - lo <= 4:
        return f"{format_eta_seconds(hi)} left"
    if hi < 60:
        return f"{lo}s–{hi}s left"
    lo_m, lo_r = divmod(lo, 60)
    hi_m, hi_r = divmod(hi, 60)
    if lo < 60:
        return f"{lo}s–{hi_m}m {hi_r:02d}s left"
    return f"{lo_m}m {lo_r:02d}s–{hi_m}m {hi_r:02d}s left"


def compute_rolling_eta_range(
    db: Session | None,
    stage: str,
    *,
    provider: str | None = None,
    output_format: str | None = None,
    render_mode: str | None = None,
    owner_user_id: Any = None,
    limit: int = ROLLING_SAMPLE_LIMIT,
) -> dict[str, Any]:
    """Compute rolling warm p50-p80 ETA range from completed AgentRuns matching cohort."""
    if db is None:
        return {"min_sec": None, "max_sec": None, "sample_count": 0, "basis": "estimating"}

    from app.db.models import AgentRun

    stmt = select(AgentRun).where(
        AgentRun.stage == stage,
        AgentRun.status == "completed",
    )
    if owner_user_id is not None:
        stmt = stmt.where(AgentRun.owner_user_id == owner_user_id)
    if provider is not None:
        stmt = stmt.where(AgentRun.provider == provider)
    stmt = stmt.order_by(AgentRun.completed_at.desc()).limit(max(limit * 3, 40))

    rows = list(db.scalars(stmt))
    raw_secs: list[float] = []
    for r in rows:
        meta = r.input_summary if isinstance(r.input_summary, dict) else {}
        if meta.get("is_cold_start") is True:
            continue
        if output_format and meta.get("output_format") and meta.get("output_format") != output_format:
            continue
        if render_mode and meta.get("render_mode") and meta.get("render_mode") != render_mode:
            continue
        dur_s: float | None = None
        if r.duration_ms is not None and r.duration_ms > 0:
            dur_s = float(r.duration_ms) / 1000.0
        elif r.started_at is not None and r.completed_at is not None:
            s_dt = _to_utc(r.started_at)
            c_dt = _to_utc(r.completed_at)
            if s_dt and c_dt and c_dt > s_dt:
                dur_s = (c_dt - s_dt).total_seconds()
        if dur_s is not None and dur_s > 0.1:
            raw_secs.append(dur_s)
        if len(raw_secs) >= limit:
            break

    filtered = filter_iqr_outliers(raw_secs)
    if len(filtered) < MIN_ETA_SAMPLES:
        return {
            "min_sec": None,
            "max_sec": None,
            "sample_count": len(filtered),
            "basis": "estimating",
        }

    p50 = _percentile(filtered, 0.50)
    p80 = _percentile(filtered, 0.80)
    return {
        "min_sec": int(round(p50)),
        "max_sec": int(round(max(p50, p80))),
        "sample_count": len(filtered),
        "basis": "rolling_p50_p80",
    }


def _stage_budget(stage_key: str, total_scenes: int) -> int:
    if stage_key == "MEDIA_GENERATION" and total_scenes > 0:
        return max(40, total_scenes * 34)
    for key, _, est in PIPELINE_STAGE_ORDER:
        if key == stage_key:
            return est
    return 15


def _resolve_effective_stage(state: str, runs: list[Any] | None) -> str:
    """Distinguish CAPTIONING sub-stage inside AUDIO_PRODUCTION without modifying chk_productions_state."""
    if state == "AUDIO_PRODUCTION" and runs:
        for run in runs:
            if getattr(run, "stage", None) == "CAPTIONING" and getattr(run, "status", None) == "running":
                return "CAPTIONING"
        # Also if narration already completed after captions started or latest run is CAPTIONING
        for run in runs:
            if getattr(run, "stage", None) == "CAPTIONING" and getattr(run, "status", None) == "completed":
                return "CAPTIONING"
            if getattr(run, "stage", None) == "AUDIO_PRODUCTION":
                break
    return state


def compute_pipeline_progress(
    production: Any,
    scenes: list[Any] | None = None,
    runs: list[Any] | None = None,
    scene_counts: tuple[int, int] | None = None,
    now: datetime | None = None,
    db: Session | None = None,
    eta_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute honest progress percentage, step status (incl. separate CAPTIONING), and evidence-based ETA range."""
    state = str(getattr(production, "state", "") or "").upper()
    prev_state = str(getattr(production, "previous_state", "") or "").upper()
    output_format = str(getattr(production, "output_format", "shorts_9x16") or "shorts_9x16")
    owner_user_id = getattr(production, "owner_user_id", None)
    ref_now = _to_utc(now) or datetime.now(timezone.utc)

    completed_scenes = 0
    total_scenes = 0
    if scene_counts is not None:
        completed_scenes, total_scenes = max(0, int(scene_counts[0])), max(0, int(scene_counts[1]))
    elif scenes:
        total_scenes = len(scenes)
        completed_scenes = sum(1 for sc in scenes if getattr(sc, "selected_asset_id", None) is not None)

    scene_progress = (
        {"completed": completed_scenes, "total": total_scenes} if total_scenes > 0 else None
    )

    budgets = [(key, label, _stage_budget(key, total_scenes)) for key, label, _ in PIPELINE_STAGE_ORDER]
    estimated_total_sec = sum(est for _, _, est in budgets)

    created_at = _to_utc(getattr(production, "created_at", None))
    updated_at = _to_utc(getattr(production, "updated_at", None))
    elapsed_sec = max(0, int((ref_now - created_at).total_seconds())) if created_at else 0

    effective_stage = _resolve_effective_stage(state, runs)

    active_run_start: datetime | None = None
    active_provider: str | None = None
    if runs:
        for run in runs:
            if getattr(run, "status", None) == "running" and getattr(run, "stage", None) == effective_stage:
                started = _to_utc(getattr(run, "started_at", None))
                if started and (active_run_start is None or started > active_run_start):
                    active_run_start = started
                    active_provider = getattr(run, "provider", None)
    stage_ref_time = active_run_start or updated_at or created_at
    stage_elapsed_sec = max(0, int((ref_now - stage_ref_time).total_seconds())) if stage_ref_time else 0

    def _stage_eta(stage_key: str, prov: str | None = None) -> dict[str, Any]:
        cache_key = f"{owner_user_id}:{stage_key}:{prov or '*'}:{output_format}"
        if eta_cache is not None and cache_key in eta_cache:
            return eta_cache[cache_key]
        res = compute_rolling_eta_range(
            db,
            stage_key,
            provider=prov,
            output_format=output_format,
            owner_user_id=owner_user_id,
        )
        if eta_cache is not None:
            eta_cache[cache_key] = res
        return res

    # Case 1: Completed / in Review / Published
    if state in COMPLETED_STATES:
        label = (
            "Live on YouTube"
            if state == "PUBLISHED"
            else "Scheduled"
            if state == "SCHEDULED"
            else "Ready for review"
        )
        return {
            "is_active": False,
            "percent": 100,
            "current_step_index": len(budgets),
            "total_steps": len(budgets),
            "current_stage_key": state,
            "current_stage_label": label,
            "next_stage_label": None,
            "elapsed_sec": elapsed_sec,
            "stage_elapsed_sec": 0,
            "estimated_remaining_sec": 0,
            "estimated_total_sec": estimated_total_sec,
            "eta_range": {"min_sec": 0, "max_sec": 0, "sample_count": 0, "basis": "completed"},
            "eta_label": label,
            "scene_progress": scene_progress,
            "computed_at": ref_now.isoformat(),
            "steps": [
                {"key": key, "label": lbl, "status": "done", "est_sec": est}
                for key, lbl, est in budgets
            ],
        }

    # Case 2: YouTube processing after private upload
    if state == "YOUTUBE_PROCESSING":
        yt_eta = {"min_sec": None, "max_sec": None, "sample_count": 0, "basis": "estimating"}
        frac = min(0.92, stage_elapsed_sec / 30.0)
        pct = min(99, max(5, int(round(frac * 100))))
        return {
            "is_active": True,
            "percent": pct,
            "current_step_index": len(budgets),
            "total_steps": len(budgets),
            "current_stage_key": "YOUTUBE_PROCESSING",
            "current_stage_label": "YouTube Processing",
            "next_stage_label": "Stage 2 Go-Live Review",
            "elapsed_sec": elapsed_sec,
            "stage_elapsed_sec": stage_elapsed_sec,
            "estimated_remaining_sec": None,
            "estimated_total_sec": estimated_total_sec,
            "eta_range": yt_eta,
            "eta_label": "Estimating…",
            "scene_progress": scene_progress,
            "computed_at": ref_now.isoformat(),
            "steps": [
                {"key": key, "label": lbl, "status": "done", "est_sec": est}
                for key, lbl, est in budgets
            ],
        }

    # Case 3: Paused / awaiting owner / failed / cancelled
    if state in PAUSED_OR_STOPPED_STATES:
        anchor_idx = STAGE_INDEX_MAP.get(prev_state, 3 if prev_state == "" else 0)
        if state == "AWAITING_OWNER_ACTION" and total_scenes > 0 and anchor_idx < 4:
            anchor_idx = 4
        done_weight = sum(est for _, _, est in budgets[:anchor_idx])
        pct = min(95, max(5, int(round((done_weight / max(1, estimated_total_sec)) * 100))))
        stage_label = (
            "Waiting for you"
            if state == "AWAITING_OWNER_ACTION"
            else "Needs retry"
            if state == "FAILED"
            else "Budget paused"
            if state == "BUDGET_EXCEEDED"
            else "Cancelled"
            if state == "CANCELLED"
            else "Paused"
        )
        eta_min_sum = 0
        eta_max_sum = 0
        eta_samples: list[int] = []
        all_backed = True
        if state != "CANCELLED":
            for skey, _, _ in budgets[anchor_idx:]:
                se = _stage_eta(skey)
                if se["min_sec"] is None or se["max_sec"] is None:
                    all_backed = False
                    break
                eta_min_sum += se["min_sec"]
                eta_max_sum += se["max_sec"]
                eta_samples.append(se["sample_count"])
        eta_range = (
            {"min_sec": 0, "max_sec": 0, "sample_count": 0, "basis": "cancelled"}
            if state == "CANCELLED"
            else (
                {
                    "min_sec": eta_min_sum,
                    "max_sec": eta_max_sum,
                    "sample_count": min(eta_samples) if eta_samples else 0,
                    "basis": "rolling_p50_p80",
                }
                if all_backed and db is not None
                else {"min_sec": None, "max_sec": None, "sample_count": 0, "basis": "estimating"}
            )
        )
        eta_label = (
            stage_label
            if state == "CANCELLED"
            else f"{stage_label} ({format_eta_range(eta_range['min_sec'], eta_range['max_sec'])})"
            if eta_range["min_sec"] is not None
            else f"{stage_label} · Estimating…"
        )
        steps = [
            {
                "key": key,
                "label": lbl,
                "status": "done" if idx < anchor_idx else "active" if idx == anchor_idx else "pending",
                "est_sec": est,
            }
            for idx, (key, lbl, est) in enumerate(budgets)
        ]
        return {
            "is_active": False,
            "percent": pct,
            "current_step_index": anchor_idx + 1,
            "total_steps": len(budgets),
            "current_stage_key": state,
            "current_stage_label": stage_label,
            "next_stage_label": budgets[anchor_idx + 1][1] if anchor_idx + 1 < len(budgets) else None,
            "elapsed_sec": elapsed_sec,
            "stage_elapsed_sec": stage_elapsed_sec,
            "estimated_remaining_sec": eta_range["max_sec"],
            "estimated_total_sec": estimated_total_sec,
            "eta_range": eta_range,
            "eta_label": eta_label,
            "scene_progress": scene_progress,
            "computed_at": ref_now.isoformat(),
            "steps": steps,
        }

    # Case 4: Active pipeline execution
    cur_idx = STAGE_INDEX_MAP.get(effective_stage, 0)
    cur_key, cur_label, cur_budget = budgets[cur_idx]
    next_label = budgets[cur_idx + 1][1] if cur_idx + 1 < len(budgets) else "Final Video Review"

    # Weight percentage conservatively from actual progress or stage budget
    time_fraction = min(0.92, stage_elapsed_sec / max(1.0, float(cur_budget)))
    if cur_key == "MEDIA_GENERATION" and total_scenes > 0:
        scene_fraction = min(1.0, completed_scenes / float(total_scenes))
        stage_fraction = max(scene_fraction, min(0.92, time_fraction))
    else:
        stage_fraction = time_fraction

    completed_budget = sum(est for _, _, est in budgets[:cur_idx])
    raw_pct = ((completed_budget + cur_budget * stage_fraction) / max(1.0, float(estimated_total_sec))) * 100.0
    percent = min(99, max(2, int(round(raw_pct))))

    # Compute evidence-based rolling p50-p80 remaining range across current + remaining stages
    cur_eta = _stage_eta(cur_key, prov=active_provider)
    all_backed = cur_eta["min_sec"] is not None and cur_eta["max_sec"] is not None
    rem_min = 0
    rem_max = 0
    min_samples = cur_eta["sample_count"]
    if all_backed:
        if cur_key == "MEDIA_GENERATION" and total_scenes > 0:
            left_scenes = max(0, total_scenes - completed_scenes)
            rem_min += cur_eta["min_sec"] * left_scenes
            rem_max += cur_eta["max_sec"] * left_scenes
        else:
            rem_min += max(0, cur_eta["min_sec"] - stage_elapsed_sec)
            rem_max += max(0, cur_eta["max_sec"] - stage_elapsed_sec)
        for skey, _, _ in budgets[cur_idx + 1 :]:
            se = _stage_eta(skey)
            if se["min_sec"] is None or se["max_sec"] is None:
                all_backed = False
                break
            rem_min += se["min_sec"]
            rem_max += se["max_sec"]
            min_samples = min(min_samples, se["sample_count"])

    if all_backed and db is not None:
        eta_range = {
            "min_sec": rem_min,
            "max_sec": max(rem_min, rem_max),
            "sample_count": min_samples,
            "basis": "rolling_p50_p80",
        }
        eta_label = format_eta_range(eta_range["min_sec"], eta_range["max_sec"])
        est_rem = eta_range["max_sec"]
    else:
        eta_range = {
            "min_sec": None,
            "max_sec": None,
            "sample_count": cur_eta["sample_count"],
            "basis": "estimating",
        }
        eta_label = "Estimating…"
        est_rem = None

    steps = [
        {
            "key": key,
            "label": lbl,
            "status": "done" if idx < cur_idx else "active" if idx == cur_idx else "pending",
            "est_sec": est,
        }
        for idx, (key, lbl, est) in enumerate(budgets)
    ]

    return {
        "is_active": True,
        "percent": percent,
        "current_step_index": cur_idx + 1,
        "total_steps": len(budgets),
        "current_stage_key": cur_key,
        "current_stage_label": cur_label,
        "next_stage_label": next_label,
        "elapsed_sec": elapsed_sec,
        "stage_elapsed_sec": stage_elapsed_sec,
        "estimated_remaining_sec": est_rem,
        "estimated_total_sec": estimated_total_sec,
        "eta_range": eta_range,
        "eta_label": eta_label,
        "scene_progress": scene_progress,
        "computed_at": ref_now.isoformat(),
        "steps": steps,
    }
