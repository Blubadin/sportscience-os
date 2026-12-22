from fastapi import HTTPException, status

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"SUBMITTED"},
    "SUBMITTED": {"AI_PROCESSED", "DIETITIAN_REVIEW"},
    "AI_PROCESSED": {"NEEDS_CLARIFICATION", "DIETITIAN_REVIEW"},
    "NEEDS_CLARIFICATION": {"DIETITIAN_REVIEW"},
    "DIETITIAN_REVIEW": {"FEEDBACK_SENT"},
    "FEEDBACK_SENT": {"ATHLETE_ACKNOWLEDGED"},
    "ATHLETE_ACKNOWLEDGED": set(),
}


def assert_transition_allowed(current_status: str, target_status: str) -> None:
    """Enforce strict FoodLog workflow state machine, returning 409 on invalid jumps."""
    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Invalid food log state transition: '{current_status}' -> '{target_status}'. "
                f"Allowed next states: {sorted(allowed)}"
            ),
        )
