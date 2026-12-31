"""Extracted route module: openai_compat (GENESIS G4 monolith split)."""

from __future__ import annotations

from typing import Any

import backend.api as _api

from backend.routes.mission_runner import _new_task_id  # noqa: E402
from backend.api import (  # noqa: E402
    BaseModel,
    ConfigDict,
    Field,
    JSONResponse,
    OptimizationPolicy,
    Optional,
    Request,
    RoutingRuntimeError,
    RoutingStrategy,
    StreamingResponse,
    asyncio,
    json,
    logger,
    model_validator,
    os,
    time,
)

class OpenAIChatCompletionPayload(BaseModel):
    """Supported, bounded subset of the OpenAI chat-completions request."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=256)
    messages: list[dict[str, Any]] = Field(min_length=1, max_length=1024)
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    top_p: Optional[float] = Field(default=None, ge=0, le=1)
    max_tokens: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    max_completion_tokens: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    stop: Any = None
    tools: Optional[list[dict[str, Any]]] = Field(default=None, max_length=128)
    tool_choice: Any = None
    response_format: Optional[dict[str, Any]] = None
    seed: Optional[int] = None
    user: Optional[str] = Field(default=None, max_length=256)
    n: int = Field(default=1, ge=1, le=1)
    stream: bool = False
    stream_options: Optional[dict[str, Any]] = None

    @model_validator(mode="after")
    def validate_protocol_shape(self):
        if self.max_tokens is not None and self.max_completion_tokens is not None:
            raise ValueError("max_tokens and max_completion_tokens are mutually exclusive")
        allowed_roles = {"system", "developer", "user", "assistant", "tool", "function"}
        for message in self.messages:
            if not isinstance(message, dict) or message.get("role") not in allowed_roles:
                raise ValueError("every message requires a supported role")
        encoded = json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        if len(encoded) > 1_048_576:
            raise ValueError("chat completion request exceeds 1 MiB")
        return self


def _openai_gateway():
    return _api.get_executor("openai-compatible").llm_gateway


def _tool_optimization_policy(request: Request) -> tuple[str, OptimizationPolicy]:
    requested = request.headers.get("x-pineal-tool-optimization")
    mode = (requested or os.getenv("PINEAL_TOOL_OPTIMIZATION", "disabled")).strip().lower()
    if mode in {"disabled", "off", "none"}:
        return "disabled", OptimizationPolicy()
    if mode == "safe":
        return "safe", OptimizationPolicy(enabled=True)
    if mode == "lossy":
        return "lossy", OptimizationPolicy(
            enabled=True,
            engine_ids=(
                "strip-ansi",
                "compact-json",
                "collapse-repeated-lines",
                "head-tail",
            ),
            allow_lossy=True,
        )
    raise ValueError("tool optimization mode must be disabled, safe, or lossy")


def _routing_strategy(request: Request) -> RoutingStrategy:
    requested = request.headers.get("x-pineal-routing-strategy")
    value = (requested or os.getenv("PINEAL_ROUTING_STRATEGY", "auto")).strip().lower()
    try:
        return RoutingStrategy(value)
    except ValueError as exc:
        raise ValueError("unknown Pineal routing strategy") from exc


async def openai_models():
    gateway = _api._openai_gateway()
    now = int(time.time())
    models: dict[str, str] = {}
    routed = _api.app.state.openai_router
    if _api.app.state.llm_backend_mode == "unified" and routed is not None:
        models.update({
            model_id: "pineal-router"
            for model_id in routed.executable_models(gateway)
        })
    else:
        cloud_enabled = gateway.client is not None and (
            os.getenv("LIVE_LLM_E2E") == "1" or gateway.live_unlocked
        )
        if cloud_enabled:
            models.update({model_id: "openrouter" for model_id in gateway.MODEL_PRICING})
        if gateway.use_local and gateway.local_client is not None:
            models[gateway.local_model] = "local"
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": now,
                "owned_by": owner,
            }
            for model_id, owner in sorted(models.items())
        ],
    }


def _stream_chunk_dict(chunk: Any) -> dict[str, Any]:
    if hasattr(chunk, "model_dump"):
        value = chunk.model_dump(mode="json", exclude_none=True)
    elif isinstance(chunk, dict):
        value = chunk
    else:
        raise ValueError("invalid upstream stream chunk")
    if not isinstance(value, dict):
        raise ValueError("invalid upstream stream chunk")
    return value


def _openai_streaming_response(
    routed_stream,
    *,
    call_ids: tuple[str, ...],
    optimization_mode: str,
    optimization_bytes_saved: int,
    optimization_lossy: bool,
) -> StreamingResponse:
    async def event_source():
        chunks = routed_stream.stream.chunks
        try:
            async for chunk in chunks:
                data = json.dumps(
                    _stream_chunk_dict(chunk),
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                yield f"data: {data}\n\n"
        except asyncio.CancelledError:
            raise
        except Exception:
            error = _api._openai_error(
                "The selected provider stream was interrupted after output began",
                "server_error",
                "stream_interrupted",
            )
            yield "data: " + json.dumps(error, separators=(",", ":")) + "\n\n"
        finally:
            # [AUDIT] Üretici (HTTP connection pool / websocket) kapanmazsa
            # her istekte bir bağlantı sızar; aclose() idiomatic kapanış.
            aclose = getattr(chunks, "aclose", None)
            if aclose is not None:
                try:
                    await aclose()
                except Exception as exc:
                    logger.warning(
                        "[event_source] beklenmeyen hata (Exception) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
                    )
        yield "data: [DONE]\n\n"

    plan = routed_stream.plan
    headers = {
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
        "X-Pineal-Call-ID": routed_stream.stream.call_id,
        "X-Pineal-Call-IDs": ",".join(call_ids),
        "X-Pineal-Route-ID": plan.route_id,
        "X-Pineal-Route-Mode": plan.mode.value,
        "X-Pineal-Routing-Strategy": plan.strategy.value,
        "X-Pineal-Optimization-Mode": optimization_mode,
        "X-Pineal-Optimization-Bytes-Saved": str(optimization_bytes_saved),
        "X-Pineal-Optimization-Lossy": str(optimization_lossy).lower(),
    }
    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers=headers,
    )


async def openai_chat_completions(payload: OpenAIChatCompletionPayload, request: Request):
    from agent_core.services.llm_gateway import SpendCapExceeded

    if payload.stream and _api.app.state.llm_backend_mode != "unified":
        return JSONResponse(
            _api._openai_error(
                "Streaming requires PINEAL_LLM_BACKEND=unified",
                "invalid_request_error",
                "streaming_requires_unified_backend",
                "stream",
            ),
            status_code=400,
        )
    if payload.stream and payload.tools:
        return JSONResponse(
            _api._openai_error(
                "Streaming tool calls are not enabled",
                "invalid_request_error",
                "streaming_tools_not_supported",
                "tools",
            ),
            status_code=400,
        )

    try:
        optimization_mode, optimization_policy = _tool_optimization_policy(request)
    except ValueError as exc:
        return JSONResponse(
            _api._openai_error(
                str(exc),
                "invalid_request_error",
                "invalid_optimization_mode",
            ),
            status_code=400,
        )
    try:
        routing_strategy = _routing_strategy(request)
    except ValueError as exc:
        return JSONResponse(
            _api._openai_error(
                str(exc),
                "invalid_request_error",
                "invalid_routing_strategy",
            ),
            status_code=400,
        )
    optimized = _api._tool_output_optimizer.optimize(
        {"messages": payload.messages, "tools": payload.tools},
        optimization_policy,
    )
    optimized_messages = optimized.body["messages"]
    optimized_tools = optimized.body["tools"]
    lossy_applied = any(
        engine_id in {"collapse-repeated-lines", "head-tail"}
        and savings.applications > 0
        for engine_id, savings in optimized.stats.engine_savings.items()
    )

    gateway = _api._openai_gateway()
    routed = _api.app.state.openai_router
    effective_max_tokens = payload.max_tokens or payload.max_completion_tokens
    route_plan = None
    call_ids: tuple[str, ...] = ()
    try:
        with gateway.capture_calls(
            task_id=_new_task_id(),
            agent_id="openai-compatible",
        ) as call_scope:
            if _api.app.state.llm_backend_mode == "unified":
                if routed is None:
                    raise RoutingRuntimeError("unified router is not configured")
                if not routed.handles(payload.model):
                    raise RoutingRuntimeError(
                        f"unknown unified model group: {payload.model}"
                    )
                if payload.stream:
                    routed_stream = await routed.start_chat_stream(
                        gateway,
                        messages=optimized_messages,
                        model=payload.model,
                        strategy=routing_strategy,
                        temperature=payload.temperature,
                        max_tokens=effective_max_tokens,
                        top_p=payload.top_p,
                        stop=payload.stop,
                        response_format=payload.response_format,
                        seed=payload.seed,
                        user=payload.user,
                        stream_options=payload.stream_options,
                    )
                    stream_call_ids = tuple(call_scope.call_ids)
                    if routed_stream.stream.call_id not in stream_call_ids:
                        stream_call_ids += (routed_stream.stream.call_id,)
                    return _openai_streaming_response(
                        routed_stream,
                        call_ids=stream_call_ids,
                        optimization_mode=optimization_mode,
                        optimization_bytes_saved=optimized.stats.bytes_saved,
                        optimization_lossy=lossy_applied,
                    )
                routed_result = await routed.chat_completion(
                    gateway,
                    messages=optimized_messages,
                    model=payload.model,
                    strategy=routing_strategy,
                    temperature=payload.temperature,
                    max_tokens=effective_max_tokens,
                    top_p=payload.top_p,
                    stop=payload.stop,
                    tools=optimized_tools,
                    tool_choice=payload.tool_choice,
                    response_format=payload.response_format,
                    seed=payload.seed,
                    user=payload.user,
                )
                result = routed_result.result
                route_plan = routed_result.plan
            else:
                result = await gateway.chat_completion(
                    messages=optimized_messages,
                    model=payload.model,
                    temperature=payload.temperature,
                    max_tokens=effective_max_tokens,
                    top_p=payload.top_p,
                    stop=payload.stop,
                    tools=optimized_tools,
                    tool_choice=payload.tool_choice,
                    response_format=payload.response_format,
                    seed=payload.seed,
                    user=payload.user,
                )
            call_ids = tuple(call_scope.call_ids)
    except SpendCapExceeded:
        return JSONResponse(
            _api._openai_error(
                "Configured spend cap would be exceeded",
                "insufficient_quota",
                "spend_cap_exceeded",
            ),
            status_code=429,
        )
    except ValueError as exc:
        return JSONResponse(
            _api._openai_error(str(exc), "invalid_request_error", "invalid_request"),
            status_code=400,
        )
    except RuntimeError as exc:
        code = str(exc).split(":", 1)[0]
        if code.startswith("UNKNOWN_PRICING"):
            status_code = 400
            message = "Requested model has no verified pricing record"
            error_type = "invalid_request_error"
            error_code = code.lower()
        else:
            upstream_status = getattr(exc, "status_code", None)
            if isinstance(upstream_status, int) and 400 <= upstream_status <= 599:
                status_code, message, error_type, error_code = _api._openai_upstream_error_details(
                    upstream_status
                )
            elif "api key rejected" in str(exc).lower() or "auth_failed" in code.lower():
                status_code = 502
                message = "Configured upstream provider credentials were rejected"
                error_type = "server_error"
                error_code = "upstream_authentication_error"
            elif "model_substitution_denied" in str(exc).lower():
                status_code = 502
                message = "Upstream provider returned a different model than requested"
                error_type = "server_error"
                error_code = "model_substitution_denied"
            else:
                status_code = 503
                message = "Configured LLM provider is unavailable"
                error_type = "server_error"
                error_code = code.lower()
        return JSONResponse(
            _api._openai_error(message, error_type, error_code),
            status_code=status_code,
        )
    except Exception as exc:
        status_code, message, error_type, error_code = _api._openai_upstream_error_details(
            getattr(exc, "status_code", None)
        )
        return JSONResponse(
            _api._openai_error(message, error_type, error_code),
            status_code=status_code,
        )

    response = result.response
    if hasattr(response, "model_dump"):
        body = response.model_dump(mode="json", exclude_none=True)
    elif isinstance(response, dict):
        body = response
    else:
        return JSONResponse(
            _api._openai_error("Invalid upstream response", "server_error", "invalid_upstream_response"),
            status_code=502,
        )
    response_headers = {
        "Cache-Control": "no-store",
        "X-Pineal-Call-ID": result.call_id,
        "X-Pineal-Call-IDs": ",".join(call_ids),
        "X-Pineal-Optimization-Mode": optimization_mode,
        "X-Pineal-Optimization-Bytes-Saved": str(optimized.stats.bytes_saved),
        "X-Pineal-Optimization-Lossy": str(lossy_applied).lower(),
    }
    if route_plan is not None:
        response_headers.update({
            "X-Pineal-Route-ID": route_plan.route_id,
            "X-Pineal-Route-Mode": route_plan.mode.value,
            "X-Pineal-Routing-Strategy": route_plan.strategy.value,
        })
    return JSONResponse(body, headers=response_headers)


def register_openai_compat_routes(app: Any) -> None:
    app.get('/v1/models')(openai_models)
    app.post('/v1/chat/completions')(openai_chat_completions)
