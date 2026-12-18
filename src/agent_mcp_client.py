import asyncio
import os
import sys
from google import genai
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from dotenv import load_dotenv


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_SCRIPT = os.path.join(ROOT_DIR, "src", "drive_mcp_server.py")
DEFAULT_MODEL = "gemini-3.5-flash-lite"
load_dotenv(os.path.join(ROOT_DIR, ".env"))
MAX_TOOL_ROUNDS = 6


SYSTEM_PROMPT = (
    "You are an internal company Google Drive assistant. "
    "Check the Drive tools before answering questions about documents. "
    "If you have ALREADY read a full file earlier in this conversation, do not re-read it. "
    "Cite exact file paths and Drive URLs. If the documents do not contain the answer, say you don't know."
)

def _extract_answer(response) -> str:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return "No response generated (response was empty or blocked)."

    content = getattr(candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    text = "".join(p.text for p in parts if getattr(p, "text", None))
    if text:
        return text

    finish_reason = getattr(candidates[0], "finish_reason", None)
    return f"No text returned (finish_reason={finish_reason})."


async def create_gemini_chat(gemini: genai.Client, session: ClientSession, model: str = DEFAULT_MODEL):
    mcp_tools = await session.list_tools()
    gemini_tools = types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name=t.name,
                description=t.description or "",
                parameters_json_schema=t.input_schema,
            )
            for t in mcp_tools.tools
        ]
    )
    chat = gemini.aio.chats.create(
        model=model,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[gemini_tools],
            temperature=0.2,
        ),
    )
    return chat, [t.name for t in mcp_tools.tools], gemini_tools


async def run_turn(
    chat,
    session: ClientSession,
    user_input: str,
    gemini_tools: types.Tool = None,
    verbose: bool = True,
) -> dict:
    """Runs one full user turn (bounded MCP tool calls) and keeps chat history valid if capped."""
    tools_called = []
    response = await chat.send_message(user_input)

    rounds = 0
    while getattr(response, "function_calls", None) and rounds < MAX_TOOL_ROUNDS:
        rounds += 1
        tool_parts = []
        for fc in response.function_calls:
            args = dict(fc.args or {})
            tools_called.append({"name": fc.name, "args": args})
            if verbose:
                print(f"  [MCP Client -> Server] {fc.name}({args})")

            result = await session.call_tool(fc.name, arguments=args)
            text_out = "\n".join(c.text for c in result.content if hasattr(c, "text"))
            tool_parts.append(
                types.Part.from_function_response(name=fc.name, response={"result": text_out})
            )

        response = await chat.send_message(tool_parts)

    # Resolve any dangling function_calls cleanly so subsequent turns don't fail with 400
    if getattr(response, "function_calls", None):
        budget_parts = [
            types.Part.from_function_response(
                name=fc.name,
                response={
                    "error": "Tool budget exhausted. Answer now using only the information gathered so far."
                },
            )
            for fc in response.function_calls
        ]
        no_tools_cfg = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[gemini_tools] if gemini_tools else None,
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="NONE")
            ),
            temperature=0.2,
        )
        response = await chat.send_message(budget_parts, config=no_tools_cfg)

    return {"answer": _extract_answer(response), "tools_called": tools_called}


async def ask_once(user_input: str, model: str = DEFAULT_MODEL) -> dict:
    """Stateless single-turn helper used by automated E2E tests."""
    gemini = genai.Client()
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[SERVER_SCRIPT],
        cwd=ROOT_DIR,
        env=dict(os.environ),
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            chat, _, gemini_tools = await create_gemini_chat(gemini, session, model=model)
            return await run_turn(chat, session, user_input, gemini_tools=gemini_tools, verbose=False)


async def run_agent():
    gemini = genai.Client()
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[SERVER_SCRIPT],
        cwd=ROOT_DIR,
        env=dict(os.environ),
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            chat, tool_names, gemini_tools = await create_gemini_chat(gemini, session)
            print("Connected to MCP Server! Discovered tools:", tool_names)
            print("\nMCP Drive Agent v2 ready! Type 'exit' to quit.\n")

            while True:
                user_input = input("You: ").strip()
                if user_input.lower() in {"exit", "quit"}:
                    break
                if not user_input:
                    continue

                try:
                    result = await run_turn(chat, session, user_input, gemini_tools=gemini_tools, verbose=False)
                    print(f"\nAgent: {result['answer']}\n")
                except Exception as e:
                    print(f"\n[Error — please try again]: {e}\n")


if __name__ == "__main__":
    asyncio.run(run_agent())