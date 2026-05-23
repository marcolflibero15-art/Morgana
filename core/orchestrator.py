class Orchestrator:

    def __init__(self, odin, thor, morgana):

        self.odin = odin
        self.thor = thor
        self.morgana = morgana

    def run(self, text):

        # 🧠 salva sempre
        self.odin.store(text)

        intent = self._classify(text)

        if intent == "tool":

            result = self.thor.execute(text)

            return self.morgana.respond(result)

        memory = self.odin.recall(text)

        response = self.morgana.chat(text, memory)

        return self.morgana.respond(response)

    def _classify(self, text):

        text = text.lower()

        tools = ["apri", "open", "run", "esegui", "start", "cerca"]

        if any(t in text for t in tools):
            return "tool"

        return "chat"