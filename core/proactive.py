import time
import random


class ProactiveEngine:

    def __init__(self, odin, voice, llm):

        self.odin = odin
        self.voice = voice
        self.llm = llm

        self.last_interaction = time.time()

    def should_intervene(self):

        if time.time() - self.last_interaction < 60:
            return False

        return random.random() < 0.15

    def generate(self):

        memories = self.odin.recall("user activity")

        prompt = f"""
Sei Morgana proattiva.

MEMORIA:
{memories}

Decidi se dire qualcosa di utile.
Se non serve dire nulla, rispondi NONE.
"""

        return self.llm.generate(prompt)

    def run(self, interval=30, callback=None):

        while True:

            time.sleep(interval)

            if self.should_intervene():

                msg = self.generate()

                if msg and "none" not in msg.lower():

                    try:
                        self.voice.speak(msg)
                    except:
                        pass

                    if callback:
                        callback(msg)

                    self.last_interaction = time.time()