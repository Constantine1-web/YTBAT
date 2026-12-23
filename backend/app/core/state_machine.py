"""Deterministic production state machine with validated transitions."""

from enum import StrEnum

from app.core.exceptions import InvalidTransitionError


class ProductionState(StrEnum):
    """Canonical lifecycle states for a YouTube Short production."""

    IDEA_CREATED = "IDEA_CREATED"
    RESEARCHING = "RESEARCHING"
    EDITORIAL_EVALUATION = "EDITORIAL_EVALUATION"
    SCRIPT_DEVELOPMENT = "SCRIPT_DEVELOPMENT"
    STORYBOARD_GENERATION = "STORYBOARD_GENERATION"
    MEDIA_GENERATION = "MEDIA_GENERATION"
    AUDIO_PRODUCTION = "AUDIO_PRODUCTION"
    VIDEO_EDITING = "VIDEO_EDITING"
    QUALITY_ASSURANCE = "QUALITY_ASSURANCE"
    AWAITING_PRODUCTION_APPROVAL = "AWAITING_PRODUCTION_APPROVAL"
    APPROVED_FOR_UPLOAD = "APPROVED_FOR_UPLOAD"
    UPLOADED_AS_PRIVATE = "UPLOADED_AS_PRIVATE"
    YOUTUBE_PROCESSING = "YOUTUBE_PROCESSING"
    AWAITING_PUBLICATION_APPROVAL = "AWAITING_PUBLICATION_APPROVAL"
    PUBLICATION_APPROVED = "PUBLICATION_APPROVED"
    SCHEDULED = "SCHEDULED"
    PUBLISHED = "PUBLISHED"

    # Control / exception states
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    PAUSED = "PAUSED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    AWAITING_OWNER_ACTION = "AWAITING_OWNER_ACTION"


CONTROL_STATES = {
    ProductionState.CANCELLED,
    ProductionState.FAILED,
    ProductionState.PAUSED,
    ProductionState.BUDGET_EXCEEDED,
    ProductionState.AWAITING_OWNER_ACTION,
}

PIPELINE_STATES = {
    ProductionState.IDEA_CREATED,
    ProductionState.RESEARCHING,
    ProductionState.EDITORIAL_EVALUATION,
    ProductionState.SCRIPT_DEVELOPMENT,
    ProductionState.STORYBOARD_GENERATION,
    ProductionState.MEDIA_GENERATION,
    ProductionState.AUDIO_PRODUCTION,
    ProductionState.VIDEO_EDITING,
    ProductionState.QUALITY_ASSURANCE,
    ProductionState.AWAITING_PRODUCTION_APPROVAL,
    ProductionState.APPROVED_FOR_UPLOAD,
    ProductionState.UPLOADED_AS_PRIVATE,
    ProductionState.YOUTUBE_PROCESSING,
    ProductionState.AWAITING_PUBLICATION_APPROVAL,
    ProductionState.PUBLICATION_APPROVED,
}

# Explicit deterministic transition table
ALLOWED_TRANSITIONS: dict[ProductionState, set[ProductionState]] = {
    ProductionState.IDEA_CREATED: {ProductionState.RESEARCHING} | CONTROL_STATES,
    ProductionState.RESEARCHING: {ProductionState.EDITORIAL_EVALUATION} | CONTROL_STATES,
    ProductionState.EDITORIAL_EVALUATION: {ProductionState.SCRIPT_DEVELOPMENT} | CONTROL_STATES,
    ProductionState.SCRIPT_DEVELOPMENT: {ProductionState.STORYBOARD_GENERATION} | CONTROL_STATES,
    ProductionState.STORYBOARD_GENERATION: {ProductionState.MEDIA_GENERATION} | CONTROL_STATES,
    ProductionState.MEDIA_GENERATION: {ProductionState.AUDIO_PRODUCTION} | CONTROL_STATES,
    ProductionState.AUDIO_PRODUCTION: {ProductionState.VIDEO_EDITING} | CONTROL_STATES,
    ProductionState.VIDEO_EDITING: {ProductionState.QUALITY_ASSURANCE} | CONTROL_STATES,
    ProductionState.QUALITY_ASSURANCE: {ProductionState.AWAITING_PRODUCTION_APPROVAL} | CONTROL_STATES,
    ProductionState.AWAITING_PRODUCTION_APPROVAL: {
        ProductionState.APPROVED_FOR_UPLOAD,
        ProductionState.SCRIPT_DEVELOPMENT,
        ProductionState.STORYBOARD_GENERATION,
        ProductionState.MEDIA_GENERATION,
        ProductionState.AUDIO_PRODUCTION,
        ProductionState.VIDEO_EDITING,
    }
    | CONTROL_STATES,
    ProductionState.APPROVED_FOR_UPLOAD: {ProductionState.UPLOADED_AS_PRIVATE} | CONTROL_STATES,
    ProductionState.UPLOADED_AS_PRIVATE: {ProductionState.YOUTUBE_PROCESSING} | CONTROL_STATES,
    ProductionState.YOUTUBE_PROCESSING: {ProductionState.AWAITING_PUBLICATION_APPROVAL} | CONTROL_STATES,
    ProductionState.AWAITING_PUBLICATION_APPROVAL: {ProductionState.PUBLICATION_APPROVED} | CONTROL_STATES,
    ProductionState.PUBLICATION_APPROVED: {ProductionState.PUBLISHED, ProductionState.SCHEDULED} | CONTROL_STATES,
    ProductionState.SCHEDULED: {ProductionState.PUBLISHED} | CONTROL_STATES,
    ProductionState.PUBLISHED: set(),
    ProductionState.CANCELLED: set(),
    # Recovery transitions from interrupted/paused/blocked states back into pipeline stages
    ProductionState.FAILED: PIPELINE_STATES | {ProductionState.CANCELLED},
    ProductionState.PAUSED: PIPELINE_STATES | {ProductionState.CANCELLED},
    ProductionState.BUDGET_EXCEEDED: PIPELINE_STATES | {ProductionState.CANCELLED},
    ProductionState.AWAITING_OWNER_ACTION: PIPELINE_STATES | {ProductionState.CANCELLED},
}


def validate_transition(current: str | ProductionState, target: str | ProductionState) -> ProductionState:
    """Validate and return the target ProductionState or raise InvalidTransitionError."""
    curr_state = ProductionState(current)
    tgt_state = ProductionState(target)
    if curr_state == tgt_state:
        return tgt_state
    allowed = ALLOWED_TRANSITIONS.get(curr_state, set())
    if tgt_state not in allowed:
        raise InvalidTransitionError(curr_state.value, tgt_state.value)
    return tgt_state
