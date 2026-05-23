class SafetyLayer:

    def __init__(self):
        pass

    # ─────────────────────────────
    # 🧠 ANALISI INTENTI
    # ─────────────────────────────

    def check(self, plan: list):

        safe_plan = []

        for step in plan:

            tool = step.get("tool")

            # ❌ blocchi pericolosi
            if tool in ["format_disk", "delete_system", "shutdown_os"]:
                continue

            # ⚠️ limitazioni file system
            if tool == "write_file":
                path = step["args"].get("path", "")

                if ".." in path:
                    continue

            safe_plan.append(step)

        return safe_plan