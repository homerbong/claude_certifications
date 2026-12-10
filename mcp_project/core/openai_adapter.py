"""Convert OpenAI completions to Anthropic Message objects.

The rest of the project expects ``anthropic.types.Message`` objects. This module
converts an OpenAI response into that shape and can also convert an Anthropic
shaped conversation back into an OpenAI Chat Completions request.

``core/claude.py`` is intentionally not modified. ``OpenAICompatibleClaude`` is
a drop-in replacement for ``core.claude.Claude``.
"""

from __future__ import annotations

import json
import os
from typing import Any

from anthropic.types import (
    ContentBlock,
    Message,
    StopReason,
    TextBlock,
    ToolUseBlock,
    Usage,
)
from core.claude import Claude
from openai import OpenAI
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.completion import Completion

OpenAICompletion = ChatCompletion | Completion


def _get(obj: Any, name: str, default: Any = None) -> Any:
    """Read a field from a mapping or an object."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _content_items(content: Any) -> list[Any]:
    """Return content as a list of blocks or strings."""
    if content is None:
        return []
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, dict):
        return [content]
    return list(content)


def _block_field(block: Any, name: str, default: Any = None) -> Any:
    """Read a field from a content block that may be a mapping or object."""
    if isinstance(block, dict):
        return block.get(name, default)
    return getattr(block, name, default)


def _text_from_content(content: Any) -> str:
    """Join the text blocks in content into one string."""
    parts: list[str] = []
    for block in _content_items(content):
        if isinstance(block, str):
            parts.append(block)
            continue
        if _block_field(block, "type") == "text":
            text = _block_field(block, "text") or ""
            if text:
                parts.append(text)
    return "".join(parts)


def _tool_to_openai(tool: Any) -> dict[str, Any]:
    """Convert one Anthropic-style tool to an OpenAI function tool."""
    if isinstance(tool, dict):
        tool_dict = tool
    elif hasattr(tool, "model_dump"):
        tool_dict = tool.model_dump()
    else:
        tool_dict = dict(tool)

    function = (
        tool_dict
        if tool_dict.get("type") != "function"
        else tool_dict.get("function") or {}
    )

    name = function.get("name") or tool_dict.get("name")
    description = function.get("description") or tool_dict.get("description")
    parameters = function.get("parameters") or tool_dict.get("input_schema") or {}

    if not name:
        raise ValueError("Tool is missing a name")

    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
        },
    }


def _tools_to_openai(tools: Any) -> list[dict[str, Any]] | None:
    """Convert Anthropic tool definitions to OpenAI tool definitions."""
    if not tools:
        return None
    return [_tool_to_openai(tool) for tool in tools]


def _assistant_to_openai(message: dict[str, Any]) -> dict[str, Any]:
    """Convert an Anthropic assistant message to an OpenAI chat message."""
    texts: list[str] = []
    tool_calls: list[dict[str, Any]] = []

    for block in _content_items(message.get("content")):
        if isinstance(block, str):
            texts.append(block)
            continue

        block_type = _block_field(block, "type")
        if block_type == "text":
            text = _block_field(block, "text") or ""
            if text:
                texts.append(text)
        elif block_type == "tool_use":
            tool_id = _block_field(block, "id")
            name = _block_field(block, "name")
            tool_input = _block_field(block, "input")
            if not tool_id or not name:
                raise ValueError("tool_use block is missing id or name")
            tool_calls.append(
                {
                    "id": tool_id,
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": json.dumps(
                            tool_input,
                            separators=(",", ":"),
                            default=str,
                        ),
                    },
                }
            )

    result: dict[str, Any] = {
        "role": "assistant",
        "content": "".join(texts) if texts else None,
    }
    if tool_calls:
        result["tool_calls"] = tool_calls
    return result


def _user_to_openai(message: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert an Anthropic user message to OpenAI chat messages.

    Tool result blocks become separate ``tool`` messages because that is what
    the OpenAI Chat Completions API expects.
    """
    texts: list[str] = []
    tool_results: list[dict[str, Any]] = []

    for block in _content_items(message.get("content")):
        if isinstance(block, str):
            texts.append(block)
            continue

        block_type = _block_field(block, "type")
        if block_type == "text":
            text = _block_field(block, "text") or ""
            if text:
                texts.append(text)
        elif block_type == "tool_result":
            tool_use_id = _block_field(block, "tool_use_id")
            if not tool_use_id:
                raise ValueError("tool_result block is missing tool_use_id")

            result_content = _block_field(block, "content", "")
            if isinstance(result_content, list):
                result_text = _text_from_content(result_content)
            else:
                result_text = result_content or ""

            if _block_field(block, "is_error", False) and not result_text.startswith(
                "Error"
            ):
                result_text = f"Error: {result_text}"

            tool_results.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_use_id,
                    "content": result_text,
                }
            )

    converted: list[dict[str, Any]] = []
    if texts:
        converted.append({"role": "user", "content": "".join(texts)})
    converted.extend(tool_results)
    if not converted:
        converted.append({"role": "user", "content": ""})
    return converted


def _messages_to_openai(
    messages: list[dict[str, Any]],
    system: str | None = None,
) -> list[dict[str, Any]]:
    """Convert Anthropic shaped messages to OpenAI Chat Completions messages."""
    converted: list[dict[str, Any]] = []

    if system:
        system_content = (
            system if isinstance(system, str) else _text_from_content(system)
        )
        converted.append({"role": "system", "content": system_content})

    for message in messages:
        if not isinstance(message, dict):
            if hasattr(message, "model_dump"):
                message = message.model_dump()
            else:
                message = dict(message)

        role = message.get("role")
        if role == "system":
            converted.append(
                {
                    "role": "system",
                    "content": _text_from_content(message.get("content")),
                }
            )
        elif role == "user":
            converted.extend(_user_to_openai(message))
        elif role == "assistant":
            converted.append(_assistant_to_openai(message))
        elif role == "tool":
            converted.append(
                {
                    "role": "tool",
                    "tool_call_id": message.get("tool_call_id") or message.get("id"),
                    "content": _text_from_content(message.get("content")),
                }
            )
        else:
            raise ValueError(f"Unsupported message role: {role!r}")

    return converted


def _usage_from_openai(usage: Any) -> Usage:
    """Map OpenAI usage fields to Anthropic Usage fields."""
    if usage is None:
        return Usage(input_tokens=0, output_tokens=0)

    prompt_tokens = _get(usage, "prompt_tokens")
    completion_tokens = _get(usage, "completion_tokens")

    if prompt_tokens is None:
        prompt_tokens = _get(usage, "input_tokens", 0)
    if completion_tokens is None:
        completion_tokens = _get(usage, "output_tokens", 0)

    details = _get(usage, "prompt_tokens_details")
    cached_tokens = _get(details, "cached_tokens")
    cache_write_tokens = _get(details, "cache_write_tokens")

    return Usage(
        input_tokens=int(prompt_tokens or 0),
        output_tokens=int(completion_tokens or 0),
        cache_creation_input_tokens=(
            int(cache_write_tokens) if cache_write_tokens is not None else None
        ),
        cache_read_input_tokens=(
            int(cached_tokens) if cached_tokens is not None else None
        ),
    )


def _stop_reason_from_finish_reason(finish_reason: str | None) -> StopReason:
    """Map an OpenAI finish_reason to an Anthropic stop_reason."""
    if finish_reason in ("tool_calls", "function_call"):
        return "tool_use"
    if finish_reason == "length":
        return "max_tokens"
    if finish_reason == "content_filter":
        return "refusal"
    return "end_turn"


def _chat_message_to_blocks(
    message: ChatCompletionMessage,
) -> list[ContentBlock]:
    """Convert an OpenAI chat message to Anthropic content blocks."""
    blocks: list[ContentBlock] = []

    text = message.content if isinstance(message.content, str) else _text_from_content(
        message.content
    )
    if not text:
        text = message.refusal or ""
    if text:
        blocks.append(TextBlock(type="text", text=text))

    for call in message.tool_calls or []:
        function = _get(call, "function")
        if function is None:
            raise ValueError(f"Unsupported tool call type: {_get(call, 'type')!r}")
        arguments = function.arguments
        if isinstance(arguments, str):
            try:
                tool_input = json.loads(arguments) if arguments else {}
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Tool call {call.id} ({function.name}) has invalid JSON "
                    f"arguments: {exc}"
                ) from exc
        else:
            tool_input = arguments

        blocks.append(
            ToolUseBlock(
                id=call.id,
                name=function.name,
                input=tool_input,
                type="tool_use",
            )
        )

    return blocks


def convert_completion_to_message(response: OpenAICompletion) -> Message:
    """Convert an OpenAI ChatCompletion or Completion to an Anthropic Message."""
    if isinstance(response, ChatCompletion):
        if not response.choices:
            raise ValueError("OpenAI ChatCompletion has no choices")
        choice = response.choices[0]
        content: list[ContentBlock] = _chat_message_to_blocks(choice.message)
        stop_reason = _stop_reason_from_finish_reason(choice.finish_reason)
    elif isinstance(response, Completion):
        if not response.choices:
            raise ValueError("OpenAI Completion has no choices")
        choice = response.choices[0]
        text = choice.text or ""
        content = []
        if text:
            content.append(TextBlock(type="text", text=text))
        stop_reason = _stop_reason_from_finish_reason(choice.finish_reason)
    else:
        raise TypeError(
            "Unsupported response type: "
            f"{type(response).__name__}. Expected ChatCompletion or Completion."
        )

    return Message(
        id=response.id,
        content=content,
        model=response.model,
        role="assistant",
        stop_reason=stop_reason,
        stop_sequence=None,
        type="message",
        usage=_usage_from_openai(response.usage),
    )


class OpenAIAdapter:
    """Small adapter object for converting OpenAI responses."""

    @staticmethod
    def convert(response: OpenAICompletion) -> Message:
        """Convert an OpenAI response to an Anthropic Message."""
        return convert_completion_to_message(response)


class OpenAICompatibleClaude(Claude):
    """Drop-in replacement for core.claude.Claude using OpenAI Chat Completions.

    The rest of the project only needs the methods that ``Claude`` provides.
    This class keeps the request in OpenAI Chat Completions format and returns
    an Anthropic Message.
    """

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        client: OpenAI | None = None,
        **openai_kwargs: Any,
    ) -> None:
        if client is None:
            api_key = (
                api_key
                or os.environ.get("NOUS_API_KEY")
                or os.environ.get("OPENAI_API_KEY")
            )
            base_url = (
                base_url
                or os.environ.get("NOUS_BASE_URL")
                or os.environ.get("OPENAI_BASE_URL")
            )
            self.client = OpenAI(
                api_key=api_key,
                base_url=base_url,
                **openai_kwargs,
            )
        else:
            self.client = client
        self.model = model

    def chat(
        self,
        messages: list[dict[str, Any]],
        system: str | None = None,
        temperature: float = 1.0,
        tools: list[dict[str, Any]] | None = None,
        thinking: bool = False,
        thinking_budget: int = 1024,
        max_tokens: int = 8000,
        stop_sequences: list[str] | None = None,
    ) -> Message:
        """Create a message with OpenAI Chat Completions and convert the result.

        ``thinking`` and ``thinking_budget`` are accepted for interface
        compatibility. This adapter does not send Anthropic extended thinking.
        """
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": _messages_to_openai(messages, system),
            "temperature": temperature,
        }

        converted_tools = _tools_to_openai(tools)
        if converted_tools:
            params["tools"] = converted_tools

        if stop_sequences:
            params["stop"] = stop_sequences

        response = self.client.chat.completions.create(**params)
        return convert_completion_to_message(response)