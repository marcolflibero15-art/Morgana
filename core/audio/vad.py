import webrtcvad
import numpy as np


class VAD:

    def __init__(self):

        self.sample_rate = 16000

        # 0 = permissivo
        self.vad = webrtcvad.Vad(0)

    # ─────────────────────────────
    # 🎧 CHECK VOICE
    # ─────────────────────────────

    def is_speech(self, audio):

        try:

            # float32 → int16
            audio_int16 = (audio * 32767).astype(np.int16)

            # webrtcvad vuole frame piccoli precisi
            frame_duration = 30  # ms

            frame_size = int(
                self.sample_rate * frame_duration / 1000
            )

            audio_int16 = audio_int16[:frame_size]

            if len(audio_int16) < frame_size:
                return False

            return self.vad.is_speech(
                audio_int16.tobytes(),
                self.sample_rate
            )

        except Exception as e:

            print("[VAD ERROR]", e)

            return False