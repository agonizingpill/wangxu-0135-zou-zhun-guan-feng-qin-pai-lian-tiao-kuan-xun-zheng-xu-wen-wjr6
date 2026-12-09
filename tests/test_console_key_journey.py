"""Leader console-key journey acceptance tests.

The scenario mirrors the operating story: one room holds 64 on-duty clause
segments; a leader's follow-up about borrowing the console key must survive
polite padding, return a page-numbered citation card without duplicating it
on retry, answer within one millisecond for at least 38 of 40 consecutive
asks, and — after a late withdrawal names the card's page — cite the other
lawful route while the original card can no longer read the withdrawn text.
"""
import time

from domain import key_scene
from runtime.storage import transaction
from tests.setup_case import Scenario


class ConsoleKeyJourneyTests(Scenario):
    def setUp(self):
        super().setUp()
        with transaction(self.path) as conn:
            self.scene = key_scene.build_scene(conn)

    def follow(self, query, role="operator"):
        return self.call(
            "follow-rehearsal-question",
            {"code": key_scene.QUESTION_CODE, "at": key_scene.AT_MINUTE, "follow": query},
            role,
        )

    def test_polite_padding_still_cites_a_key_clause_with_page_card(self):
        queries = [
            key_scene.BARE_QUERY,
            key_scene.POLITE_QUERY,
            "您好呀，打扰各位当班老师了，我是演出领队，想麻烦问一下控制台钥匙到底找谁借呢？多谢！",
            "麻烦问一下，控制台的钥匙要找哪位领取呀？辛苦各位了。",
        ]
        for query in queries:
            with self.subTest(query=query):
                result = self.follow(query)
                self.assertEqual(result["status"], "cited")
                citation = result["citation"]
                self.assertIn(citation["code"], {key_scene.GATE_CLAUSE, key_scene.STEW_CLAUSE})
                self.assertGreaterEqual(citation["page"], 1)
                card = result["card"]
                self.assertEqual(card["code"], result["card_code"])
                self.assertEqual(card["page"], citation["page"])
                self.assertEqual(card["clause"], citation["code"])

    def test_primary_polite_ask_cites_gatehouse_page(self):
        result = self.follow(key_scene.POLITE_QUERY)
        self.assertEqual(result["status"], "cited")
        self.assertEqual(result["citation"]["code"], key_scene.GATE_CLAUSE)
        self.assertEqual(result["citation"]["page"], key_scene.GATE_PAGE)
        self.assertIn("门房", result["answer"])
        self.assertEqual(result["card"]["code"], "CARD-Q-LEAD-CL-KEY-GATE")

    def test_retry_returns_same_card_and_never_duplicates(self):
        body = {
            "code": key_scene.QUESTION_CODE,
            "at": key_scene.AT_MINUTE,
            "follow": key_scene.POLITE_QUERY,
        }
        first = self.call("follow-rehearsal-question", body, "operator")
        second = self.call("follow-rehearsal-question", body, "operator")
        third = self.call("follow-rehearsal-question", dict(body), "operator")
        self.assertEqual(first["card"]["code"], second["card"]["code"])
        self.assertEqual(second["card"]["code"], third["card"]["code"])
        cards = self.call(
            "browse-quote-card",
            {"question": key_scene.QUESTION_CODE, "limit": 100},
            "admin",
        )["items"]
        self.assertEqual([card["code"] for card in cards], [first["card"]["code"]])
        self.assertEqual(cards[0]["clause"], key_scene.GATE_CLAUSE)
        self.assertEqual(cards[0]["known_clause"], 1)
        self.assertEqual(cards[0]["known_grant"], 1)
        self.assertEqual(cards[0]["known_notice"], 1)
        self.assertEqual(cards[0]["known_question"], 1)

    def test_forty_continuation_asks_meet_the_one_millisecond_budget(self):
        body = {
            "code": key_scene.QUESTION_CODE,
            "at": key_scene.AT_MINUTE,
            "follow": key_scene.POLITE_QUERY,
        }
        for _ in range(3):  # warm the signature index and pooled connection
            self.call("follow-rehearsal-question", body, "operator")
        elapsed_ms = []
        cited = []
        for _ in range(40):
            started = time.perf_counter()
            result = self.call("follow-rehearsal-question", body, "operator")
            elapsed_ms.append((time.perf_counter() - started) * 1000.0)
            cited.append(result["citation"]["code"])
        fast = sum(1 for elapsed in elapsed_ms if elapsed < 1.0)
        self.assertGreaterEqual(
            fast, 38,
            msg=f"only {fast}/40 calls under 1ms; slowest={sorted(elapsed_ms)[-5:]}",
        )
        self.assertTrue(all(code == key_scene.GATE_CLAUSE for code in cited))
        cards = self.call(
            "browse-quote-card",
            {"question": key_scene.QUESTION_CODE, "limit": 100},
            "admin",
        )["items"]
        self.assertEqual(len(cards), 1)

    def test_late_withdrawal_redirects_to_steward_and_masks_old_card_text(self):
        first = self.follow(key_scene.POLITE_QUERY)
        card_code = first["card"]["code"]
        gate_revision = first["citation"]["clause_revision"]

        withdrawn = self.call(
            "withdraw-clause",
            {"code": key_scene.GATE_CLAUSE, "if_revision": gate_revision},
            "admin",
        )
        self.assertEqual(withdrawn["withdrawn"], 1)
        self.assertEqual(withdrawn["revision"], gate_revision + 1)

        again = self.follow(key_scene.POLITE_QUERY)
        self.assertEqual(again["status"], "cited")
        self.assertEqual(again["citation"]["code"], key_scene.STEW_CLAUSE)
        self.assertEqual(again["citation"]["page"], key_scene.STEW_PAGE)
        self.assertIn("管事", again["answer"])
        self.assertIn("琴", again["answer"])
        self.assertNotEqual(again["card"]["code"], card_code)

        # The original card is re-interpreted against current evidence and the
        # withdrawn original text must not come back through the card path.
        review = self.call(
            "revalidate-quote-card",
            {
                "code": card_code,
                "at": key_scene.AT_MINUTE,
                "follow": key_scene.POLITE_QUERY,
            },
            "operator",
        )
        self.assertEqual(review["status"], "citation_expired")
        self.assertIsNone(review["quote"])
        self.assertIsNone(review["page"])
        self.assertNotIn(key_scene.GATE_TEXT, repr(review))

        # Fresh evidence search excludes the withdrawn segment and still
        # surfaces the other lawful route.
        found = self.call(
            "find-rehearsal-clause",
            {
                "query": key_scene.POLITE_QUERY,
                "at": key_scene.AT_MINUTE,
                "room": key_scene.ROOM,
            },
            "operator",
        )
        self.assertEqual(found["status"], "evidence")
        self.assertNotIn(key_scene.GATE_TEXT, repr(found))
        self.assertTrue(any(item["code"] == key_scene.STEW_CLAUSE for item in found["evidence"]))

        # The replacement card carries the steward page and verifies.
        new_review = self.call(
            "revalidate-quote-card",
            {
                "code": again["card"]["code"],
                "at": key_scene.AT_MINUTE,
                "follow": key_scene.POLITE_QUERY,
            },
            "operator",
        )
        self.assertEqual(new_review["status"], "verified")
        self.assertEqual(new_review["page"], key_scene.STEW_PAGE)
        self.assertIn("琴", new_review["quote"])

        # The original card row is still on file (its revision history is
        # preserved), but direct clause reads for a low role stay forbidden.
        old_card = self.call("get-quote-card", {"code": card_code}, "admin")
        self.assertEqual(old_card["clause"], key_scene.GATE_CLAUSE)
        self.assertEqual(old_card["withdrawn"], 0)
        self.rejected(
            "get-clause", {"code": key_scene.GATE_CLAUSE}, "forbidden", "viewer"
        )
