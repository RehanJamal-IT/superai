"""Tools to look into the SSD long memory (see core/longmem.py)."""
from tools.registry import tool
from core import longmem


@tool("Show how much the AI has saved on the SSD (long memory): number of messages, estimated tokens out of the 1,000,000 target, file size.", {})
def long_memory_status():
    s = longmem.stats()
    if "error" in s:
        return "Long memory error: " + s["error"]
    return (f"Long memory on SSD: {s['messages']} messages, about {s['tokens']:,} tokens saved (estimate) of the {s['target']:,} target.\n"
            f"{longmem.bar(s['tokens'], s['target'])}\nFile: D:\\SuperAI\\data\\longmem.db ({s['db_mb']} MB). "
            "The AI reads back only the pieces that match each question - the target is not a context size.")


@tool("Search ALL old chats saved on the SSD for a topic, e.g. 'what did we decide about the music tool'.",
      {"query": ("string", "words to look for")})
def search_long_memory(query):
    r = longmem.recall(query, budget_tokens=4000)
    return r or "Nothing found in the saved chats for those words."
