import asyncio
from types import SimpleNamespace
from src.agent_mcp_client import MAX_TOOL_ROUNDS, _extract_answer, run_turn


def test_extract_answer_handles_blocked_or_empty_responses():
    assert "empty or blocked" in _extract_answer(SimpleNamespace(candidates=[]))
    blocked = SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=None), finish_reason="SAFETY")]
    )
    assert "SAFETY" in _extract_answer(blocked)


def test_run_turn_resolves_budget_cap_and_keeps_chat_valid_for_next_turn():
    class MultiTurnFakeChat:
        def __init__(self):
            self.turn = 0
            self.pending_function_call = False
            self.configs_seen = []

        async def send_message(self, payload, config=None):
            self.configs_seen.append(config)
            if self.turn == 0:
                # If a new user string arrived while a function_call was unanswered, simulate Gemini 400
                if isinstance(payload, str) and self.pending_function_call:
                    raise RuntimeError("400 INVALID_ARGUMENT: unanswered function_call in history")
                # When mode="NONE" arrives with the budget-exhausted function_response, return final text
                if config is not None and config.tool_config.function_calling_config.mode == "NONE":
                    self.pending_function_call = False
                    self.turn = 1
                    return SimpleNamespace(
                        function_calls=None,
                        candidates=[
                            SimpleNamespace(
                                content=SimpleNamespace(
                                    parts=[SimpleNamespace(text="Best answer from partial tool data.")]
                                )
                            )
                        ],
                    )
                self.pending_function_call = True
                return SimpleNamespace(
                    function_calls=[SimpleNamespace(name="list_files", args={})],
                    candidates=[],
                )

            # Second user turn on the same chat must succeed cleanly
            assert not self.pending_function_call
            return SimpleNamespace(
                function_calls=None,
                candidates=[
                    SimpleNamespace(
                        content=SimpleNamespace(parts=[SimpleNamespace(text="Turn 2 succeeded.")])
                    )
                ],
            )

    class DummySession:
        async def call_tool(self, name, arguments):
            return SimpleNamespace(content=[SimpleNamespace(text="HR/leave_policy.md")])

    chat = MultiTurnFakeChat()
    session = DummySession()

    res1 = asyncio.run(run_turn(chat, session, "loop forever", verbose=False))
    assert len(res1["tools_called"]) == MAX_TOOL_ROUNDS
    assert res1["answer"] == "Best answer from partial tool data."

    res2 = asyncio.run(run_turn(chat, session, "follow-up question", verbose=False))
    assert res2["answer"] == "Turn 2 succeeded."