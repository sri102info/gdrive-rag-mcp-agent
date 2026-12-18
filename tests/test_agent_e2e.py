import asyncio
import os
import sys
import pytest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)
SERVER_SCRIPT = os.path.join(ROOT_DIR, "src", "drive_mcp_server.py")

from src.agent_mcp_client import ask_once



def _ask_or_skip(prompt: str) -> dict:
    try:
        return asyncio.run(ask_once(prompt))
    except Exception as e:
        msg = str(e)
        if "429" in msg or "503" in msg or "RESOURCE_EXHAUSTED" in msg or "UNAVAILABLE" in msg:
            pytest.skip(f"Skipping live E2E eval due to Gemini API limit/load: {e}")
        raise


@pytest.mark.e2e
def test_e2e_tool_routing_lists_hr_files():
    result = _ask_or_skip("List all files inside the HR folder.")
    called_names = [t["name"] for t in result["tools_called"]]

    assert "list_files" in called_names
    assert "leave_policy.md" in result["answer"]


@pytest.mark.e2e
def test_e2e_rag_answer_and_citation():
    result = _ask_or_skip("How many paid vacation days do full-time employees get?")
    called_names = {t["name"] for t in result["tools_called"]}

    assert called_names & {"search_docs", "read_full_file"}
    assert "20" in result["answer"]
    assert "leave_policy.md" in result["answer"]


@pytest.mark.e2e
def test_e2e_zero_hallucination_on_out_of_scope_query():
    result = _ask_or_skip("What is our company reimbursement limit for pet insurance?")
    answer_lower = result["answer"].lower()

    # Agent must check Drive first, then honestly refuse instead of inventing a policy
    assert len(result["tools_called"]) >= 1
    refusal_phrases = (
        "don't know",
        "do not know",
        "not contain",
        "not mentioned",
        "no mention",
        "no information",
        "couldn't find",
        "could not find",
    )
    assert any(p in answer_lower for p in refusal_phrases), f"Unexpected answer: {result['answer']}"