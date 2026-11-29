"""Base interface for all AI helpers in the swarm."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class BaseAgent(ABC):
    codename: str = ""
    display_name: str = ""

    @abstractmethod
    def heartbeat(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Runs on the helper's check schedule (or manual Check Now).
        `config` may contain `_manual=True` when explicitly triggered by the user,
        and `_instructions` / `_action_mode` from the agent record.
        Returns a list of DecisionCard specs ready for SwarmStore.create_decision().
        """
        raise NotImplementedError

    def execute_decision(self, decision: Dict[str, Any], note: str = "") -> str:
        """Executes an approved decision and returns a concise 1-2 line status summary."""
        return f"{self.display_name} completed: {decision.get('headline', '')}"

    def execute_with_artifact(
        self, decision: Dict[str, Any], note: str = "", agent_row: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """
        Executes an approved decision and optionally returns an Artifact spec
        (kind, title, content, source_url, metadata, status) so the user can inspect
        the concrete draft or saved brief in Phone/Web HQ.
        """
        summary = self.execute_decision(decision, note=note)
        return summary, None

    def handle_directive(self, directive: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """Handles a direct CEO voice/Telegram directive routed to this helper."""
        return {
            "reply": f"{self.display_name} received: {directive}",
            "decisions": [],
        }
