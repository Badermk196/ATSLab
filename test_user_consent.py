"""2026-12-18 changes (before the marketing launch):

1. "Visa status, driving licence or notice period" (T10) and "Too many pages for your experience" (D11) never
   reach the user page. Both are held for the team as "To verify by the team". T10 also costs nothing.
2. A marketing-consent checkbox (UAE law) is required to check a resume; every tick is recorded with the
   contact details on the resume.
3. A "Chat with us on WhatsApp" button appears on the user page only when the team saved a chat link.
"""
import os
import shutil
import tempfile
import unittest

import admin_page as A                      # noqa: F401  (loads the page modules like the app does)
import cv_score as C
import dashboard as D
import lab_pages as P
import lab_settings as S
import lab_store as H
import lab_text as T
import user_page as U
from test_v12_rules import resume_lines, make_pdf

ENV_KEYS = ("ATSLAB_DATA_DIR", "ATSLAB_ADMINS", "ATSLAB_AI_REVIEW", "OPENROUTER_API_KEY")


class Files(unittest.TestCase):
    """Its own data folder and a real check (no AI, no network). The environment is put back afterwards."""
    def setUp(self):
        self.saved_env = {k: os.environ.get(k) for k in ENV_KEYS}
        self.dir = tempfile.mkdtemp()
        os.environ["ATSLAB_DATA_DIR"] = self.dir
        os.environ["ATSLAB_AI_REVIEW"] = "0"
        os.environ.pop("OPENROUTER_API_KEY", None)
        P._store.clear()

    def tearDown(self):
        for k, v in self.saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        P._store.clear()
        shutil.rmtree(self.dir, ignore_errors=True)

    def pdf(self, name, lines):
        return make_pdf(os.path.join(self.dir, name), lines)

    def check(self, path):
        with open(path, "rb") as f:
            return D.run_check(f.read(), os.path.basename(path), False, "")


class TestFalseAlarmCards(Files):
    """The two false alarms are kept for the team only."""

    def test_the_visa_card_is_held_for_the_team_and_costs_nothing(self):
        r = self.check(self.pdf("cv.pdf", resume_lines(
            [("Logistics Coordinator", "Gulf Freight LLC", "Jan 2021 - Dec 2023")])))
        t10 = r["structure_checks"]["T10"]
        self.assertLess(t10["rule_score"], 1)                  # the rule still fires (UAE, no visa line)
        self.assertEqual(t10["score"], 1.0)                   # ... but it costs nothing
        self.assertNotIn("T10", [i["id"] for i in r["issues"]])
        self.assertIn("T10", [v["id"] for v in r["to_verify"]])

    def test_the_pages_card_is_held_for_the_team(self):
        r = self.check(self.pdf("long.pdf", resume_lines(
            [("Logistics Coordinator", "Gulf Freight LLC", "Jan 2024 - Present")], pages=3)))
        self.assertNotIn("D11", [i["id"] for i in r["issues"]])
        self.assertIn("D11", [v["id"] for v in r["to_verify"]])
        self.assertNotIn("pages", [c["key"] for c in D.issue_cards(r)])

    def test_the_user_page_never_shows_the_two_cards(self):
        cards = [{"key": "uae_details"}, {"key": "pages"}, {"key": "email"}, {"key": "location"}]
        self.assertEqual([c["key"] for c in U.user_cards(cards)], ["email", "location"])

    def test_the_visa_card_is_not_an_issue_on_a_normal_resume(self):
        r = self.check(self.pdf("plain.pdf", resume_lines(
            [("Logistics Coordinator", "Gulf Freight LLC", "Jan 2021 - Dec 2023")])))
        for c in D.issue_cards(r):
            self.assertNotIn(c["key"], U.USER_HIDDEN_CARDS, c["name"])


class TestConsent(Files):
    """The consent checkbox (required) and its record."""

    def test_without_consent_the_check_is_refused(self):
        msgs = []
        old = U.st.error
        U.st.error = lambda m, **kw: msgs.append(m)
        try:
            U.check({"pdf": b"x", "name": "x.pdf", "title": "", "text": "", "consent": False})
        finally:
            U.st.error = old
        self.assertEqual(msgs, [T.USER_TEXT["consent_needed"]])

    def test_the_consent_record_keeps_the_contact_details(self):
        store = H.Store(self.dir)
        cid = store.record_consent(None, "sara@mail.com", "+971 50 123 4567")
        rows = store.consents()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], cid)
        self.assertEqual(rows[0]["email"], "sara@mail.com")
        self.assertEqual(rows[0]["phone"], "+971 50 123 4567")
        self.assertEqual(rows[0]["version"], H.CONSENT_VERSION)
        self.assertTrue(rows[0]["at"])

    def test_the_consent_text_is_the_one_the_team_confirmed(self):
        self.assertIn("I agree to receive marketing messages from 1000Jobs", T.USER_TEXT["consent"])
        self.assertIn("WhatsApp", T.USER_TEXT["consent"])
        self.assertIn("opt out", T.USER_TEXT["consent"])
        self.assertIn("UAE data protection", T.USER_TEXT["consent"])
        # the checkbox shows one short sentence; the full text is one click away ("What am I agreeing to?")
        self.assertIn("I agree to receive marketing messages from 1000Jobs", T.USER_TEXT["consent_short"])
        self.assertLess(len(T.USER_TEXT["consent_short"]), 160)
        self.assertTrue(T.USER_TEXT["consent_more"])


class TestWhatsApp(unittest.TestCase):
    """The button only appears with a saved link."""

    def test_the_link_setting(self):
        self.assertEqual(S.parse("whatsapp_url", ""), "")
        self.assertEqual(S.parse("whatsapp_url", "https://wa.me/971501234567"), "https://wa.me/971501234567")
        with self.assertRaises(ValueError):
            S.parse("whatsapp_url", "javascript:alert(1)")

    def test_the_button_only_with_a_link(self):
        out = []
        old_md, old_setting = U.st.markdown, U.P.setting
        U.st.markdown = lambda html, **kw: out.append(html)
        try:
            U.P.setting = lambda k: "https://wa.me/971501234567"
            U.whatsapp_button()
            self.assertTrue(any("wa.me" in h for h in out))
            out.clear()
            U.P.setting = lambda k: ""
            U.whatsapp_button()
            self.assertEqual(out, [])
        finally:
            U.st.markdown, U.P.setting = old_md, old_setting


if __name__ == "__main__":
    unittest.main()
