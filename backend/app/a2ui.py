import uuid
from pydantic import ValidationError

from app.schemas import (
    ClientUiActionData,
    PersonaId,
    ShowUiCardArgs,
    UiCard,
    UiCardAction,
)


def build_ui_card(
    persona_id: PersonaId,
    raw_args: dict,
) -> tuple[UiCard | None, str | None]:
    """Validate LLM-provided card arguments and construct a typed UiCard."""
    normalized_actions = []
    for idx, act in enumerate(raw_args.get("actions") or []):
        if isinstance(act, str):
            normalized_actions.append(
                UiCardAction(id=f"act-{idx+1}", label=act[:60], prompt=act[:240])
            )
        elif isinstance(act, dict):
            normalized_actions.append(act)

    payload = {
        "card_type": raw_args.get("card_type", "info"),
        "title": raw_args.get("title", ""),
        "subtitle": raw_args.get("subtitle", ""),
        "items": raw_args.get("items") or [],
        "actions": normalized_actions,
    }
    try:
        validated = ShowUiCardArgs.model_validate(payload)
    except ValidationError as exc:
        return None, f"Invalid UI card payload: {exc.errors()[0]['msg']}"

    card = UiCard(
        card_id=f"card-{uuid.uuid4().hex[:8]}",
        persona_id=persona_id,
        **validated.model_dump(),
    )
    return card, None


def format_ui_action_prompt(action: ClientUiActionData) -> str:
    """Convert a frontend card click or checkbox toggle into agent context."""
    title_part = f" on card '{action.card_title}'" if action.card_title else ""
    if action.checked is not None and action.item_text:
        state = "checked" if action.checked else "unchecked"
        return (
            f"The user {state} checklist item '{action.item_text}'{title_part}. "
            "Acknowledge briefly and offer the next helpful tip."
        )
    detail = f" ({action.item_text})" if action.item_text else ""
    return (
        f"The user clicked UI action '{action.action_label}'{detail}{title_part}. "
        "Respond directly to that selection in 1 to 2 concise spoken sentences."
    )
