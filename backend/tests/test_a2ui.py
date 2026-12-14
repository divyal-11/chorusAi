from app.a2ui import build_ui_card, format_ui_action_prompt
from app.schemas import ClientUiActionData, PersonaId, UiCardType


def test_build_ui_card_checklist_and_string_actions():
    card, err = build_ui_card(
        PersonaId.ATLAS,
        {
            "card_type": "checklist",
            "title": "Pre-Deploy Checks",
            "subtitle": "Run before pushing",
            "items": ["Set backend/.env keys", "Run pytest", "Build frontend"],
            "actions": ["Verify health endpoint"],
        },
    )
    assert err is None
    assert card is not None
    assert card.card_type == UiCardType.CHECKLIST
    assert card.persona_id == PersonaId.ATLAS
    assert card.card_id.startswith("card-")
    assert len(card.items) == 3
    assert len(card.actions) == 1
    assert card.actions[0].label == "Verify health endpoint"


def test_build_ui_card_rejects_empty_items():
    card, err = build_ui_card(
        PersonaId.NOVA,
        {"card_type": "info", "title": "Empty Card", "items": []},
    )
    assert card is None
    assert err is not None
    assert "Invalid UI card payload" in err


def test_build_ui_card_rejects_unknown_card_type():
    card, err = build_ui_card(
        PersonaId.SAGE,
        {"card_type": "video_wall", "title": "Invalid", "items": ["One"]},
    )
    assert card is None
    assert err is not None


def test_format_ui_action_prompt_button_and_checkbox():
    btn_prompt = format_ui_action_prompt(
        ClientUiActionData(
            card_id="card-123",
            card_title="Interview Prep",
            action_label="Give example",
            item_text="Explain STAR method",
        )
    )
    assert "Give example" in btn_prompt
    assert "Explain STAR method" in btn_prompt

    check_prompt = format_ui_action_prompt(
        ClientUiActionData(
            card_id="card-123",
            card_title="Pre-Deploy Checks",
            action_label="check_item",
            item_text="Run pytest",
            checked=True,
        )
    )
    assert "checked checklist item 'Run pytest'" in check_prompt
