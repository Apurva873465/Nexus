"""Tests for OpenAI-style function/tool calling in the LLM layer."""

from __future__ import annotations

import asyncio

from core.llm.providers.openai_compatible import OpenAICompatibleProvider
from core.llm.registry import ProviderConfig
from core.llm.schemas import ChatMessage, ChatRequest, ToolCall, ToolCallFunction

USER_HELLO = [ChatMessage(role="user", content="hi")]

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "do math",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]


def run(coro):
    return asyncio.run(coro)


def _provider(make_transport, mock_api) -> OpenAICompatibleProvider:
    config = ProviderConfig(
        id="test", label="Test", type="openai", base_url="https://api.test/v1", default_model="m1"
    )
    return OpenAICompatibleProvider(config, "sk-test", make_transport(mock_api))


def test_parse_tool_calls_static():
    parsed = OpenAICompatibleProvider._parse_tool_calls(
        [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "calculate", "arguments": '{"x": 1}'},
            }
        ]
    )
    assert parsed is not None
    assert parsed[0].function.name == "calculate"
    assert parsed[0].function.arguments == '{"x": 1}'
    assert OpenAICompatibleProvider._parse_tool_calls([]) is None
    assert OpenAICompatibleProvider._parse_tool_calls(None) is None


def test_parse_tool_calls_coerces_non_string_arguments():
    parsed = OpenAICompatibleProvider._parse_tool_calls(
        [{"id": "c1", "function": {"name": "f", "arguments": {"x": 1}}}]
    )
    assert parsed is not None
    assert parsed[0].function.arguments == '{"x": 1}'


def test_dump_message_keeps_tool_fields_and_defaults_content():
    message = ChatMessage(
        role="assistant",
        tool_calls=[
            ToolCall(id="c1", function=ToolCallFunction(name="f", arguments="{}"))
        ],
    )
    dumped = OpenAICompatibleProvider._dump_message(message)
    assert dumped["content"] == ""
    assert dumped["tool_calls"][0]["function"]["name"] == "f"

    tool_message = ChatMessage(role="tool", tool_call_id="c1", name="f", content="42")
    dumped_tool = OpenAICompatibleProvider._dump_message(tool_message)
    assert dumped_tool["tool_call_id"] == "c1"


def test_payload_includes_tools(make_transport, mock_api):
    provider = _provider(make_transport, mock_api)
    payload = provider._payload(
        ChatRequest(messages=USER_HELLO, tools=TOOLS, tool_choice="auto"), stream=False
    )
    assert payload["tools"] == TOOLS
    assert payload["tool_choice"] == "auto"


def test_chat_parses_tool_calls_end_to_end(make_transport, mock_api):
    mock_api.tool_calls = [
        {
            "id": "call_1",
            "type": "function",
            "function": {"name": "calculate", "arguments": '{"expression": "1+1"}'},
        }
    ]
    provider = _provider(make_transport, mock_api)
    response = run(provider.chat(ChatRequest(messages=USER_HELLO, tools=TOOLS)))
    assert response.tool_calls is not None
    assert response.tool_calls[0].function.name == "calculate"
    assert response.finish_reason == "tool_calls"
    # The tools block must have been forwarded to the provider.
    assert mock_api.last_body()["tools"] == TOOLS


def test_chat_without_tools_has_no_tool_calls(make_transport, mock_api):
    provider = _provider(make_transport, mock_api)
    response = run(provider.chat(ChatRequest(messages=USER_HELLO)))
    assert response.tool_calls is None
    assert response.content == "hello world"
