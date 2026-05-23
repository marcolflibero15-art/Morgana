class CommandController:

    def __init__(self):

        self.running = True

    # ─────────────────────────────
    # 🧠 SYSTEM COMMANDS
    # ─────────────────────────────

    def check(self, text: str):

        text = text.lower().strip()

        if "stop morgana" in text:
            self.running = False
            return {"action": "shutdown"}

        if "exit morgana" in text:
            self.running = False
            return {"action": "shutdown"}

        if text == "debug mode":
            return {"action": "debug"}

        return None