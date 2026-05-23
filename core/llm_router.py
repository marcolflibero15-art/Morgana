import os

# OpenAI (online)
from openai import OpenAI

# fallback locale (Ollama / LM Studio via HTTP)
import requests


class LLMRouter:

    def __init__(self):

        self.openai_client = None

        if os.getenv("OPENAI_API_KEY"):
            self.openai_client = OpenAI()

        self.local_url = os.getenv("LOCAL_LLM_URL", "http://localhost:11434/api/generate")

    # 🧠 MAIN ENTRY
    def generate(self, prompt: str):

        # 🌐 1. ONLINE FIRST
        if self.openai_client:
            try:
                return self._openai(prompt)
            except Exception:
                pass  # fallback automatico

        # 🧠 2. OFFLINE FALLBACK
        return self._local(prompt)

    # 🌐 OPENAI
    def _openai(self, prompt: str):

        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Sei Morgana, un assistente AI chiaro, naturale e diretto."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7
        )

        return response.choices[0].message.content

    # 🧠 LOCAL (OLLAMA / LM STUDIO)
    def _local(self, prompt: str):

        try:
            r = requests.post(
                self.local_url,
                json={
                    "model": "llama3",
                    "prompt": prompt,
                    "stream": False
                }
            )

            return r.json().get("response", "")

        except Exception:
            return "Non riesco a rispondere in questo momento."