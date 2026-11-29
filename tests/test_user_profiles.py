"""End-to-end tests for User Accounts, Profiles, Isolation, Even SSO, Start Fresh Reset & Deletion."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from swarm.server import create_app
from swarm.store import SwarmStore


class TestUserProfiles(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "test_profiles.db")
        self.store = SwarmStore(db_path=self.db_path)
        self.app = create_app(store=self.store, start_loops=False, undo_delay_sec=0.1)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_signup_fresh_workspace_isolation_and_spoof_prevention(self):
        alice = TestClient(self.app)
        bob = TestClient(self.app)

        # 1. Alice signs up -> brand-new clean-slate workspace (0 agents, onboarded=False)
        r_a = alice.post(
            "/api/v2/auth/signup",
            json={
                "full_name": "Alice Nováková",
                "email": "alice@example.com",
                "password": "correct-horse-battery",
                "role_title": "Agency Founder",
            },
        )
        self.assertEqual(r_a.status_code, 200)
        a_user = r_a.json()["user"]
        self.assertEqual(a_user["full_name"], "Alice Nováková")
        self.assertEqual(len(r_a.json()["hud"]["agents"]), 0)
        self.assertFalse(r_a.json()["hud"]["workspace"]["onboarded"])

        # Alice hires a private helper
        alice.post(
            "/api/v2/agents",
            json={"display_name": "AliceBot", "role": "News", "agent_type": "news_watcher", "config": {"topics": ["Design"]}},
        )

        # 2. Bob signs up -> completely separate empty workspace
        r_b = bob.post(
            "/api/v2/auth/signup",
            json={
                "full_name": "Bob Smith",
                "email": "bob@example.com",
                "password": "super-secret-password",
            },
        )
        self.assertEqual(r_b.status_code, 200)
        self.assertEqual(len(r_b.json()["hud"]["agents"]), 0)

        # 3. Cross-tenant spoof attempt: Bob tries to read Alice's workspace via X-Workspace-Id header
        spoof = bob.get("/api/v2/agents", headers={"X-Workspace-Id": a_user["workspace_id"]})
        self.assertEqual(spoof.status_code, 200)
        # Authenticated session strictly pins Bob to Bob's own empty workspace!
        self.assertEqual(spoof.json()["agents"], [])

        # Duplicate email rejected cleanly
        dup = bob.post(
            "/api/v2/auth/signup",
            json={"full_name": "Clone", "email": "ALICE@example.com", "password": "another-password"},
        )
        self.assertEqual(dup.status_code, 400)

    def test_login_logout_profile_edit_reset_and_delete(self):
        c = TestClient(self.app)
        c.post(
            "/api/v2/auth/signup",
            json={"full_name": "Jakub", "email": "jakub@example.com", "password": "password1234"},
        )
        # Add helper + card + artifact
        c.post("/api/v2/onboarding/apply-pack", json={"pack_id": "founder"})
        self.assertEqual(len(c.get("/api/v2/agents").json()["agents"]), 3)

        # Edit profile
        upd = c.patch(
            "/api/v2/profile",
            json={
                "full_name": "Jakub Lustyk",
                "role_title": "CEO",
                "bio_context": "Building Even G2 AI workflows",
                "avatar_color": "#059669",
            },
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["user"]["full_name"], "Jakub Lustyk")
        self.assertEqual(upd.json()["user"]["avatar_color"], "#059669")

        # Start Fresh reset wipes helpers back to 0 while keeping profile logged in
        rst = c.post("/api/v2/profile/reset")
        self.assertEqual(rst.status_code, 200)
        self.assertEqual(len(rst.json()["hud"]["agents"]), 0)
        self.assertFalse(rst.json()["hud"]["workspace"]["onboarded"])

        # Logout revokes session
        c.post("/api/v2/auth/logout")
        self.assertFalse(c.get("/api/v2/auth/me").json()["authenticated"])

        # Wrong password rejected
        bad = c.post("/api/v2/auth/login", json={"email": "jakub@example.com", "password": "wrong"})
        self.assertEqual(bad.status_code, 401)

        # Correct login succeeds
        ok = c.post("/api/v2/auth/login", json={"email": "jakub@example.com", "password": "password1234"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["user"]["full_name"], "Jakub Lustyk")

        # Delete account permanently removes user & workspace
        dl = c.delete("/api/v2/profile")
        self.assertEqual(dl.status_code, 200)
        self.assertFalse(c.get("/api/v2/auth/me").json()["authenticated"])
        again = c.post("/api/v2/auth/login", json={"email": "jakub@example.com", "password": "password1234"})
        self.assertEqual(again.status_code, 401)

    def test_even_app_zero_password_sso(self):
        c = TestClient(self.app)
        r1 = c.post("/api/v2/auth/even-sso", json={"even_uid": "884422", "full_name": "Eva"})
        self.assertEqual(r1.status_code, 200)
        ws1 = r1.json()["user"]["workspace_id"]
        self.assertEqual(ws1, "even_884422")

        # Calling SSO again returns the exact same profile & workspace
        r2 = c.post("/api/v2/auth/even-sso", json={"even_uid": "884422", "full_name": "Eva"})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["user"]["user_id"], r1.json()["user"]["user_id"])


if __name__ == "__main__":
    unittest.main()
