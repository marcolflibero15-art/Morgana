from uuid import uuid4
from datetime import datetime

from agents.odin.embeddings import embed
from agents.odin.memory import store, search


class Odin:

    def __init__(self):

        # 🧠 memoria semantica + contesto
        self.context_window = []

    # ─────────────────────────────
    # 💾 MEMORY SAVE (CON CONTEXT LINK)
    # ─────────────────────────────

    def remember(self, text: str):

        vector = embed(text)

        node_id = str(uuid4())

        node = {
            "id": node_id,
            "text": text,
            "vector": vector,
            "time": datetime.utcnow().isoformat(),
            "context": list(self.context_window[-5:])
        }

        store({
            "id": node_id,
            "vector": vector,
            "payload": node
        })

        # 🧠 aggiorna contesto attivo
        self._update_context(text)

    # ─────────────────────────────
    # 🧠 CONTEXT ENGINE
    # ─────────────────────────────

    def _update_context(self, text: str):

        self.context_window.append(text)

        if len(self.context_window) > 10:
            self.context_window.pop(0)

    # ─────────────────────────────
    # 🔎 MEMORY RETRIEVAL INTELLIGENTE
    # ─────────────────────────────

    def recall(self, query: str):

        vector = embed(query)

        results = search(vector, limit=6)

        memories = []

        for r in results.points:

            p = r.payload

            memories.append(p.get("text"))

            # 🔗 contesto locale + globale
            ctx = p.get("context", [])

            for c in ctx:
                memories.append(f"[ctx] {c}")

        return memories[:12]