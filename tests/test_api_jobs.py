import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import api
from career_engine import initialize_database


class IntelligenceApiTests(unittest.TestCase):
    def test_summary_and_news_expose_published_intelligence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            connection = sqlite3.connect(path)
            connection.execute(
                """
                INSERT INTO intelligence_content
                (module, title, summary, content_hash, quality_score, status, created_at, published_at_utc)
                VALUES ('concept', 'Transformer Attention', 'A technical concept', 'hash', 90, 'published',
                        '2026-12-15T00:00:00+00:00', '2026-12-15T00:00:00+00:00')
                """
            )
            connection.commit()
            connection.close()

            with patch("api.DB_PATH", path):
                summary = api.summary()
                news = api.news(limit=10)

        self.assertEqual(summary["intelligence"], 1)
        self.assertEqual(summary["published"], 1)
        self.assertEqual(news[0]["module"], "concept")


if __name__ == "__main__":
    unittest.main()
