from core.tools.base import BaseTool


class FinanceTool(BaseTool):

    def execute(self, payload):

        action = payload.get("action")

        if action == "sum":

            return {
                "result": sum(payload.get("numbers", []))
            }

        if action == "budget":

            income = payload.get("income", 0)
            expenses = payload.get("expenses", 0)

            return {
                "balance": income - expenses
            }

        return {"error": "unknown finance action"}