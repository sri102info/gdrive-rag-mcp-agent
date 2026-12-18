import chromadb
from google import genai
from google.genai import types
from gdrive_helper import get_drive_service, list_drive_files, read_drive_file_text

# https://drive.google.com/drive/u/0/folders/1K7OSdy7SMIu5t4IxXQT7gK2kAZD8F2b-
ROOT_FOLDER_ID = "1K7OSdy7SMIu5t4IxXQT7gK2kAZD8F2b-"    
DB_DIR = "./chroma_db"

drive_service = get_drive_service()
chroma_client = chromadb.PersistentClient(path=DB_DIR)
collection = chroma_client.get_or_create_collection(name="google_drive")


# --- Tool 1: Browse Live Google Drive ---
def list_files(folder: str = "") -> str:
    """Lists all files in Google Drive, optionally filtered by a folder name (e.g., 'HR' or 'Engineering')."""
    print(f"  [Tool] list_files(folder='{folder}')")
    files = list_drive_files(drive_service, ROOT_FOLDER_ID)
    matched = [
        f"{f['filepath']} (URL: {f['webViewLink']})"
        for f in files
        if not folder or f["filepath"].lower().startswith(folder.lower() + "/")
    ]
    return "\n".join(matched) if matched else "No matching files found."


# --- Tool 2: RAG Search over Indexed Drive Docs ---
def search_docs(query: str, folder: str = "") -> str:
    """Searches Google Drive document chunks by meaning. Optionally filter by folder name."""
    print(f"  [Tool] search_docs(query='{query}', folder='{folder}')")
    where_filter = {"folder": folder} if folder else None
    results = collection.query(query_texts=[query], n_results=3, where=where_filter)

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    if not docs:
        return "No relevant snippets found."

    formatted = []
    for doc, meta in zip(docs, metas):
        formatted.append(f"[Source: {meta['filepath']} | {meta['url']}]\n{doc}")
    return "\n---\n".join(formatted)


# --- Tool 3: Read Entire File Live from Google Drive ---
def read_full_file(filepath: str) -> str:
    """Reads the complete content of a file from Google Drive (e.g., 'HR/Leave Policy')."""
    print(f"  [Tool] read_full_file(filepath='{filepath}')")
    files = list_drive_files(drive_service, ROOT_FOLDER_ID)
    match = next((f for f in files if f["filepath"].lower() == filepath.lower()), None)
    if not match:
        return f"Error: File '{filepath}' not found in Google Drive."
    try:
        return read_drive_file_text(drive_service, match)
    except Exception as e:
        return f"Error reading '{filepath}': {e}"


def main():
    client = genai.Client()
    system_prompt = (
        "You are an internal company Google Drive assistant. "
        "When a user asks about a document, check the Drive using list_files or search_docs. "
        "If you have ALREADY read a full file earlier in this conversation, do not re-read it. "
        "Cite the exact file path and Drive URL for every claim. "
        "If the documents do not contain the answer, say you don't know."
    )

    chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=[list_files, search_docs, read_full_file],
            temperature=0.2,
        ),
    )

    print("Google Drive Agent v1.5 ready! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"exit", "quit"}:
            break
        if not user_input:
            continue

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