"""Comprehensive tests for the Non-Technical Multi-Workspace Swarm UX (Workstreams A–D)."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from swarm.agents.custom import MarketGuardrailAgent, classify_market_assets, is_safe_public_url
from swarm.router import parse_ceo_command, propose_agents_from_goal
from swarm.server import create_app
from swarm.store import SwarmStore


class TestUniversalSwarmUX(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "test_universal.db")
        self.store = SwarmStore(db_path=self.db_path)
        self.app = create_app(store=self.store, start_loops=False, undo_delay_sec=0.25)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_clean_slate_workspace_isolation_and_conversational_hiring(self):
        ws = {"X-Workspace-Id": "even_99881"}
        # 1. Brand-new Even user starts clean-slate (0 helpers, not yet onboarded)
        snap = self.client.get("/api/v2/hud/state", headers=ws).json()
        self.assertEqual(len(snap["agents"]), 0)
        self.assertFalse(snap["workspace"]["onboarded"])
        self.assertTrue(len(snap["workspace"]["pairing_code"]) == 6)

        # 2. Conversational hiring proposes realistic helpers + G2 preview cards
        prop = self.client.post(
            "/api/v2/agents/propose",
            json={"goal": "Alert me if Bitcoin or Nvidia moves 5% and watch Stripe billing news"},
        )
        self.assertEqual(prop.status_code, 200)
        proposals = prop.json()["proposals"]
        self.assertGreaterEqual(len(proposals), 2)
        types = {p["agent_type"] for p in proposals}
        self.assertIn("market_guardrail", types)
        self.assertIn("news_watcher", types)
        self.assertIn("preview_card", proposals[0])

        # 3. Hire a custom helper named Maya in workspace even_99881
        r = self.client.post(
            "/api/v2/agents",
            headers=ws,
            json={
                "display_name": "Maya",
                "role": "Watches Stripe & OpenAI launches",
                "agent_type": "news_watcher",
                "action_mode": "SAVE",
                "daily_action_limit": 5,
                "config": {"topics": ["Stripe", "OpenAI"]},
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["agent"]["codename"], "maya")

        # Default workspace stays completely isolated
        default_agents = self.client.get("/api/v2/agents").json()["agents"]
        self.assertNotIn("maya", {a["codename"] for a in default_agents})

        # 4. Colloquial command routes dynamically to custom helper Maya
        cmd = self.client.post(
            "/api/v2/command",
            headers=ws,
            json={"text": "Mute Maya", "via": "G2_GLASSES"},
        )
        self.assertEqual(cmd.status_code, 200)
        maya = self.store.get_agent("maya", workspace_id="even_99881")
        self.assertEqual(maya["status"], "PAUSED")

    def test_market_guardrail_plain_english_and_signal_gating(self):
        cryptos, equities = classify_market_assets(["Bitcoin", "Solana", "Apple", "Nvidia", "Euro to Dollar"])
        self.assertEqual([c[0] for c in cryptos], ["bitcoin", "solana"])
        self.assertEqual([e[0] for e in equities], ["AAPL", "NVDA", "EURUSD=X"])

        # Calm market (+0.4%) must emit 0 cards during background heartbeat (anti-fatigue)
        agent = MarketGuardrailAgent()
        calm_quotes = [{"symbol": "BTC", "label": "BTC", "price": 90000.0, "pct": 0.4, "kind": "crypto"}]
        with patch.object(agent, "_fetch_crypto", return_value=calm_quotes), \
             patch.object(agent, "_fetch_equities", return_value=[]):
            bg_cards = agent.heartbeat({"assets": ["Bitcoin"], "alert_pct": 5.0, "_manual": False})
            self.assertEqual(bg_cards, [])

            # Manual "Check now" returns a clean calm snapshot
            manual_cards = agent.heartbeat({"assets": ["Bitcoin"], "alert_pct": 5.0, "_manual": True})
            self.assertEqual(len(manual_cards), 1)
            self.assertEqual(manual_cards[0]["action_verb"], "Save")

        # Sharp move (-6.2%) breaks guardrail on background heartbeat!
        sharp_quotes = [{"symbol": "BTC", "label": "BTC", "price": 84000.0, "pct": -6.2, "kind": "crypto"}]
        with patch.object(agent, "_fetch_crypto", return_value=sharp_quotes), \
             patch.object(agent, "_fetch_equities", return_value=[]):
            alert_cards = agent.heartbeat({"assets": ["Bitcoin"], "alert_pct": 5.0, "_manual": False})
            self.assertEqual(len(alert_cards), 1)
            self.assertEqual(alert_cards[0]["priority"], "URGENT")

    def test_ssrf_guard_blocks_private_urls(self):
        self.assertFalse(is_safe_public_url("http://127.0.0.1:8090/api/v2/health"))
        self.assertFalse(is_safe_public_url("http://localhost/admin"))
        self.assertFalse(is_safe_public_url("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(is_safe_public_url("file:///etc/passwd"))

    def test_honest_artifacts_and_undo_buffer(self):
        ws = {"X-Workspace-Id": "user_undo"}
        # Apply Founder starter pack
        pack = self.client.post("/api/v2/onboarding/apply-pack", headers=ws, json={"pack_id": "founder"})
        self.assertEqual(pack.status_code, 200)

        # 1. Approve a SAVE card -> creates a real viewable SAVED_BRIEF artifact
        dec_save, _ = self.store.create_decision(
            agent_codename="intel",
            headline="Stripe updated billing tiers",
            hud_lines=["From TechCrunch", "Tap to save brief & link"],
            full_detail="Stripe updated billing tiers\nLink: https://example.com/stripe",
            proposed_payload={"title": "Stripe updated billing tiers", "source": "TechCrunch", "link": "https://example.com/stripe"},
            action_verb="Save",
            action_mode="SAVE",
            workspace_id="user_undo",
        )
        r = self.client.post(f"/api/v2/decisions/{dec_save['id']}/resolve", headers=ws, json={"action": "APPROVED", "via": "G2_GLASSES"})
        self.assertEqual(r.status_code, 200)
        artifacts = self.client.get("/api/v2/artifacts", headers=ws).json()["artifacts"]
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]["kind"], "SAVED_BRIEF")
        self.assertEqual(artifacts[0]["source_url"], "https://example.com/stripe")

        # 2. Approve a SEND card -> enters PENDING_UNDO grace window, and Undo cancels before sending!
        dec_send, _ = self.store.create_decision(
            agent_codename="relay",
            headline="TG Anna: Move to 3pm?",
            hud_lines=["From: Anna", "Draft: 3pm works!"],
            proposed_payload={"sender_name": "Anna", "draft_reply": "3pm works!"},
            action_verb="Send",
            action_mode="SEND",
            workspace_id="user_undo",
        )
        r2 = self.client.post(f"/api/v2/decisions/{dec_send['id']}/resolve", headers=ws, json={"action": "APPROVED", "via": "G2_GLASSES"})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["decision"]["status"], "PENDING_UNDO")

        # Undo cancels it cleanly!
        r_undo = self.client.post(f"/api/v2/decisions/{dec_send['id']}/undo", headers=ws)
        self.assertEqual(r_undo.status_code, 200)
        self.assertEqual(r_undo.json()["decision"]["status"], "PENDING")

    def test_telegram_two_tap_pairing_and_inbound_webhook(self):
        ws_id = "user_pair_test"
        ws_data = self.store.ensure_workspace(ws_id)
        code = ws_data["pairing_code"]

        # Simulate Telegram receiving `/start pair_<CODE>` from chat 777123
        asyncio.run(
            self.app.state.runtime._on_telegram_message("Jakub", f"/start pair_{code}", 101, chat_id="777123")
        )
        updated = self.store.get_workspace(ws_id)
        self.assertEqual(updated["telegram_chat_id"], "777123")

        # Inbound no-code Zapier/Make webhook creates a live card on user's workspace
        wh = self.client.post(
            f"/api/v2/webhooks/in/{updated['webhook_token']}",
            json={
                "headline": "New Calendly booking: Anna",
                "context": "Tomorrow at 14:00 · Intro call",
                "source": "Zapier",
                "priority": "HIGH",
                "action_verb": "Save",
            },
        )
        self.assertEqual(wh.status_code, 200)
        pending = self.client.get("/api/v2/decisions?status=PENDING", headers={"X-Workspace-Id": ws_id}).json()["decisions"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["headline"], "New Calendly booking: Anna")

    def test_focus_mode_undo_voice_and_glasses_off_catchup(self):
        ws = {"X-Workspace-Id": "user_ergo"}
        self.client.post("/api/v2/onboarding/apply-pack", headers=ws, json={"pack_id": "founder"})

        # Voice: "Snooze everything for 1 hour" -> Focus Mode ON
        res = self.client.post("/api/v2/command", headers=ws, json={"text": "Snooze everything for 1 hour", "via": "G2_GLASSES"})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(self.store.get_workspace("user_ergo")["focus_mode"])

        # Glasses placed in case -> pending item arrives -> glasses put back on -> calm catch-up note appears
        self.client.post("/api/v2/workspace/device", headers=ws, json={"is_in_case": True, "battery_level": 78})
        self.store.create_decision(
            agent_codename="intel",
            headline="New Even G2 SDK released",
            hud_lines=["SDK v0.0.17 out now"],
            workspace_id="user_ergo",
        )
        self.client.post("/api/v2/workspace/device", headers=ws, json={"is_wearing": True, "is_in_case": False, "battery_level": 77})
        snap = self.client.get("/api/v2/hud/state", headers=ws).json()
        self.assertIn("1 item waited", snap["catchup_note"])

    def test_colloquial_parser_handles_natural_speech(self):
        agents = [
            {"codename": "maya", "display_name": "Maya", "role": "Stripe News", "agent_type": "news_watcher", "keywords": ["maya", "stripe"]},
            {"codename": "coins", "display_name": "Coins", "role": "Crypto Guardrail", "agent_type": "market_guardrail", "keywords": ["coins", "bitcoin"]},
        ]
        a1 = parse_ceo_command("shut up the crypto guy", agents=agents)
        self.assertEqual(a1[0]["action"], "PAUSE_AGENT")
        self.assertEqual(a1[0]["agent"], "coins")

        a2 = parse_ceo_command("bring that back", agents=agents)
        self.assertEqual(a2[0]["action"], "UNDO_LAST")


if __name__ == "__main__":
    unittest.main()
