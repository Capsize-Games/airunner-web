"""Tests for structured direct tool results."""

from types import SimpleNamespace

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from airunner_engine.llm.managers.mixins.node_prompt_assembly_helper import (
    NodePromptAssemblyHelper,
)


def _helper(return_direct: bool) -> NodePromptAssemblyHelper:
    owner = SimpleNamespace(
        _tools=[
            SimpleNamespace(
                name="verified_tool",
                return_direct=return_direct,
            )
        ],
        _should_return_tool_direct=lambda name: return_direct,
    )
    return NodePromptAssemblyHelper(owner)


def test_return_direct_tool_result_preserves_structured_citations() -> None:
    helper = _helper(True)
    messages = [
        HumanMessage(content="request"),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "verified_tool",
                    "args": {},
                    "id": "call-1",
                }
            ],
        ),
        ToolMessage(
            content='{"citations":["evidence-id"]}',
            tool_call_id="call-1",
        ),
    ]
    assert helper._return_direct_tool_result(messages) == (
        '{"citations":["evidence-id"]}'
    )


def test_non_direct_tool_result_continues_to_model() -> None:
    helper = _helper(False)
    messages = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "verified_tool",
                    "args": {},
                    "id": "call-2",
                }
            ],
        ),
        ToolMessage(content="result", tool_call_id="call-2"),
    ]
    assert helper._return_direct_tool_result(messages) is None
