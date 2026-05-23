import time
import threading

from core.wake_word import WakeWordListenerV3
from core.cognitive.orchestrator import Orchestrator


class MorganaDaemon:

    def __init__(self, odin, thor, morgana):

        self.odin = odin
        self.thor = thor
        self.morgana = morgana

        # 🧠 cervello centrale unico
        self.orchestrator = Orchestrator(
            odin=self.odin,
            thor=self.thor,
            morgana=self.morgana
        )

        # 🎧 sistema audio
        self.listener = WakeWordListenerV3()

        self.running = False

    # ─────────────────────────────
    # 🚀 START
    # ─────────────────────────────

    def start(self):

        self.running = True

        print("[DAEMON] Running...")

        def on_wake(payload):

            text = payload.get("text", "")
            language = payload.get("language", "unknown")

            # 🧠 pipeline unica
            response = self.orchestrator.run(text)

            self._handle_response(response, text, language)

        # 🎧 thread audio
        audio_thread = threading.Thread(
            target=self.listener.listen,
            args=(on_wake,),
            daemon=True
        )

        audio_thread.start()

        # 🧠 main loop leggero
        try:

            while self.running:
                time.sleep(0.5)

        except KeyboardInterrupt:
            self.stop()

    # ─────────────────────────────
    # 🧠 OUTPUT HANDLER
    # ─────────────────────────────

    def _handle_response(self, response, raw_text, language):

        # se è stringa semplice
        if isinstance(response, str):

            print("[MORGANA]:", response)
            return

        # se è dict strutturato
        mode = response.get("mode", "chat")

        if mode == "chat":

            print("[MORGANA]:", response.get("text", ""))

        elif mode == "tool":

            print("[THOR]:", response.get("result", ""))

        elif mode == "memory":

            print("[ODIN]:", response.get("memory", ""))

        else:

            print("[MORGANA]:", response)

    # ─────────────────────────────
    # 🛑 STOP
    # ─────────────────────────────

    def stop(self):

        self.running = False

        print("[DAEMON] Stopped")