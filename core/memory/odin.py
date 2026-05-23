import json
import os
import time
import numpy as np

import faiss
from sentence_transformers import SentenceTransformer


class OdinMemory:

    def __init__(
        self,
        path="memory/odin_memory.json",
        index_path="memory/odin.faiss"
    ):

        self.path = path
        self.index_path = index_path

        # 🧠 modello embeddings leggero ma buono
        self.model = SentenceTransformer("all-MiniLM-L6-v2")

        self.dim = 384

        # 🧠 memory store
        self.memory = self._load()

        # 🧠 FAISS index
        self.index = self._load_index()

    # ─────────────────────────────
    # 💾 LOAD JSON
    # ─────────────────────────────

    def _load(self):

        if not os.path.exists(self.path):
            return []

        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []

    # ─────────────────────────────
    # 💾 SAVE JSON
    # ─────────────────────────────

    def _save(self):

        os.makedirs(os.path.dirname(self.path), exist_ok=True)

        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.memory, f, ensure_ascii=False, indent=2)

    # ─────────────────────────────
    # 🧠 LOAD FAISS INDEX
    # ─────────────────────────────

    def _load_index(self):

        if os.path.exists(self.index_path):

            return faiss.read_index(self.index_path)

        return faiss.IndexFlatL2(self.dim)

    # ─────────────────────────────
    # 🧠 SAVE FAISS INDEX
    # ─────────────────────────────

    def _save_index(self):

        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)

        faiss.write_index(self.index, self.index_path)

    # ─────────────────────────────
    # 🧠 EMBEDDING
    # ─────────────────────────────

    def _embed(self, text):

        vec = self.model.encode([text])[0]

        return np.array(vec, dtype=np.float32)

    # ─────────────────────────────
    # 💾 STORE MEMORY
    # ─────────────────────────────

    def store(self, text, meta=None):

        entry = {
            "text": text,
            "timestamp": time.time(),
            "meta": meta or {}
        }

        self.memory.append(entry)

        # limite memoria
        if len(self.memory) > 2000:
            self.memory = self.memory[-2000:]

        # 🧠 embedding
        vec = self._embed(text)

        self.index.add(np.array([vec]))

        self._save()
        self._save_index()

    # ─────────────────────────────
    # 🔎 SEMANTIC RECALL
    # ─────────────────────────────

    def recall(self, query, k=5):

        if not self.memory:
            return []

        if not query:
            return self.memory[-k:]

        qvec = self._embed(query)

        D, I = self.index.search(
            np.array([qvec]),
            k
        )

        results = []

        for idx in I[0]:

            if idx == -1:
                continue

            if idx < len(self.memory):
                results.append(self.memory[idx])

        return resultsma