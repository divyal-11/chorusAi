from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger
from pydantic import ValidationError

from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import LLMRunFrame, TTSUpdateSettingsFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.cartesia.tts import CartesiaTTSSettings, CartesiaTTSService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transports.websocket.fastapi import (
    FastAPIWebsocketParams,
    FastAPIWebsocketTransport,
)

from app.agent_graph import run_persona_handoff
from app.config import Settings
from app.latency import LatencyTrackerProcessor
from app.personas import DEFAULT_PERSONA_ID, get_persona, to_persona_summary
from app.schemas import (
    ClientSwitchPersonaData,
    LatencyEvent,
    PersonaId,
    PersonaSwitchedEvent,
)


def _build_transfer_tool() -> ToolsSchema:
    transfer_schema = FunctionSchema(
        name="transfer_to_persona",
        description=(
            "Transfer the live voice conversation to another ChorusAI specialist persona. "
            "Available personas: nova (General Coordinator), atlas (Systems & Code Architect), "
            "sage (Career & Interview Coach), spark (Creative & Study Guide)."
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
    return ToolsSchema(standard_tools=[transfer_schema])


async def run_voice_session(websocket: WebSocket, settings: Settings) -> None:
    """Run a single real-time Pipecat + LangGraph multi-persona voice session."""
    active_persona = get_persona(DEFAULT_PERSONA_ID)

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
    )
    llm = GroqLLMService(
        api_key=settings.groq_api_key,
        model=settings.groq_model,
    )
    tts = CartesiaTTSService(
        api_key=settings.cartesia_api_key,
        voice_id=active_persona.voice_id,
        sample_rate=16000,
    )

    context = LLMContext(
        messages=[{"role": "system", "content": active_persona.system_prompt}],
        tools=_build_transfer_tool(),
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

    async def on_latency_metric(event: LatencyEvent) -> None:
        await send_ui_event(event.model_dump(mode="json"))

    latency_tracker = LatencyTrackerProcessor(on_metric=on_latency_metric)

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
            messages = list(context.get_messages())
            if messages and messages[0].get("role") == "system":
                messages[0] = {"role": "system", "content": next_persona.system_prompt}
            else:
                messages.insert(0, {"role": "system", "content": next_persona.system_prompt})
            context.set_messages(messages)

            current_task = task_holder["task"]
            if current_task:
                await current_task.queue_frames(
                    [
                        TTSUpdateSettingsFrame(
                            delta=CartesiaTTSSettings(voice=next_persona.voice_id)
                        )
                    ]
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

    llm.register_function("transfer_to_persona", handle_transfer_tool)

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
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
            context.add_message(
                {
                    "role": "system",
                    "content": f"Greet the user using this tone: {active_persona.greeting}",
                }
            )
            await task.queue_frames([LLMRunFrame()])

        @task.rtvi.event_handler("on_client_message")
        async def on_client_message(rtvi, message):
            if message.type != "switch_persona":
                return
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
