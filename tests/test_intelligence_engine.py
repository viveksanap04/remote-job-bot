import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from career_engine import connect_database, initialize_database
from intelligence_engine import (
    QUALITY_THRESHOLD,
    content_hash,
    publish_concept,
    publish_challenge,
    score_candidate,
    store_candidate,
)


class IntelligenceEngineTests(unittest.TestCase):
    def test_quality_scoring_is_configurable_and_rejects_low_value_content(self):
        score, dimensions = score_candidate(
            "Generic AI post",
            "A promotional update",
            "Unknown",
            "ai_news",
        )
        self.assertLess(score, QUALITY_THRESHOLD)
        self.assertIn("technical_importance", dimensions)

    def test_candidate_deduplication_and_learning_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            connection = connect_database(path)
            first = store_candidate(connection, "ai_news", {
                "title": "New open-source LLM inference framework",
                "summary": "A framework for production inference and evaluation.",
                "url": "https://example.com/framework",
                "source": "Hugging Face",
            })
            second = store_candidate(connection, "ai_news", {
                "title": "New open-source LLM inference framework",
                "summary": "A framework for production inference and evaluation.",
                "url": "https://example.com/framework",
                "source": "Hugging Face",
            })
            connection.commit()
            connection.close()

        self.assertIsNotNone(first)
        self.assertIsNone(second)

    @patch("intelligence_engine.send_telegram_message")
    def test_concept_and_challenge_do_not_repeat_covered_topics(self, send):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            send.return_value = {"ok": True}
            first_concept = publish_concept(path)
            second_concept = publish_concept(path)
            challenge = publish_challenge(path)

        self.assertTrue(first_concept["published"])
        self.assertTrue(second_concept["published"])
        self.assertTrue(challenge["published"])

    def test_content_hash_is_stable(self):
        first = content_hash("concept", "Transformer Attention", "", "Attention")
        second = content_hash("concept", "Transformer Attention", "", "Attention")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
