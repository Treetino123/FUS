import base64
import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

from config import Config
import database
import web_dashboard
from hr_recruiter import HRRecruiter
from mailer import Mailer
from social_content import SocialPublisher
from tender_scanner import TenderScanner
from web_radar import WebConceptRadar


class TestFUSCoreAndSecurity(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "test_leads.db")
        self.env_path = Path(self.tmpdir.name) / ".env"
        self.orig_db_path = Config.DATABASE_PATH
        self.orig_env_path = web_dashboard.ENV_PATH
        Config.DATABASE_PATH = self.db_path
        web_dashboard.ENV_PATH = self.env_path
        database.init_db()

    def tearDown(self):
        Config.DATABASE_PATH = self.orig_db_path
        web_dashboard.ENV_PATH = self.orig_env_path
        self.tmpdir.cleanup()

    def test_sqlite_wal_mode_enabled(self):
        conn = database.get_db_connection()
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        conn.close()
        self.assertEqual(mode.lower(), "wal")

    def test_mailer_dry_run_skips_smtp(self):
        Config.DRY_RUN = True
        with patch("mailer.smtplib.SMTP_SSL") as mock_smtp:
            ok = Mailer().send_offer("client@example.com", "Subj", "Body", "<p>Body</p>", 1)
            self.assertTrue(ok)
            mock_smtp.assert_not_called()

    def test_hr_recruiter_does_not_seed_fake_pool(self):
        Config.ENABLE_HR_MODULE = False
        self.assertEqual(HRRecruiter().run_daily_eu_outreach(), [])
        Config.ENABLE_HR_MODULE = True
        self.assertEqual(HRRecruiter().run_daily_eu_outreach(), [])
        self.assertEqual(database.get_hr_candidates(), [])

    def test_web_radar_disabled_by_default(self):
        Config.ENABLE_WEB_RADAR = False
        self.assertEqual(WebConceptRadar().scan_internet_mentions(), [])

    def test_tender_scanner_no_hardcoded_fallback(self):
        with patch("tender_scanner.requests.post", side_effect=RuntimeError("network down")):
            results = TenderScanner().scan_eu_tenders(limit=5)
        self.assertEqual(results, [])

    def test_social_publisher_does_not_fake_published(self):
        with patch.dict(os.environ, {
            "META_ACCESS_TOKEN": "",
            "FB_PAGE_ID": "",
            "IG_USER_ID": "",
            "LINKEDIN_ACCESS_TOKEN": "",
            "LINKEDIN_AUTHOR_URN": "",
            "X_API_KEY": "",
        }):
            ok, msg = SocialPublisher.publish_post({
                "id": 999,
                "platform": "LINKEDIN",
                "caption": "Test",
                "hashtags": "#test",
            })
        self.assertFalse(ok)
        self.assertIn("nebyl publikován", msg)

    def test_xss_escaping_and_open_redirect_guard(self):
        rendered = web_dashboard._render_reply_evaluation_box(
            source_type="LEAD",
            item_id=1,
            reply_text='<script>alert("xss")</script>',
            current_rating="",
            return_url="https://evil.example/phish",
            sender_label="<b>Attacker</b>",
        )
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("evil.example", rendered)
        self.assertEqual(web_dashboard._safe_return_url("//evil.com"), "/")
        self.assertEqual(web_dashboard._safe_return_url("/radar"), "/radar")

    def test_save_env_dict_allowlist_and_secret_preservation(self):
        self.env_path.write_text('EMAIL_PASSWORD="supersecret"\nNOTIFY_EMAIL="old@wattino.eu"\n', encoding="utf-8")
        web_dashboard._save_env_dict({
            "EMAIL_PASSWORD": "",  # empty should preserve existing secret
            "NOTIFY_EMAIL": "new@wattino.eu",
            "MALICIOUS_KEY": "injected\nEVIL=1",
        })
        saved = web_dashboard._read_env_dict()
        self.assertEqual(saved["EMAIL_PASSWORD"], "supersecret")
        self.assertEqual(saved["NOTIFY_EMAIL"], "new@wattino.eu")
        self.assertNotIn("MALICIOUS_KEY", saved)

    def test_dashboard_and_api_auth_and_secret_masking(self):
        salt = "testsalt"
        pw = "s3cr3t-pass"
        digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()

        orig_user = Config.ADMIN_USERNAME
        orig_pw = Config.ADMIN_PASSWORD
        orig_hash = Config.ADMIN_PASSWORD_HASH
        orig_token = Config.API_AUTH_TOKEN

        Config.ADMIN_USERNAME = "admin"
        Config.ADMIN_PASSWORD = ""
        Config.ADMIN_PASSWORD_HASH = f"pbkdf2_sha256${salt}${digest}"
        Config.API_AUTH_TOKEN = "test-api-token-123"
        self.env_path.write_text('EMAIL_PASSWORD="LEAK_ME_NOT"\nNOTIFY_EMAIL="ops@wattino.eu"\n', encoding="utf-8")

        server = HTTPServer(("127.0.0.1", 0), web_dashboard.DashboardHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        try:
            # 1. /api/v1/health is public
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health") as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode())
                self.assertEqual(body["status"], "ACTIVE")

            # 2. /api/v1/leads without token -> 401
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/leads")
            self.assertEqual(ctx.exception.code, 401)

            # 3. /api/v1/leads with wrong token -> 403
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/leads",
                headers={"Authorization": "Bearer wrong"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 403)

            # 4. /api/v1/leads with valid token -> 200
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/leads",
                headers={"Authorization": "Bearer test-api-token-123"},
            )
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)

            # 5. /nastaveni without Basic Auth -> 401
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/nastaveni")
            self.assertEqual(ctx.exception.code, 401)

            # 6. /nastaveni with valid Basic Auth -> 200 and secret is NOT echoed in HTML
            b64 = base64.b64encode(f"admin:{pw}".encode()).decode()
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/nastaveni",
                headers={"Authorization": f"Basic {b64}"},
            )
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                page_html = resp.read().decode()
                self.assertNotIn("LEAK_ME_NOT", page_html)
                self.assertIn("ops@wattino.eu", page_html)
        finally:
            server.shutdown()
            server.server_close()
            Config.ADMIN_USERNAME = orig_user
            Config.ADMIN_PASSWORD = orig_pw
            Config.ADMIN_PASSWORD_HASH = orig_hash
            Config.API_AUTH_TOKEN = orig_token


if __name__ == "__main__":
    unittest.main()
