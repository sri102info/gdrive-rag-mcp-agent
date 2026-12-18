import os
import chromadb
from google import genai
from google.genai import types
from utils import extract_text, SUPPORTED_EXTENSIONS

DATA_DIR = os.path.abspath("./drive_data")
DB_DIR = "./chroma_db"
READ_CACHE = set()

chroma_client = chromadb.PersistentClient(path=DB_DIR)
collection = chroma_client.get_or_create_collection(name="internal_drive")

# --- Tool 1: Browse Folders & Files ---
def list_files(folder: str = "") -> str:
    """Lists all files in the internal drive, optionally filtered by a folder name (e.g., 'HR' or 'Engineering')."""
    print(f"  [Tool] list_files(folder='{folder}')")
    found = []
    for root, _, files in os.walk(DATA_DIR):
        for f in files:
            if not f.lower().endswith(SUPPORTED_EXTENSIONS):
                continue
            rel_path = os.path.relpath(os.path.join(root, f), DATA_DIR).replace("\\", "/")
            if not folder or rel_path.lower().startswith(folder.lower() + "/"):
                found.append(rel_path)
    return "\n".join(found) if found else "No matching files found."

# --- Tool 2: RAG Search with Optional Folder Filter ---
def search_docs(query: str, folder: str = "") -> str:
    """Searches document chunks using semantic similarity. Optionally pass a folder name like 'HR' to narrow results."""
    print("[Tool called: search_docs]")
    where_filter = {"folder": folder} if folder else None
    results = collection.query(
        query_texts=[query],
        n_results=3,
        where=where_filter,
    )
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]

    if not docs:
        return "No relevant snippets found."

    formatted = []
    for doc, meta in zip(docs, metas):
        formatted.append(f"[Source: {meta['filepath']}]\n{doc}")
    return "\n---\n".join(formatted)

# --- Tool 3: Read an Entire File ---
def read_full_file(filepath: str) -> str:
    """Reads the complete content of a specific file (e.g., 'HR/leave_policy.md'). Use when a summary of a whole document is needed."""
    print(f"  [Tool] read_full_file(filepath='{filepath}')")
    target = os.path.abspath(os.path.join(DATA_DIR, filepath))
    if filepath in READ_CACHE:
        return f"'{filepath}' was already read earlier in this conversation. Refer to its content above."
    READ_CACHE.add(filepath)
    try:
        return extract_text(target)
    except Exception as e:
        return f"Error reading '{filepath}': {e}"
    
    # if not target.startswith(DATA_DIR) or not os.path.isfile(target):
    #     return f"Error: File '{filepath}' not found."
    # try:
    #     return extract_text(target)
    # except Exception as e:
    #     return f"Error reading '{filepath}': {e}"

# --- Agent Loop ---
def main():
    client = genai.Client()
    # system_prompt = (
    #     "You are an internal company Drive assistant. "
    #     "Always check the available tools before answering questions about company policies, guides, or documents. "
    #     "Cite the exact file path (e.g., [Source: HR/leave_policy.md]) for every claim. "
    #     "If the documents do not contain the answer, say you don't know."
    # )
    system_prompt = (
        "You are an internal company Drive assistant. "
        "When a user asks about a document (even if they say 'this resume' or 'the policy'), "
        "check the Drive using list_files or search_docs instead of asking them to upload it. "
        "However, if you have ALREADY read the full file earlier in this conversation, "
        "do NOT call read_full_file on it again—use the content already in our chat history. "
        "Cite the exact file path (e.g., [Source: PDFs/resume.pdf]) for every claim. "
        "If the documents do not contain the answer, say you don't know."
    )

    chat = client.chats.create(
        model="gemini-3.5-flash-lite", # Fast everyday model; swap to gemini-3.8-flash for harder reasoning
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=[list_files, search_docs, read_full_file],
            temperature=0.2,
        ),
    )
    print("Drive Agent v1 ready! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"exit", "quit"}:
            break
        if not user_input:
            continue
        # The SDK automatically handles the tool-calling loop behind the scenes
        try:
            response = chat.send_message(user_input)
            answer = "".join(
                part.text for part in response.candidates[0].content.parts if part.text
                )
            print(f"\nAgent: {answer}\n")
        except Exception as e:
            print(f"\n[Temporary API error — please try asking again]: {e}\n")

if __name__ == "__main__":
    main()