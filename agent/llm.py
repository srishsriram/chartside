"""Streaming chat calls to llama-server through its OpenAI-compatible API.

The graph depends on the ChatModel protocol only, so tests replay recorded
replies instead of calling a model.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

from openai import AsyncOpenAI, AsyncStream
from openai.types.chat import ChatCompletionChunk

Message = dict[str, Any]
ToolSpec = dict[str, Any]
OnToken = Callable[[str], None]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON text, as the model wrote it


@dataclass(frozen=True)
class LlmReply:
    content: str
    reasoning: str = ""
    tool_calls: list[ToolCall] = field(default_factory=lambda: [])
    timings: dict[str, float] = field(default_factory=lambda: {})


class ChatModel(Protocol):
    model: str

    async def complete(
        self, messages: list[Message], tools: list[ToolSpec] | None, on_token: OnToken
    ) -> LlmReply: ...


@dataclass
class PartialCall:
    id: str = ""
    name: str = ""
    arguments: list[str] = field(default_factory=lambda: [])


def timings_of(chunk: ChatCompletionChunk) -> dict[str, float]:
    extra = chunk.model_extra or {}
    raw = cast(dict[str, Any], extra.get("timings") or {})
    return {key: float(value) for key, value in raw.items()}


class OpenAIChatModel:
    def __init__(self, base_url: str, model: str, max_tokens: int) -> None:
        self.client = AsyncOpenAI(base_url=base_url, api_key="local")
        self.model = model
        self.max_tokens = max_tokens

    async def complete(
        self, messages: list[Message], tools: list[ToolSpec] | None, on_token: OnToken
    ) -> LlmReply:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = tools
        stream = cast(
            AsyncStream[ChatCompletionChunk],
            await self.client.chat.completions.create(**kwargs),
        )
        content: list[str] = []
        reasoning: list[str] = []
        calls: dict[int, PartialCall] = {}
        timings: dict[str, float] = {}
        async for chunk in stream:
            timings = timings_of(chunk) or timings
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            thought = (delta.model_extra or {}).get("reasoning_content")
            if isinstance(thought, str):
                reasoning.append(thought)
            if delta.content:
                content.append(delta.content)
                on_token(delta.content)
            for part in delta.tool_calls or []:
                call = calls.setdefault(part.index, PartialCall())
                call.id = part.id or call.id
                if part.function and part.function.name:
                    call.name = part.function.name
                if part.function and part.function.arguments:
                    call.arguments.append(part.function.arguments)
        return LlmReply(
            content="".join(content).strip(),
            reasoning="".join(reasoning),
            tool_calls=[
                ToolCall(call.id or f"call_{index}", call.name, "".join(call.arguments))
                for index, call in sorted(calls.items())
            ],
            timings=timings,
        )
