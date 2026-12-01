"""
tests.py - automated tests.  Run:  python tests.py
Tests 1-6 check the evaluation code; tests 7-8 check the assistant on a tiny hand-made help center.
"""
import unittest

from assistant import IDK, TODAY, Article, BM25Retriever, answer, tokenize
from run_eval import bootstrap_ci, citation_ok, keyword_judge, recall_at_k, summarize

TINY_HELP_CENTER = [
    Article("KB-01", "Gift cards", "Payment", TODAY, "Gift cards are valid for 24 months. They are sent by email."),
    Article("KB-02", "Delivery options", "Delivery", TODAY, "Standard delivery takes 3 to 5 working days."),
    Article("KB-03", "Returns policy", "Returns", TODAY, "You can return an item within 30 days of delivery."),
]


def row(answerable, refused, correct):
    """A fake result row, to test the counting."""
    return {"answerable": answerable, "refused": refused, "correct": correct, "citation_ok": correct,
            "recall@1": 1.0 if answerable else 0.0, "recall@3": 1.0, "recall@5": 1.0}


class TestEvaluation(unittest.TestCase):

    def test_recall_at_k(self):
        ranked = ["KB-01", "KB-02", "KB-03"]
        self.assertEqual(recall_at_k(ranked, ["KB-02"], 1), 0.0)            # not first
        self.assertEqual(recall_at_k(ranked, ["KB-02"], 3), 1.0)            # in the top 3
        self.assertEqual(recall_at_k(ranked, ["KB-01", "KB-09"], 3), 0.5)   # 1 of 2 found

    def test_keyword_judge(self):
        self.assertTrue(keyword_judge("It costs 7.90 EUR", ["7.90"]))
        self.assertTrue(keyword_judge("Within 30 DAYS", ["30 days"]))        # case ignored
        self.assertFalse(keyword_judge("Within 30 days", ["30 days", "14 days"]))   # one missing
        self.assertFalse(keyword_judge("anything", None))                   # unanswerable question

    def test_citation_judge(self):
        self.assertTrue(citation_ok(["KB-12", "KB-15"], ["KB-12"]))
        self.assertFalse(citation_ok(["KB-15"], ["KB-12"]))
        self.assertFalse(citation_ok([], ["KB-12"]))

    def test_refusal_counting(self):
        rows = [row(False, True, False),    # unanswerable, refused   -> good refusal
                row(False, False, False),   # unanswerable, answered  -> mistake
                row(True, True, False),     # answerable, refused     -> false refusal
                row(True, False, True)]     # answerable, correct
        summary = summarize(rows)
        self.assertEqual(summary["good_refusals"], 1)
        self.assertEqual(summary["false_refusals"], 1)
        self.assertEqual(summary["correct"], 1)
        self.assertEqual(summary["share_correct"], 0.5)      # 1 correct of 2 answerable

    def test_unanswerable_excluded_from_recall(self):
        rows = [row(True, False, True), row(False, True, False)]
        self.assertEqual(summarize(rows)["recall@1"], 1.0)   # the unanswerable row (0.0) is ignored

    def test_bootstrap_is_reproducible(self):
        values = [1.0] * 30 + [0.0] * 10
        self.assertEqual(bootstrap_ci(values), bootstrap_ci(values))   # fixed seed
        low, high = bootstrap_ci(values)
        self.assertTrue(low <= 0.75 <= high)


class TestAssistant(unittest.TestCase):

    def test_answers_and_cites(self):
        self.assertEqual(tokenize("Express costs 7.90 EUR"), ["express", "cost", "7.90", "eur"])
        result = answer("How long is a gift card valid?", BM25Retriever(TINY_HELP_CENTER))
        self.assertEqual(result["citations"], ["KB-01"])
        self.assertIn("24 months", result["text"])

    def test_refuses_off_topic_question(self):
        result = answer("Do you sell pizza in Lyon?", BM25Retriever(TINY_HELP_CENTER))
        self.assertEqual(result["citations"], [])
        self.assertEqual(result["text"], IDK)


if __name__ == "__main__":
    unittest.main(verbosity=2)
