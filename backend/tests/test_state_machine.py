"""Production state machine transition and validation tests."""

import pytest

from app.core.exceptions import InvalidTransitionError
from app.core.state_machine import ProductionState, validate_transition


def test_valid_linear_progression():
    states = [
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
        ProductionState.PUBLISHED,
    ]
    for curr, nxt in zip(states, states[1:]):
        assert validate_transition(curr, nxt) == nxt


def test_illegal_jump_to_published_rejected():
    with pytest.raises(InvalidTransitionError):
        validate_transition(ProductionState.AWAITING_PRODUCTION_APPROVAL, ProductionState.PUBLISHED)

    with pytest.raises(InvalidTransitionError):
        validate_transition(ProductionState.IDEA_CREATED, ProductionState.APPROVED_FOR_UPLOAD)


def test_recovery_from_failed_or_budget_exceeded():
    assert validate_transition(ProductionState.FAILED, ProductionState.MEDIA_GENERATION) == ProductionState.MEDIA_GENERATION
    assert validate_transition(ProductionState.BUDGET_EXCEEDED, ProductionState.AUDIO_PRODUCTION) == ProductionState.AUDIO_PRODUCTION
