from core.tools.base import BaseTool


class EmergencyTool(BaseTool):

    def execute(self, payload: dict):

        """
        ⚠️ EMERGENCY TOOL RULES:
        - non esegue chiamate reali
        - non contatta servizi esterni
        - registra solo richiesta
        - richiede conferma umana
        """

        action = payload.get("action", "unknown")

        # 🧠 log dell'emergenza (futuro: Odin memory)
        log_entry = {
            "type": "emergency_request",
            "action": action,
            "details": payload,
            "status": "pending_user_confirmation"
        }

        # ❗ NON ESEGUI NIENTE AUTOMATICAMENTE
        return {
            "status": "blocked_for_safety",
            "message": "Emergency request received but NOT executed",
            "log": log_entry,
            "next_step": "manual_confirmation_required"
        }