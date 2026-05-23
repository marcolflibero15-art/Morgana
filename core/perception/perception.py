import numpy as np

from core.whisper_stt import WhisperSTT


class PerceptionLayer:

    def __init__(self):

        self.whisper = WhisperSTT()

    # ─────────────────────────────
    # 🎧 PROCESS AUDIO
    # ─────────────────────────────

    def process_audio(self, audio):

        try:

            audio = np.array(audio, dtype=np.float32)

            if len(audio) == 0:
                return None

            # 🔥 filtro rumore base
            energy = np.mean(np.abs(audio))

            if energy < 0.01:
                return None

            result = self.whisper.transcribe(audio)

            if not result:
                return None

            return result

        except Exception as e:

            print("[PERCEPTION ERROR]", e)

            return None