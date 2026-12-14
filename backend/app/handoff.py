from pydantic import ValidationError

from app.personas import get_persona, to_persona_summary
from app.schemas import HandoffResult, PersonaId, TransferPersonaArgs


def run_persona_handoff(
    current_persona: PersonaId,
    target_persona: str,
    reason: str,
    handoff_summary: str = "",
) -> HandoffResult:
    """Validate and execute a live persona handoff using Pydantic."""
    current = get_persona(current_persona)

    try:
        args = TransferPersonaArgs(
            target_persona=target_persona,  # type: ignore[arg-type]
            reason=reason,
            handoff_summary=handoff_summary,
        )
    except ValidationError as exc:
        err = f"Invalid handoff request: {exc.errors()[0]['msg']}"
        return HandoffResult(
            success=False,
            active_persona=to_persona_summary(current),
            handoff_prompt=f"Continue assisting as {current.name}. Note: {err}",
            error=err,
        )

    if args.target_persona == current_persona:
        err = f"Already speaking as {current_persona.value}."
        return HandoffResult(
            success=False,
            active_persona=to_persona_summary(current),
            handoff_prompt=f"Continue assisting as {current.name}. Note: {err}",
            error=err,
        )

    next_persona = get_persona(args.target_persona)
    summary_clause = (
        f" Context from the previous specialist: {args.handoff_summary}."
        if args.handoff_summary
        else ""
    )
    handoff_prompt = (
        f"You have just taken over the call as {next_persona.name} ({next_persona.role}). "
        f"Handoff reason: {args.reason}.{summary_clause} "
        "Acknowledge the handoff briefly in one natural sentence and address the user's request right away."
    )
    return HandoffResult(
        success=True,
        active_persona=to_persona_summary(next_persona),
        handoff_prompt=handoff_prompt,
        metadata={"previous_persona": current_persona.value},
    )
