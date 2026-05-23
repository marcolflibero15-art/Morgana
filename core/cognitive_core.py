class CognitiveCore:

    def __init__(self, llm, odin, tools, thor):

        self.llm = llm
        self.odin = odin
        self.tools = tools
        self.thor = thor

        self.state = {
            "last_intent": None,
            "last_tool": None
        }

    # ─────────────────────────────
    # 🧠 MAIN DECISION FUNCTION
    # ─────────────────────────────

    def process(self, input_data):

        # input può essere string o dict (wake system)
        if isinstance(input_data, dict):
            text = input_data.get("text", "")
        else:
            text = input_data

        # 🧠 1. memoria contestuale
        memories = self.odin.recall(text)

        # 🧠 2. decisione LLM (NON keyword)
        decision_prompt = f"""
Sei il cervello di Morgana.

UTENTE:
{text}

MEMORIA:
{memories}

Devi decidere UNA azione:

- chat
- tool:finance
- tool:news
- tool:health
- tool:emergency
- thor

Rispondi SOLO in formato:
type: ...
payload: ...
"""

        decision = self.llm.generate(decision_prompt)

        return self._execute(decision, text, memories)

    # ─────────────────────────────
    # ⚡ EXECUTION LAYER
    # ─────────────────────────────

    def _execute(self, decision, text, memories):

        decision = decision.lower()

        # 🧠 CHAT
        if "type: chat" in decision:
            return {
                "mode": "chat",
                "response": text,
                "memories": memories
            }

        # 💰 FINANCE
        if "finance" in decision:
            return self.tools.run("finance", {"text": text})

        # 📰 NEWS
        if "news" in decision:
            return self.tools.run("news", {"query": text})

        # 🏥 HEALTH
        if "health" in decision:
            return self.tools.run("health", {"text": text})

        # 🚨 EMERGENCY (SAFE)
        if "emergency" in decision:
            return self.tools.run("emergency", {"action": text})

        # ⚡ THOR
        if "thor" in decision:
            return self.thor.act({"type": "auto", "text": text})

        return {
            "mode": "fallback",
            "text": text
        }