class IntentClassifier:

    def __init__(self):

        # keyword-based (prima versione stabile)
        self.rules = {
            "finance": ["money", "budget", "spend", "income", "eur", "euro", "cost"],
            "news": ["news", "world", "politics", "today", "update"],
            "emergency": ["help", "emergency", "call", "urgent", "police", "ambulance"],
            "thor": ["open", "start", "run", "execute", "file", "desktop", "search", "!run"],
            "health": ["health", "diet", "food", "calories", "sick", "doctor"],
        }

    # ─────────────────────────────
    # 🧠 CLASSIFY INTENT
    # ─────────────────────────────

    def classify(self, text: str):

        text = text.lower()

        scores = {}

        for intent, keywords in self.rules.items():

            score = 0

            for kw in keywords:
                if kw in text:
                    score += 1

            scores[intent] = score

        # 🧠 migliore intent
        best = max(scores, key=scores.get)

        # ❌ se nessuna corrispondenza
        if scores[best] == 0:
            return {
                "intent": "chat",
                "confidence": 0.0
            }

        return {
            "intent": best,
            "confidence": scores[best] / len(self.rules[best])
        }