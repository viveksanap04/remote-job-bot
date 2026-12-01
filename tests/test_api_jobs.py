import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import api
from career_engine import save_job


class JobApiSearchTests(unittest.TestCase):
    def test_keywords_search_saved_description_and_returns_full_job_details(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            job = {
                "title": "Junior AI Engineer",
                "company": "OpenAI",
                "source": "OpenAI",
                "link": "https://example.com/job",
                "summary": "Build reliable PyTorch systems for researchers.",
                "employment_type": "Full-time",
                "analysis": {
                    "dedupe_key": "openai|junior ai engineer",
                    "experience": "Junior",
                    "skills": ["PyTorch"],
                    "score": 75,
                    "salary": {"min": None},
                },
            }
            save_job(job, path)

            other_job = {
                **job,
                "title": "Data Analyst",
                "company": "Other",
                "source": "Other",
                "link": "https://example.com/other",
                "summary": "",
                "employment_type": "",
                "analysis": {**job["analysis"], "dedupe_key": "other|data analyst"},
            }
            save_job(other_job, path)

            with patch("api.DB_PATH", path):
                results = api.jobs(keywords="researchers")

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["description"],
            "Build reliable PyTorch systems for researchers.",
        )
        self.assertEqual(results[0]["employment_type"], "Full-time")


if __name__ == "__main__":
    unittest.main()
