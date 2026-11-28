"""Base interface for all Paperclip-style AI employees in the swarm."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseAgent(ABC):
    codename: str = ""
    display_name: str = ""

    @abstractmethod
    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Runs on the employee's heartbeat schedule.
        Returns a list of DecisionCard specs ready for SwarmStore.create_decision().
        """
        raise NotImplementedError

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        """Executes an approved decision and returns a concise 1-2 line status summary."""
        return f"{self.display_name} executed: {decision.get('headline', '')}"

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """Handles a direct CEO voice/Telegram directive routed to this employee."""
        return {
            "reply": f"{self.display_name} received directive: {directive}",
            "decisions": [],
        }
