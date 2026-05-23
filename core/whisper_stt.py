import whisper
import sounddevice as sd
import numpy as np


class WhisperSTT:

    def __init__(self, model_size="base"):

        print("[WHISPER] Loading model...")

        self.model = whisper.load_model(model_size)

        self.sample_rate = 16000

    # ─────────────────────────────
    # 🎤 LIVE COMMAND
    # ─────────────────────────────

    def listen_once(self, duration=4):

        print("[WHISPER] Listening command...")

        audio = sd.rec(
            int(duration * self.sample_rate),
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32"
        )

        sd.wait()

        audio = audio.flatten()

        return self.transcribe(audio)

    # ─────────────────────────────
    # 🧠 TRANSCRIBE AUDIO
    # ─────────────────────────────

    def transcribe(self, audio):

        try:

            # 🔧 sicurezza formato
            audio = np.array(audio, dtype=np.float32)

            # 🔧 evita audio vuoto
            if len(audio) == 0:
                return None

            # 🔧 normalizzazione
            audio = audio / np.max(np.abs(audio) + 1e-6)

            result = self.model.transcribe(
                audio,
                fp16=False
            )

            text = result.get("text", "").strip()

            if not text:
                return None

            return {
                "text": text,
                "language": result.get("language", "unknown")
            }

        except Exception as e:

            print("[WHISPER ERROR]", e)

            return None