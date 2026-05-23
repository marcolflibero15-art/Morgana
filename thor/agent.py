import os
import webbrowser
import pyautogui
import time


class Thor:

    def __init__(self):
        pass

    # ─────────────────────────────
    # ⚡ ACTIONS
    # ─────────────────────────────

    def act(self, action: dict):

        t = action.get("type")

        if t == "open_app":
            return self._open(action)

        if t == "web_search":
            return self._search(action)

        if t == "read_file":
            return self._read(action)

        if t == "write_file":
            return self._write(action)

        if t == "desktop_snapshot":
            return self._snapshot()

        return {"error": "unknown action"}

    # ─────────────────────────────
    # 🖥 SNAPSHOT (DESKTOP AWARENESS BASE)
    # ─────────────────────────────

    def _snapshot(self):

        screen = pyautogui.screenshot()

        path = "memory/desktop.png"
        screen.save(path)

        return {
            "status": "captured",
            "path": path,
            "timestamp": time.time()
        }

    # ─────────────────────────────
    # 🌐 WEB
    # ─────────────────────────────

    def _search(self, action):

        q = action.get("query", "")
        webbrowser.open(f"https://google.com/search?q={q}")

        return {"status": "searched", "query": q}

    # ─────────────────────────────
    # 📁 FILE
    # ─────────────────────────────

    def _read(self, action):

        path = action.get("path", "")

        if not os.path.exists(path):
            return {"error": "not found"}

        with open(path, "r", encoding="utf-8") as f:
            return {"content": f.read()[:2000]}

    def _write(self, action):

        path = action.get("path", "")
        content = action.get("content", "")

        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

        return {"status": "written"}

    # ─────────────────────────────
    # 🖥 APP
    # ─────────────────────────────

    def _open(self, action):

        os.startfile(action.get("path", ""))
        return {"status": "opened"}