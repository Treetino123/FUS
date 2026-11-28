"""End-to-end tests for Heads-Up CEO Multi-Agent Swarm OS (G2 HUD + Telegram + 5 Tracks)."""
import io
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from swarm.router import parse_ceo_command, pcm16_to_wav
from swarm.server import create_app
from swarm.store import SwarmStore


def _make_silence_wav(duration_ms: int = 200, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    n_frames = int(sample_rate * duration_ms / 1000)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


class TestSwarmE2E(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "test_swarm.db")
        self.store = SwarmStore(db_path=self.db_path)
        self.app = create_app(store=self.store, start_loops=False)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_five_employees_seeded_for_all_tracks(self):
        resp = self.client.get("/api/v2/agents")
        self.assertEqual(resp.status_code, 200)
        agents = resp.json()["agents"]
        codenames = {a["codename"] for a in agents}
        self.assertEqual(codenames, {"scout", "relay", "pulse", "ticker", "wire"})

    def test_budget_enforcement_blocks_runaway_agent(self):
        # Set pulse daily limit to 1
        conn = self.store._connect()
        conn.execute("UPDATE agents SET daily_action_limit = 1 WHERE codename = 'pulse'")
        conn.commit()
        conn.close()

        self.assertTrue(self.store.consume_budget("pulse", 1))
        self.assertFalse(self.store.consume_budget("pulse", 1))
        ag = self.store.get_agent("pulse")
        self.assertEqual(ag["status"], "BUDGET_EXCEEDED")

    def test_decision_resolve_and_cross_agent_delegation(self):
        # Create a Wire news card
        dec, created = self.store.create_decision(
            agent_codename="wire",
            headline="EU Solar Mandate Approved",
            hud_lines=["EU passes municipal PV rule", "Src: EU Energy", "Tap: Delegate -> Scout"],
            priority="HIGH",
            external_key="wire_test_001",
        )
        self.assertTrue(created)

        # Delegate from Wire -> Scout (mocking Scout's TED fetch so test is fast & deterministic)
        with patch.object(
            self.app.state.runtime.plugins["scout"],
            "heartbeat",
            return_value=[{
                "external_key": "scout_mock_de_1",
                "priority": "URGENT",
                "headline": "DE/FVE: Stadt Leonberg",
                "hud_lines": ["Buyer: Stadt Leonberg", "Bid: PV Campus", "Rec: 2x V1"],
                "full_detail": "German PV tender",
                "proposed_action_type": "DRAFT_TENDER_BID",
                "proposed_payload": {"country": "DE", "sector": "FVE", "authority": "Stadt Leonberg", "requested_kw": 100.0},
            }],
        ):
            r = self.client.post(
                f"/api/v2/decisions/{dec['id']}/delegate",
                json={"target_agent": "scout", "via": "G2_GLASSES", "instruction": "Find German PV tenders"},
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["delegated"]["status"], "DELEGATED")

        # Verify Scout created a new pending decision card and we can approve it from G2
        pending = self.client.get("/api/v2/decisions?status=PENDING").json()["decisions"]
        self.assertEqual(len(pending), 1)
        scout_dec_id = pending[0]["id"]

        r2 = self.client.post(
            f"/api/v2/decisions/{scout_dec_id}/resolve",
            json={"action": "APPROVED", "via": "G2_GLASSES", "note": "Offer 2x V1 trees"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["decision"]["status"], "APPROVED")
        self.assertEqual(r2.json()["decision"]["resolved_via"], "G2_GLASSES")

    def test_compound_voice_command_routing_and_pcm_upload(self):
        actions = parse_ceo_command("Pause Pulse and ask Scout for German tenders")
        self.assertEqual(len(actions), 2)
        self.assertEqual(actions[0]["action"], "PAUSE_AGENT")
        self.assertEqual(actions[0]["agent"], "pulse")
        self.assertEqual(actions[1]["action"], "DIRECTIVE")
        self.assertEqual(actions[1]["agent"], "scout")

        raw_pcm = b"\x00\x01" * 1600
        wav = pcm16_to_wav(raw_pcm)
        self.assertEqual(wav[:4], b"RIFF")

        with patch("swarm.server.transcribe_audio_bytes", return_value="Pause Pulse and ask Scout for German tenders"), \
             patch.object(self.app.state.runtime.plugins["scout"], "heartbeat", return_value=[]):
            resp = self.client.post(
                "/api/v2/voice",
                files={"audio": ("g2.wav", _make_silence_wav(), "audio/wav")},
                data={"via": "G2_GLASSES"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["ok"])
            self.assertEqual(self.store.get_agent("pulse")["status"], "PAUSED")

        # Empty audio fails explicitly with 422 (no fabricated fallback transcript)
        bad = self.client.post(
            "/api/v2/voice",
            files={"audio": ("empty.wav", b"", "audio/wav")},
            data={"via": "G2_GLASSES"},
        )
        self.assertEqual(bad.status_code, 422)

    def test_websocket_hud_receives_live_updates(self):
        with self.client.websocket_connect("/ws/hud") as ws:
            initial = ws.receive_json()
            self.assertEqual(initial["type"], "hud_update")
            self.assertIn("on duty", initial["payload"]["header"])

            # Toggling an active primary employee pushes a live update over WebSocket
            r = self.client.post("/api/v2/agents/scout/toggle")
            self.assertEqual(r.status_code, 200)
            pushed = ws.receive_json()
            self.assertEqual(pushed["type"], "hud_update")
            scout = next(a for a in pushed["payload"]["agents"] if a["codename"] == "scout")
            self.assertEqual(scout["status"], "PAUSED")


if __name__ == "__main__":
    unittest.main()
