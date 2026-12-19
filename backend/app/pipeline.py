import asyncio
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger
from pydantic import ValidationError

from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transports.websocket.fastapi import (
    FastAPIWebsocketParams,
    FastAPIWebsocketTransport,
)

from app.a2ui import build_ui_card, format_ui_action_prompt
from app.config import Settings
from app.handoff import run_persona_handoff
from app.latency import LatencyTrackerProcessor
from app.personas import DEFAULT_PERSONA_ID, get_persona, to_persona_summary
from app.rag import get_knowledge_store
from app.schemas import (
    ClientSwitchPersonaData,
    ClientUiActionData,
    LatencyEvent,
    PersonaId,
    PersonaSwitchedEvent,
    RagQueryArgs,
    SentimentUpdatedEvent,
    UiCardEvent,
    UiCardType,
    WebSearchArgs,
)
from app.sentiment import SentimentProcessor
from app.tts import build_tts_service, build_tts_update_frame
from app.web_search import run_web_search


def _current_ist_label() -> str:
    try:
        tz = ZoneInfo("Asia/Kolkata")
    except Exception:
        tz = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(tz).strftime("%A, %B %d, %Y %I:%M %p IST")


_GREETING_ANGLES = (
    "Keep it warm and super casual, ending with one light question.",
    "Match the current time of day naturally and invite whatever is on their mind.",
    "Start with a crisp, upbeat one-liner and jump straight into asking how you can help.",
    "Lead with relaxed, lightly witty energy and keep the invite short.",
    "Open calmly like a trusted partner checking in before a session.",
    "Keep it punchy and curious—greet them briefly and ask what they want to tackle first.",
)


def _build_tools() -> ToolsSchema:
    transfer_schema = FunctionSchema(
        name="transfer_to_persona",
        description=(
            "Transfer the live voice conversation to another ChorusAI specialist persona. "
            "Available personas: kabir (Laid-Back Hinglish Dost), aria (Devil's Advocate & Debate Partner), "
            "joe (Senior Code & AI Architect), sam (Fitness, Health & Mindset Coach)."
        ),
        properties={
            "target_persona": {
                "type": "string",
                "enum": [p.value for p in PersonaId],
                "description": "ID of the persona to transfer to.",
            },
            "reason": {
                "type": "string",
                "description": "Short reason for switching personas.",
            },
            "handoff_summary": {
                "type": "string",
                "description": "Brief summary of what the user was discussing.",
            },
        },
        required=["target_persona", "reason"],
    )

    rag_schema = FunctionSchema(
        name="search_knowledge",
        description=(
            "Search ChorusAI's embedded ChromaDB knowledge base for factual details about "
            "ChorusAI architecture, voice pipelines, WebSockets, Pydantic, RAG, sentiment, "
            "interview prep (STAR), or Python asyncio."
        ),
        properties={
            "query": {
                "type": "string",
                "description": "Natural-language search query.",
            },
            "top_k": {
                "type": "integer",
                "description": "Number of top matching chunks to return (1 to 5).",
            },
        },
        required=["query"],
    )

    ui_card_schema = FunctionSchema(
        name="show_ui_card",
        description=(
            "Display an interactive visual card in the user's React interface alongside your spoken reply. "
            "Use card_type='checklist' for action items, 'steps' for ordered walkthroughs, or 'info' for summaries."
        ),
        properties={
            "card_type": {
                "type": "string",
                "enum": [t.value for t in UiCardType],
                "description": "Visual card layout: info, checklist, or steps.",
            },
            "title": {
                "type": "string",
                "description": "Short card title.",
            },
            "subtitle": {
                "type": "string",
                "description": "Optional short subtitle.",
            },
            "items": {
                "type": "array",
                "items": {"type": "string"},
                "description": "1 to 8 concise items or steps to render in the card.",
            },
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "label": {"type": "string"},
                        "prompt": {"type": "string"},
                    },
                    "required": ["id", "label"],
                },
                "description": "Optional clickable quick-action buttons on the card.",
            },
        },
        required=["card_type", "title", "items"],
    )

    web_search_schema = FunctionSchema(
        name="web_search",
        description=(
            "Search the live web (DuckDuckGo) for current, real-time, or date-sensitive information "
            "such as today's cricket match schedule, live scores, recent news, weather, or prices."
        ),
        properties={
            "query": {
                "type": "string",
                "description": "Specific search query (include the current date for today's events).",
            },
            "max_results": {
                "type": "integer",
                "description": "Number of search results to return (1 to 8).",
            },
            "topic": {
                "type": "string",
                "enum": ["general", "news"],
                "description": "Use 'news' for breaking headlines, today's updates, or recent events; 'general' for schedules, scores, weather, or facts.",
            },
        },
        required=["query"],
    )

    return ToolsSchema(
        standard_tools=[transfer_schema, rag_schema, ui_card_schema, web_search_schema]
    )


async def run_voice_session(
    websocket: WebSocket,
    settings: Settings,
    initial_persona_id: str | None = None,
) -> None:
    """Run a single real-time Pipecat multi-persona voice session."""
    if initial_persona_id:
        try:
            active_persona = get_persona(initial_persona_id)
        except ValueError:
            logger.warning(
                f"Unknown initial persona '{initial_persona_id}'; defaulting to {DEFAULT_PERSONA_ID.value}"
            )
            active_persona = get_persona(DEFAULT_PERSONA_ID)
    else:
        active_persona = get_persona(DEFAULT_PERSONA_ID)
    latest_tone_guidance = ""

    transport = FastAPIWebsocketTransport(
        websocket=websocket,
        params=FastAPIWebsocketParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_in_sample_rate=16000,
            audio_out_sample_rate=16000,
            add_wav_header=False,
            serializer=ProtobufFrameSerializer(),
        ),
    )

    stt = DeepgramSTTService(
        api_key=settings.deepgram_api_key,
        sample_rate=16000,
        settings=DeepgramSTTService.Settings(language="multi"),
    )
    llm = GroqLLMService(
        api_key=settings.groq_api_key,
        settings=GroqLLMService.Settings(
            model=settings.groq_model,
            temperature=0.8,
        ),
    )
    tts = build_tts_service(settings, active_persona)

    context = LLMContext(
        messages=[
            {
                "role": "system",
                "content": f"{active_persona.system_prompt}\n\nCurrent date and time: {_current_ist_label()}",
            }
        ],
        tools=_build_tools(),
    )
    context_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(),
        ),
    )

    task_holder: dict[str, PipelineTask | None] = {"task": None}

    async def send_ui_event(payload: dict) -> None:
        current_task = task_holder["task"]
        if current_task and current_task.rtvi:
            await current_task.rtvi.send_server_message(payload)

    def sync_system_prompt() -> None:
        tone_suffix = (
            f"\n\nCurrent user tone guidance: {latest_tone_guidance}"
            if latest_tone_guidance
            else ""
        )
        full_prompt = (
            f"{active_persona.system_prompt}"
            f"\n\nCurrent date and time: {_current_ist_label()}"
            f"{tone_suffix}"
        )
        messages = list(context.get_messages())
        if messages and messages[0].get("role") == "system":
            messages[0] = {"role": "system", "content": full_prompt}
        else:
            messages.insert(0, {"role": "system", "content": full_prompt})
        context.set_messages(messages)

    async def on_latency_metric(event: LatencyEvent) -> None:
        await send_ui_event(event.model_dump(mode="json"))

    async def on_sentiment(event: SentimentUpdatedEvent) -> None:
        nonlocal latest_tone_guidance
        latest_tone_guidance = event.sentiment.tone_guidance
        sync_system_prompt()
        await send_ui_event(event.model_dump(mode="json"))

    latency_tracker = LatencyTrackerProcessor(on_metric=on_latency_metric)
    sentiment_processor = SentimentProcessor(on_sentiment=on_sentiment)

    async def apply_persona_switch(
        target_persona: str,
        reason: str,
        handoff_summary: str = "",
    ):
        nonlocal active_persona
        previous_id = active_persona.id
        result = run_persona_handoff(
            current_persona=active_persona.id,
            target_persona=target_persona,
            reason=reason,
            handoff_summary=handoff_summary,
        )
        if result.success:
            next_persona = get_persona(result.active_persona.id)
            active_persona = next_persona
            sync_system_prompt()

            current_task = task_holder["task"]
            if current_task:
                await current_task.queue_frames(
                    [build_tts_update_frame(settings, next_persona)]
                )

            event = PersonaSwitchedEvent(
                persona=result.active_persona,
                previous_persona_id=previous_id,
                reason=reason,
            )
            await send_ui_event(event.model_dump(mode="json"))
            logger.info(f"Switched persona: {previous_id.value} -> {next_persona.id.value}")
        return result

    async def handle_transfer_tool(params: FunctionCallParams) -> None:
        target = str(params.arguments.get("target_persona", ""))
        reason = str(params.arguments.get("reason", "User request"))
        summary = str(params.arguments.get("handoff_summary", ""))
        result = await apply_persona_switch(target, reason, summary)
        await params.result_callback(
            {
                "success": result.success,
                "active_persona": result.active_persona.model_dump(mode="json"),
                "instruction": result.handoff_prompt,
                "error": result.error,
            }
        )

    async def handle_rag_tool(params: FunctionCallParams) -> None:
        try:
            args = RagQueryArgs(
                query=str(params.arguments.get("query", "")),
                top_k=int(params.arguments.get("top_k", 3)),
            )
        except (ValidationError, ValueError, TypeError) as exc:
            await params.result_callback({"success": False, "error": str(exc), "chunks": []})
            return

        store = get_knowledge_store()
        rag_result = await asyncio.to_thread(store.search, args.query, args.top_k)
        await params.result_callback(
            {
                "success": True,
                "query": rag_result.query,
                "elapsed_ms": rag_result.elapsed_ms,
                "chunks": [c.model_dump(mode="json") for c in rag_result.chunks],
            }
        )

    async def handle_ui_card_tool(params: FunctionCallParams) -> None:
        card, err = build_ui_card(active_persona.id, dict(params.arguments))
        if err or card is None:
            await params.result_callback({"success": False, "error": err})
            return
        await send_ui_event(UiCardEvent(card=card).model_dump(mode="json"))
        await params.result_callback(
            {
                "success": True,
                "card_id": card.card_id,
                "title": card.title,
                "card_type": card.card_type.value,
            }
        )

    async def handle_web_search_tool(params: FunctionCallParams) -> None:
        try:
            args = WebSearchArgs(
                query=str(params.arguments.get("query", "")),
                max_results=int(params.arguments.get("max_results", 5)),
                topic=str(params.arguments.get("topic", "general")),
            )
        except (ValidationError, ValueError, TypeError) as exc:
            await params.result_callback({"success": False, "error": str(exc), "items": []})
            return

        result = await asyncio.to_thread(
            run_web_search,
            args.query,
            args.max_results,
            settings.tavily_api_key,
            args.topic,
        )
        await params.result_callback(
            {
                "success": result.error is None,
                "provider": result.provider,
                "query": result.query,
                "elapsed_ms": result.elapsed_ms,
                "error": result.error,
                "answer": result.answer,
                "items": [item.model_dump(mode="json") for item in result.items],
                "instruction": (
                    "Summarize ONLY facts, teams, scores, times, and venues that explicitly appear in 'answer' or 'items' "
                    "in 1 to 3 concise spoken sentences. Never invent or guess missing match details. "
                    "Do not call web_search again for this same turn; if exact live scores are missing, say so plainly."
                ),
            }
        )

    llm.register_function("transfer_to_persona", handle_transfer_tool)
    llm.register_function("search_knowledge", handle_rag_tool)
    llm.register_function("show_ui_card", handle_ui_card_tool)
    llm.register_function("web_search", handle_web_search_tool)

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            sentiment_processor,
            context_aggregator.user(),
            llm,
            tts,
            latency_tracker,
            transport.output(),
            context_aggregator.assistant(),
        ]
    )

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            audio_in_sample_rate=16000,
            audio_out_sample_rate=16000,
            enable_metrics=True,
        ),
    )
    task_holder["task"] = task

    if task.rtvi:
        @task.rtvi.event_handler("on_client_ready")
        async def on_client_ready(rtvi):
            logger.info("Client ready — syncing initial persona and triggering greeting")
            await send_ui_event(
                PersonaSwitchedEvent(
                    persona=to_persona_summary(active_persona),
                    previous_persona_id=None,
                    reason="Session started",
                ).model_dump(mode="json")
            )
            angle = random.choice(_GREETING_ANGLES)
            context.add_message(
                {
                    "role": "system",
                    "content": (
                        f"Open this new call naturally as {active_persona.name} ({active_persona.role}) "
                        f"in 1 to 2 short spoken sentences. {angle} "
                        f"Current time: {_current_ist_label()}. "
                        "Improvise a fresh, human greeting—do NOT copy the example verbatim. "
                        f"Example vibe only: \"{active_persona.greeting}\""
                    ),
                }
            )
            await task.queue_frames([LLMRunFrame()])

        @task.rtvi.event_handler("on_client_message")
        async def on_client_message(rtvi, message):
            if message.type == "switch_persona":
                try:
                    payload = ClientSwitchPersonaData.model_validate(message.data or {})
                except ValidationError as exc:
                    logger.warning(f"Invalid switch_persona message: {exc}")
                    return
                result = await apply_persona_switch(
                    target_persona=payload.persona_id.value,
                    reason="User selected persona from UI",
                    handoff_summary="User clicked persona selector in interface",
                )
                if result.success:
                    context.add_message({"role": "system", "content": result.handoff_prompt})
                    await task.queue_frames([LLMRunFrame()])
            elif message.type == "ui_action":
                try:
                    action = ClientUiActionData.model_validate(message.data or {})
                except ValidationError as exc:
                    logger.warning(f"Invalid ui_action message: {exc}")
                    return
                context.add_message(
                    {"role": "system", "content": format_ui_action_prompt(action)}
                )
                await task.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport_obj, ws):
        logger.info("WebSocket client disconnected — cancelling pipeline task")
        await task.cancel()

    runner = PipelineRunner(handle_sigint=False)
    try:
        await runner.run(task)
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected cleanly")
    except Exception as exc:
        logger.exception(f"Voice pipeline error: {exc}")
        await task.cancel()
