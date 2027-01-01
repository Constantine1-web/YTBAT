"""Deterministic real-time production progress and ETA calculator backed by DB state, scene counts, and AgentRuns."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

# Ordered pipeline stages with Docker-calibrated baseline budgets (seconds)
PIPELINE_STAGE_ORDER: tuple[tuple[str, str, int], ...] = (
    ("IDEA_CREATED", "Picking Topic", 5),
    ("RESEARCHING", "Researching Facts", 15),
    ("EDITORIAL_EVALUATION", "Checking Originality", 10),
    ("SCRIPT_DEVELOPMENT", "Writing Script", 18),
    ("STORYBOARD_GENERATION", "Planning Storyboard & Cuts", 18),
    ("MEDIA_GENERATION", "Generating Visuals", 220),
    ("AUDIO_PRODUCTION", "Voiceover, Music & Captions", 160),
    ("VIDEO_EDITING", "Editing, Effects & Render", 180),
    ("QUALITY_ASSURANCE", "QA & Policy Check", 8),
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


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_eta_seconds(seconds: int) -> str:
    """Format remaining seconds into concise creator-friendly ETA text."""
    sec = max(0, int(round(seconds)))
    if sec == 0:
        return "0s"
    if sec <= 6:
        return f"~{sec}s"
    if sec < 60:
        return f"~{sec}s"
    mins, rem = divmod(sec, 60)
    if rem == 0:
        return f"~{mins}m"
    return f"~{mins}m {rem:02d}s"


def _stage_budget(stage_key: str, total_scenes: int) -> int:
    if stage_key == "MEDIA_GENERATION" and total_scenes > 0:
        return max(40, total_scenes * 25)
    for key, _, est in PIPELINE_STAGE_ORDER:
        if key == stage_key:
            return est
    return 10


def compute_pipeline_progress(
    production: Any,
    scenes: list[Any] | None = None,
    runs: list[Any] | None = None,
    scene_counts: tuple[int, int] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute honest, timestamp-backed progress percentage, step status, and ETA for any production.

    Args:
        production: Production ORM instance (or object with state, created_at, updated_at, previous_state).
        scenes: Optional list of ProductionScene ORM instances for granular media-generation progress.
        runs: Optional list of AgentRun ORM instances (most recent first or any order).
        scene_counts: Optional pre-aggregated (completed_scenes, total_scenes) tuple to avoid N+1 loads.
        now: Optional UTC datetime override for deterministic unit tests.
    """
    state = str(getattr(production, "state", "") or "").upper()
    prev_state = str(getattr(production, "previous_state", "") or "").upper()
    ref_now = _to_utc(now) or datetime.now(timezone.utc)

    # Resolve scene progress counts without extra queries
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

    # Build per-stage budgets calibrated to actual scene count
    budgets = [(key, label, _stage_budget(key, total_scenes)) for key, label, _ in PIPELINE_STAGE_ORDER]
    estimated_total_sec = sum(est for _, _, est in budgets)

    created_at = _to_utc(getattr(production, "created_at", None))
    updated_at = _to_utc(getattr(production, "updated_at", None))
    elapsed_sec = max(0, int((ref_now - created_at).total_seconds())) if created_at else 0

    # Find active run start time for accurate current-stage elapsed calculation
    active_run_start: datetime | None = None
    if runs:
        for run in runs:
            if getattr(run, "status", None) == "running" and getattr(run, "stage", None) == state:
                started = _to_utc(getattr(run, "started_at", None))
                if started and (active_run_start is None or started > active_run_start):
                    active_run_start = started
    stage_ref_time = active_run_start or updated_at or created_at
    stage_elapsed_sec = max(0, int((ref_now - stage_ref_time).total_seconds())) if stage_ref_time else 0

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
        yt_budget = 25
        remaining = max(3, yt_budget - stage_elapsed_sec)
        frac = min(0.95, stage_elapsed_sec / yt_budget)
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
            "estimated_remaining_sec": remaining,
            "estimated_total_sec": yt_budget,
            "eta_label": f"{format_eta_seconds(remaining)} left",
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
        remaining_sum = sum(est for _, _, est in budgets[anchor_idx:])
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
            "estimated_remaining_sec": remaining_sum if state != "CANCELLED" else 0,
            "estimated_total_sec": estimated_total_sec,
            "eta_label": stage_label if state == "CANCELLED" else f"{stage_label} ({format_eta_seconds(remaining_sum)} left)",
            "scene_progress": scene_progress,
            "computed_at": ref_now.isoformat(),
            "steps": steps,
        }

    # Case 4: Active pipeline execution
    cur_idx = STAGE_INDEX_MAP.get(state, 0)
    cur_key, cur_label, cur_budget = budgets[cur_idx]
    next_label = budgets[cur_idx + 1][1] if cur_idx + 1 < len(budgets) else "Final Video Review"

    # Compute fraction within current stage honestly from scene completion or elapsed budget
    time_fraction = min(0.92, stage_elapsed_sec / max(1.0, float(cur_budget)))
    if cur_key == "MEDIA_GENERATION" and total_scenes > 0:
        scene_fraction = min(1.0, completed_scenes / float(total_scenes))
        stage_fraction = max(scene_fraction, min(0.92, time_fraction))
        cur_remaining = max(5, int(round((total_scenes - completed_scenes) * 25))) if completed_scenes < total_scenes else 5
    else:
        stage_fraction = time_fraction
        cur_remaining = max(3, int(round(cur_budget - stage_elapsed_sec)))

    future_budget = sum(est for _, _, est in budgets[cur_idx + 1 :])
    estimated_remaining_sec = max(3, cur_remaining + future_budget)

    completed_budget = sum(est for _, _, est in budgets[:cur_idx])
    raw_pct = ((completed_budget + cur_budget * stage_fraction) / max(1.0, float(estimated_total_sec))) * 100.0
    percent = min(99, max(2, int(round(raw_pct))))

    eta_label = (
        f"Finishing up ({format_eta_seconds(estimated_remaining_sec)})"
        if estimated_remaining_sec <= 6
        else f"{format_eta_seconds(estimated_remaining_sec)} left"
    )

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
        "estimated_remaining_sec": estimated_remaining_sec,
        "estimated_total_sec": estimated_total_sec,
        "eta_label": eta_label,
        "scene_progress": scene_progress,
        "computed_at": ref_now.isoformat(),
        "steps": steps,
    }
