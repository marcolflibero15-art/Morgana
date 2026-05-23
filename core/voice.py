class Voice:

    def __init__(self):
        pass

    def speak(self, text: str):

        # placeholder TTS (per ora console)
        text = text.strip()

        if not text:
            return

        print(f"\n[MORGANA VOICE]: {text}")