from typing import TypedDict
from pydantic import ValidationError
from langgraph.graph import END, START, StateGraph

from app.personas import get_persona, to_persona_summary
from app.schemas import HandoffResult, PersonaId, TransferPersonaArgs


class OrchestrationState(TypedDict, total=False):
    current_persona: PersonaId
    requested_persona: str
    reason: str
    handoff_summary: str
    validated_args: TransferPersonaArgs | None
    handoff_result: HandoffResult | None
    error: str | None


def _validate_handoff_node(state: OrchestrationState) -> OrchestrationState:
    try:
        args = TransferPersonaArgs(
            target_persona=state.get("requested_persona", ""),  # type: ignore[arg-type]
            reason=state.get("reason", ""),
            handoff_summary=state.get("handoff_summary", ""),
        )
    except ValidationError as exc:
        return {"validated_args": None, "error": f"Invalid handoff request: {exc.errors()[0]['msg']}"}

    current_id = state["current_persona"]
    if args.target_persona == current_id:
        return {
            "validated_args": None,
            "error": f"Already speaking as {current_id.value}.",
        }

    return {"validated_args": args, "error": None}


def _route_after_validation(state: OrchestrationState) -> str:
    if state.get("validated_args") is not None and not state.get("error"):
        return "execute_handoff"
    return "fallback_current"


def _execute_handoff_node(state: OrchestrationState) -> OrchestrationState:
    args = state["validated_args"]
    assert args is not None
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
    return {
        "handoff_result": HandoffResult(
            success=True,
            active_persona=to_persona_summary(next_persona),
            handoff_prompt=handoff_prompt,
            metadata={"previous_persona": state["current_persona"].value},
        )
    }


def _fallback_current_node(state: OrchestrationState) -> OrchestrationState:
    current = get_persona(state["current_persona"])
    err = state.get("error") or "Unable to switch persona."
    return {
        "handoff_result": HandoffResult(
            success=False,
            active_persona=to_persona_summary(current),
            handoff_prompt=f"Continue assisting as {current.name}. Note: {err}",
            error=err,
        )
    }


def build_handoff_graph():
    graph = StateGraph(OrchestrationState)
    graph.add_node("validate_handoff", _validate_handoff_node)
    graph.add_node("execute_handoff", _execute_handoff_node)
    graph.add_node("fallback_current", _fallback_current_node)

    graph.add_edge(START, "validate_handoff")
    graph.add_conditional_edges(
        "validate_handoff",
        _route_after_validation,
        {
            "execute_handoff": "execute_handoff",
            "fallback_current": "fallback_current",
        },
    )
    graph.add_edge("execute_handoff", END)
    graph.add_edge("fallback_current", END)
    return graph.compile()


handoff_graph = build_handoff_graph()


def run_persona_handoff(
    current_persona: PersonaId,
    target_persona: str,
    reason: str,
    handoff_summary: str = "",
) -> HandoffResult:
    """Execute the LangGraph stateful handoff workflow with Pydantic validation."""
    final_state = handoff_graph.invoke(
        {
            "current_persona": current_persona,
            "requested_persona": target_persona,
            "reason": reason,
            "handoff_summary": handoff_summary,
        }
    )
    result = final_state.get("handoff_result")
    assert result is not None
    return result
