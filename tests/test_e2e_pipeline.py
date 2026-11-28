import email
import json
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

from config import Config
import database
import web_dashboard
from email_watcher import _extract_detail_url
from mailer import Mailer
from offer_generator import generate_offer, generate_treetino_bilingual_offer
from reply_monitor import _is_auto_reply
from scheduler import Coordinator
from tender_scanner import TenderScanner
from treetino_configurator import configure_treetino_solution, extract_requested_kw


class TestE2EPipeline(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.orig_db = Config.DATABASE_PATH
        self.orig_dry_run = Config.DRY_RUN
        self.orig_api_token = Config.API_AUTH_TOKEN
        self.orig_max_hour = Config.MAX_EMAILS_PER_HOUR
        Config.DATABASE_PATH = str(Path(self.tmpdir.name) / "e2e.db")
        Config.DRY_RUN = True
        Config.API_AUTH_TOKEN = "e2e-bearer-token"
        database.init_db()

    def tearDown(self):
        Config.DATABASE_PATH = self.orig_db
        Config.DRY_RUN = self.orig_dry_run
        Config.API_AUTH_TOKEN = self.orig_api_token
        Config.MAX_EMAILS_PER_HOUR = self.orig_max_hour
        self.tmpdir.cleanup()

    def test_email_parsing_and_autoreply_filter(self):
        html = '<a href="https://www.epoptavka.cz/zobrazit-kontakt-poptavky/12345">Zobrazit zakázku</a>'
        url = _extract_detail_url(html, "", "epoptavka")
        self.assertEqual(url, "https://www.epoptavka.cz/zobrazit-kontakt-poptavky/12345")

        ooo_msg = email.message_from_string("Auto-Submitted: auto-replied\nSubject: Out of office\n\nDovolená")
        self.assertTrue(_is_auto_reply(ooo_msg, "Out of office"))

        real_msg = email.message_from_string("Subject: Re: Nabídka FVE\n\nMáme zájem, zavolejte prosím.")
        self.assertFalse(_is_auto_reply(real_msg, "Re: Nabídka FVE"))

    def test_treetino_configurator_and_bilingual_offer(self):
        kw = extract_requested_kw("Photovoltaik-Anlage 100 kWp", "Gesamtleistung 100 kW")
        self.assertEqual(kw, 100.0)
        cfg = configure_treetino_solution(100.0, "DE")
        self.assertGreaterEqual(cfg["total_kw"], 99.0)

        offer = generate_treetino_bilingual_offer(
            client_name="Thomas Becker",
            location="Dresden",
            title="PV-Anlage 100 kWp",
            description="Lieferung einer PV-Anlage 100 kWp",
            country="DE",
            sector="FVE",
            quote_url="https://nabidky.treetino.eu/pdf/T-001.pdf",
            quote_amount="4 900 000 CZK",
            requested_kw=100.0,
        )
        self.assertTrue(offer["subject"])
        self.assertTrue(offer["body_text"])
        self.assertTrue(offer["body_cs"])

    def test_mailer_rate_limit_blocks_excess_sends(self):
        Config.DRY_RUN = False
        Config.MAX_EMAILS_PER_HOUR = 2
        database.log_email_send(1, "a@example.com", "S1", dry_run=False)
        database.log_email_send(2, "b@example.com", "S2", dry_run=False)
        with patch("mailer.smtplib.SMTP_SSL") as mock_smtp:
            ok = Mailer().send_offer("c@example.com", "S3", "Body", "<p>Body</p>", 3)
            self.assertFalse(ok)
            mock_smtp.assert_not_called()

    def test_full_end_to_end_lead_to_quote_api_and_scheduler(self):
        # 1. Create a Treetino tender lead in DB
        lead = database.create_or_get_lead(
            portal="ted_eu",
            portal_lead_id="ted_e2e_001",
            title="Fotovoltaická elektrárna 100 kWp pro městský areál",
            description="Dodávka FVE o výkonu 100 kWp v Plzni",
            location="Plzeň",
            detail_url="https://ted.europa.eu/cs/notice/ted_e2e_001",
            is_public_tender=True,
            country="CZ",
            sector="FVE",
            brand="Treetino",
            contracting_authority="Město Plzeň",
        )
        database.update_lead_scraped_info(
            lead_id=lead["id"],
            client_name="Ing. Jan Novák",
            client_email="novak@plzen.example",
            client_phone="+420 777 111 222",
            contracting_authority="Město Plzeň",
        )

        # 2. Start HTTP server and verify GET /api/v1/leads + POST /api/v1/leads/{id}/link-quote
        server = HTTPServer(("127.0.0.1", 0), web_dashboard.DashboardHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            headers = {"Authorization": f"Bearer {Config.API_AUTH_TOKEN}"}
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/v1/leads?brand=Treetino", headers=headers)
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                leads_data = json.loads(resp.read().decode())
                self.assertEqual(len(leads_data["leads"]), 1)

            payload = json.dumps({
                "external_quote_id": "TREETINO-E2E-42",
                "quote_url": "https://treetino.eu/quotes/TREETINO-E2E-42.pdf",
                "quote_amount": "9 800 000 Kč bez DPH",
                "auto_send": True,
            }).encode("utf-8")
            post_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/leads/{lead['id']}/link-quote",
                data=payload,
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(post_req) as resp:
                self.assertEqual(resp.status, 200)
                res = json.loads(resp.read().decode())
                self.assertTrue(res["success"])
                self.assertTrue(res["dry_run"])
                self.assertFalse(res["offer_sent"])

            # 3. Verify scheduler processes due offer cleanly in DRY_RUN and logs to email_send_log
            subj, txt, html_body = generate_offer("Jan Novák", "Plzeň", "FVE 10 kWp na RD")
            database.schedule_offer(lead["id"], subj, txt, html_body, datetime.now() - timedelta(seconds=10))
            Coordinator().process_due_offers()

            conn = database.get_db_connection()
            row = conn.execute("SELECT status, external_quote_id FROM leads WHERE id = ?", (lead["id"],)).fetchone()
            log_count = conn.execute("SELECT COUNT(*) FROM email_send_log WHERE dry_run = 1").fetchone()[0]
            conn.close()
            self.assertEqual(row["status"], "OFFER_SENT")
            self.assertEqual(row["external_quote_id"], "TREETINO-E2E-42")
            self.assertEqual(log_count, 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_live_ted_api_v3_fetch(self):
        tenders = TenderScanner().scan_eu_tenders(limit=3)
        self.assertGreater(len(tenders), 0)
        first = tenders[0]
        self.assertEqual(first["portal"], "ted_eu")
        self.assertEqual(first["brand"], "Treetino")
        self.assertTrue(first["detail_url"].startswith("https://ted.europa.eu/"))


if __name__ == "__main__":
    unittest.main()
