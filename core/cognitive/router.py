class CognitiveRouter:

    def __init__(self):

        self.routes = {
            "chat": self.chat,
            "command": self.command,
            "system": self.system
        }

    # ─────────────────────────────
    # 🧠 MAIN DISPATCH
    # ─────────────────────────────

    def route(self, text, context=None):

        intent = self.classify(text)

        handler = self.routes.get(intent, self.chat)

        return handler(text, context)

    # ─────────────────────────────
    # 🧠 INTENT CLASSIFIER (SEMPLICE VERSION)
    # ─────────────────────────────

    def classify(self, text):

        text = text.lower()

        if text.startswith("!"):
            return "command"

        if any(k in text for k in ["open", "run", "start"]):
            return "system"

        return "chat"

    # ─────────────────────────────
    # 💬 CHAT MODE
    # ─────────────────────────────

    def chat(self, text, context):

        return {
            "mode": "chat",
            "text": text
        }

    # ─────────────────────────────
    # ⚙️ COMMAND MODE
    # ─────────────────────────────

    def command(self, text, context):

        return {
            "mode": "command",
            "command": text
        }

    # ─────────────────────────────
    # 🖥 SYSTEM MODE
    # ─────────────────────────────

    def system(self, text, context):

        return {
            "mode": "system",
            "action": text
        }