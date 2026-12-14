"""The MCP tools as the model sees them, with patient scoping kept out of its hands.

Every tool takes patient_id and request_id. Both are removed from the schemas
shown to the model and filled in from the request on every call, overwriting
anything the model tried to pass.
"""

import json
from dataclasses import dataclass
from typing import Any, Protocol, cast

import mcp
import mcp.types

HIDDEN_ARGS = frozenset({"patient_id", "request_id"})


@dataclass(frozen=True)
class ToolResult:
    text: str  # what the model reads
    is_error: bool
    ids: frozenset[str]  # every id in the result: what this turn may cite
    data: dict[str, Any] | None


class ToolRunner(Protocol):
    async def specs(self) -> list[dict[str, Any]]: ...

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult: ...


def openai_spec(name: str, description: str, input_schema: dict[str, Any]) -> dict[str, Any]:
    """An OpenAI tool definition with the hidden arguments removed."""
    properties = cast(dict[str, Any], input_schema.get("properties", {}))
    required = cast(list[str], input_schema.get("required", []))
    parameters = {
        **input_schema,
        "properties": {k: v for k, v in properties.items() if k not in HIDDEN_ARGS},
        "required": [k for k in required if k not in HIDDEN_ARGS],
    }
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


def scoped_arguments(arguments: dict[str, Any], patient_id: str, request_id: str) -> dict[str, Any]:
    visible = {k: v for k, v in arguments.items() if k not in HIDDEN_ARGS}
    return {**visible, "patient_id": patient_id, "request_id": request_id}


def collect_ids(value: object) -> set[str]:
    """Every string under an "id" key, at any depth."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in cast(dict[str, Any], value).items():
            if key == "id" and isinstance(item, str):
                found.add(item)
            else:
                found |= collect_ids(item)
    elif isinstance(value, list):
        for item in cast(list[Any], value):
            found |= collect_ids(item)
    return found


def result_text(result: mcp.types.CallToolResult) -> str:
    if result.structured_content is not None:
        return json.dumps(result.structured_content, separators=(",", ":"), default=str)
    texts = [block.text for block in result.content if isinstance(block, mcp.types.TextContent)]
    return "\n".join(texts)


class McpToolRunner:
    def __init__(self, client: mcp.Client) -> None:
        self.client = client
        self._specs: list[dict[str, Any]] | None = None

    async def specs(self) -> list[dict[str, Any]]:
        if self._specs is None:
            listed = await self.client.list_tools()
            self._specs = [
                openai_spec(tool.name, tool.description or "", tool.input_schema)
                for tool in listed.tools
            ]
        return self._specs

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult:
        result = await self.client.call_tool(
            name, scoped_arguments(arguments, patient_id, request_id)
        )
        data = result.structured_content
        return ToolResult(
            text=result_text(result),
            is_error=bool(result.is_error),
            ids=frozenset() if result.is_error else frozenset(collect_ids(data)),
            data=data,
        )
