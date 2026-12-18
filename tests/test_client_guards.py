import asyncio
from types import SimpleNamespace
from src.agent_mcp_client import MAX_TOOL_ROUNDS, _extract_answer, run_turn


def test_extract_answer_handles_blocked_or_empty_responses():
    assert "empty or blocked" in _extract_answer(SimpleNamespace(candidates=[]))
    blocked = SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=None), finish_reason="SAFETY")]
    )
    assert "SAFETY" in _extract_answer(blocked)


def test_run_turn_stops_at_max_tool_rounds():
    class InfiniteLoopChat:
        async def send_message(self, _):
            return SimpleNamespace(
                function_calls=[SimpleNamespace(name="list_files", args={})],
                candidates=[],
            )

    class DummySession:
        async def call_tool(self, name, arguments):
            return SimpleNamespace(content=[SimpleNamespace(text="HR/leave_policy.md")])

    result = asyncio.run(run_turn(InfiniteLoopChat(), DummySession(), "loop forever", verbose=False))
    assert len(result["tools_called"]) == MAX_TOOL_ROUNDS
    assert "maximum" in result["answer"]