import sounddevice as sd
import numpy as np
import queue
import time

from core.perception.perception import PerceptionLayer


class WakeWordListenerV3:

    def __init__(self):

        self.q = queue.Queue()

        self.sample_rate = 16000

        self.perception = PerceptionLayer()

        self.recording = False
        self.silence_counter = 0

        # 🎧 thresholds
        self.voice_threshold = 0.02
        self.max_silence = 15

        # 🧠 wake word
        self.wake_word = "morgana"

        self.last_wake = 0
        self.cooldown_sec = 2

    # ─────────────────────────────
    # 🎧 CALLBACK
    # ─────────────────────────────

    def _callback(self, indata, frames, time_info, status):

        self.q.put(indata.copy())

    # ─────────────────────────────
    # 🧠 MAIN LOOP
    # ─────────────────────────────

    def listen(self, on_wake):

        print("[AUDIO V4] Listening...")

        with sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            callback=self._callback
        ):

            audio_buffer = []

            while True:

                try:
                    data = self.q.get(timeout=1)
                except:
                    continue

                chunk = data.flatten()

                energy = np.mean(np.abs(chunk))

                print("[ENERGY]", energy)

                # ───────────────────────
                # 🎤 VOICE START
                # ───────────────────────

                if energy > self.voice_threshold:

                    self.recording = True
                    self.silence_counter = 0

                    audio_buffer.extend(chunk)

                # ───────────────────────
                # 🔇 SILENCE
                # ───────────────────────

                elif self.recording:

                    self.silence_counter += 1

                    audio_buffer.extend(chunk)

                    # fine frase
                    if self.silence_counter > self.max_silence:

                        self.recording = False
                        self.silence_counter = 0

                        audio = np.array(
                            audio_buffer,
                            dtype=np.float32
                        )

                        audio_buffer = []

                        print("[TRANSCRIBING...]")

                        result = self.perception.process_audio(audio)

                        if not result:
                            continue

                        text = result.get(
                            "text",
                            ""
                        ).lower().strip()

                        language = result.get(
                            "language",
                            "unknown"
                        )

                        print("[HEARD]", text, "|", language)

                        # ───────────────────
                        # 🧠 WAKE WORD
                        # ───────────────────

                        if self.wake_word in text:

                            now = time.time()

                            if now - self.last_wake < self.cooldown_sec:
                                continue

                            self.last_wake = now

                            print("[WAKE DETECTED]")

                            on_wake({
                                "text": text,
                                "language": language
                            })