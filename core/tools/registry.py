from core.tools.finance import FinanceTool
from core.tools.news import NewsTool
from core.tools.emergency import EmergencyTool
from core.tools.base import BaseTool


class ToolRegistry:

    def __init__(self):

        # 🧠 container tools
        self.tools = {}

        # ⚡ auto-register default tools
        self._register_defaults()

    # ─────────────────────────────
    # 📦 REGISTER TOOL
    # ─────────────────────────────

    def register(self, name: str, tool: BaseTool):

        self.tools[name] = tool

    # ─────────────────────────────
    # 🚀 DEFAULT TOOLS
    # ─────────────────────────────

    def _register_defaults(self):

        self.register("finance", FinanceTool())
        self.register("news", NewsTool())
        self.register("emergency", EmergencyTool())

    # ─────────────────────────────
    # ⚡ EXECUTE TOOL
    # ─────────────────────────────

    def run(self, name: str, payload: dict):

        tool = self.tools.get(name)

        if not tool:
            return {
                "status": "error",
                "message": f"Tool '{name}' not found"
            }

        try:
            return tool.execute(payload)

        except Exception as e:

            return {
                "status": "error",
                "tool": name,
                "message": str(e)
            }

    # ─────────────────────────────
    # 🔎 LIST TOOLS (DEBUG / UI)
    # ─────────────────────────────

    def list_tools(self):

        return list(self.tools.keys())