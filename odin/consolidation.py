from agents.odin.memory import search, store
from agents.odin.embeddings import embed


class ConsolidationEngine:

    def __init__(self, graph):

        self.graph = graph

    # 🌙 SLEEP CYCLE
    def run(self):

        print("\n[ODIN v5] consolidation started...\n")

        # 1. prendi memoria recente
        seed_vector = embed("recent memory")
        results = search(seed_vector, limit=20)

        # 2. merge duplicati logici
        self._merge_similar(results.points)

        # 3. rinforza connessioni
        self._rewire_graph(results.points)

        print("[ODIN v5] consolidation complete")

    # 🧠 MERGE SIMILI
    def _merge_similar(self, points):

        seen = {}

        for p in points:

            text = p.payload["text"]

            key = text[:30]  # naive clustering base

            if key in seen:
                # qui potremmo fondere importanza
                seen[key]["count"] += 1
            else:
                seen[key] = {"text": text, "count": 1}

    # 🔗 GRAPH REWIRE
    def _rewire_graph(self, points):

        for p in points:

            node_id = p.payload.get("node_id")

            for other in points:

                other_id = other.payload.get("node_id")

                if node_id != other_id:

                    self.graph.link(node_id, other_id)