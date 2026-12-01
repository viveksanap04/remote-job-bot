import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from career_engine import (
    ELIGIBLE_INDIA,
    INELIGIBLE_INDIA,
    UNKNOWN_ELIGIBILITY,
    has_job_alerted,
    initialize_database,
    mark_job_alerted,
    record_collection_run,
    save_job,
)
from jobs import load_sent_jobs, process_job, run_global_job_engine


def build_job(source, url):
    return {
        "title": "Junior AI Engineer",
        "company": "Example AI",
        "source": source,
        "link": url,
        "application_link": url,
        "location": "Worldwide",
        "salary": "",
        "remote_status": "fully_remote",
        "india_eligibility": ELIGIBLE_INDIA,
        "employment_category": "India Remote",
        "experience_group": "junior",
        "analysis": {
            "dedupe_key": "example ai|junior ai engineer",
            "location": "Worldwide",
            "experience": "Not specified",
            "salary": {"min": None, "max": None, "currency": "", "period": ""},
            "skills": ["Python", "PyTorch"],
            "score": 75,
        },
    }


def build_alias_job():
    job = build_job("Other board", "https://example.com/job")
    job.update({"title": "AI Engineer", "company": "Alternate company"})
    job["analysis"]["dedupe_key"] = "alternate company|ai engineer"
    return job


class JobDeduplicationTests(unittest.TestCase):
    def test_existing_database_migrates_new_job_details_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            connection = sqlite3.connect(path)
            try:
                connection.execute("ALTER TABLE jobs DROP COLUMN description")
                connection.execute("ALTER TABLE jobs DROP COLUMN employment_type")
                connection.commit()
            finally:
                connection.close()

            initialize_database(path)
            connection = sqlite3.connect(path)
            try:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(jobs)")
                }
            finally:
                connection.close()

        self.assertIn("description", columns)
        self.assertIn("employment_type", columns)

    def test_job_description_and_employment_type_are_saved_without_erasing_known_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            first = build_job("OpenAI", "https://example.com/job")
            first["summary"] = "Build and evaluate machine-learning systems."
            first["employment_type"] = "Full-time"
            save_job(first, path)

            second = build_job("Other board", "https://example.com/job")
            second["summary"] = ""
            second["employment_type"] = ""
            save_job(second, path)

            connection = sqlite3.connect(path)
            try:
                details = connection.execute(
                    "SELECT description, employment_type FROM jobs"
                ).fetchone()
            finally:
                connection.close()

        self.assertEqual(
            details,
            ("Build and evaluate machine-learning systems.", "Full-time"),
        )

    def test_cross_source_jobs_share_one_database_record_and_daily_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            self.assertTrue(save_job(build_job("Remote OK", "https://example.com/job"), path))
            second_source = build_job("Remotive", "https://example.com/job")
            second_source["analysis"]["skills"] = ["SQL"]
            self.assertFalse(save_job(second_source, path))

            connection = sqlite3.connect(path)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM job_observations").fetchone()[0],
                    1,
                )
                sources = connection.execute("SELECT source FROM jobs").fetchone()[0]
                self.assertEqual(sources, "Remote OK|Remotive")
                skills = connection.execute("SELECT skills FROM jobs").fetchone()[0]
                self.assertEqual(set(skills.split(", ")), {"Python", "PyTorch", "SQL"})
                observation_skills = connection.execute(
                    "SELECT skills FROM job_observations"
                ).fetchone()[0]
                self.assertEqual(set(observation_skills.split(", ")), {"Python", "PyTorch", "SQL"})
            finally:
                connection.close()

            key = "example ai|junior ai engineer"
            self.assertFalse(has_job_alerted(key, path))
            mark_job_alerted(key, path)
            self.assertTrue(has_job_alerted(key, path))

    def test_same_listing_url_with_different_source_metadata_is_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            save_job(build_job("Remote OK", "https://example.com/job"), path)
            alias = build_alias_job()
            self.assertFalse(save_job(alias, path))
            self.assertEqual(alias["analysis"]["dedupe_key"], "example ai|junior ai engineer")

            connection = sqlite3.connect(path)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
            finally:
                connection.close()

    def test_application_url_deduplicates_distinct_listing_urls(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            first = build_job("Remote OK", "https://example.com/remote-ok")
            first["application_link"] = "https://boards.greenhouse.io/example/job"
            save_job(first, path)

            second = build_job("Remotive", "https://example.com/remotive")
            second["application_link"] = first["application_link"]
            second["analysis"]["dedupe_key"] = "alternate|job title"
            self.assertFalse(save_job(second, path))

            connection = sqlite3.connect(path)
            try:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
                    1,
                )
            finally:
                connection.close()

    def test_historical_job_observations_use_immutable_snapshots(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            initialize_database(path)
            job = build_job("Remote OK", "https://example.com/job")
            job["experience_group"] = "fresher"
            save_job(job, path)

            connection = sqlite3.connect(path)
            try:
                observed_date = connection.execute(
                    "SELECT observed_date FROM job_observations"
                ).fetchone()[0]
                connection.execute(
                    """
                    UPDATE jobs
                    SET skills = 'SQL', experience_group = 'experienced',
                        remote_status = 'unknown', india_eligibility = 'UNKNOWN_ELIGIBILITY',
                        employment_category = 'unknown'
                    """
                )
                connection.commit()

                snapshot = connection.execute(
                    """
                    SELECT skills, experience_group, remote_status, india_eligibility
                    FROM job_observations WHERE observed_date = ?
                    """,
                    (observed_date,),
                ).fetchone()
                self.assertEqual(
                    snapshot,
                    ("Python, PyTorch", "fresher", "fully_remote", ELIGIBLE_INDIA),
                )
            finally:
                connection.close()

    @patch("jobs.append_sent_job")
    @patch("jobs.get_application_link", return_value="https://boards.greenhouse.io/example/job")
    @patch("jobs.send_telegram_message", return_value={"ok": True})
    def test_confirmed_eligible_job_is_sent_and_persisted_once(
        self,
        send_message,
        _application_link,
        _append_sent_job,
    ):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            job = {
                **build_job("Remotive", "https://example.com/job"),
                "summary": "Junior role. Python and PyTorch. Remote worldwide.",
                "location": "India",
                "remote": True,
            }
            self.assertEqual(process_job(job, "Remotive", set(), path), (True, True))
            self.assertEqual(process_job(job, "Remote OK", set(), path), (False, False))
            send_message.assert_called_once()

            connection = sqlite3.connect(path)
            try:
                row = connection.execute(
                    """
                    SELECT remote_status, india_eligibility, experience_group,
                           experience_level, experience_requirement, experience_evidence,
                           experience_conflict, company_verification, application_verified,
                           notified_at
                    FROM jobs
                    """
                ).fetchone()
            finally:
                connection.close()
            self.assertEqual(
                row[:8],
                (
                    "fully_remote",
                    ELIGIBLE_INDIA,
                    "junior",
                    "Junior",
                    "required",
                    "Entry-level wording in title",
                    0,
                    "Unverified",
                ),
            )
            self.assertEqual(row[8], 0)
            self.assertIsNotNone(row[9])
            self.assertIn("New AI/ML Opportunity", send_message.call_args.args[0])
        self.assertIn("Junior", send_message.call_args.args[0])
        self.assertIn("Career track: AI/ML Engineering", send_message.call_args.args[0])
        self.assertIn("Relevance score: 80/100", send_message.call_args.args[0])

    @patch("jobs.append_sent_job")
    @patch("jobs.get_application_link", return_value="https://example.com/apply")
    @patch("jobs.send_telegram_message", return_value={"ok": True})
    def test_manager_in_the_description_does_not_hide_a_junior_role(
        self,
        send_message,
        _application_link,
        _append_sent_job,
    ):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            junior = {
                **build_job("Remotive", "https://example.com/junior-manager-mention"),
                "summary": (
                    "Junior role. Report to the engineering manager. "
                    "Remote worldwide. Python and PyTorch."
                ),
                "location": "India",
                "remote": True,
            }
            senior = {
                **build_job("Remotive", "https://example.com/senior-title"),
                "title": "Senior AI Engineer",
                "summary": "Remote worldwide. Python and PyTorch.",
                "location": "Worldwide",
                "remote": True,
            }
            self.assertEqual(process_job(junior, "Remotive", set(), path), (True, True))
            self.assertEqual(process_job(senior, "Remotive", set(), path), (True, False))
        send_message.assert_called_once()

    def test_unreadable_sent_jobs_file_does_not_abort_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            sent_path = Path(directory) / "sent_jobs.json"
            sent_path.write_text("{", encoding="utf-8")
            with patch("jobs.SENT_JOBS_PATH", sent_path):
                self.assertEqual(load_sent_jobs(), set())

    @patch("jobs.append_sent_job")
    @patch("jobs.get_application_link", return_value="https://example.com/apply")
    @patch("jobs.send_telegram_message", return_value={"ok": True})
    def test_unknown_or_ineligible_india_jobs_are_stored_but_never_alerted(
        self,
        send_message,
        _application_link,
        _append_sent_job,
    ):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            unknown_india_job = {
                **build_job("Remotive", "https://example.com/unknown-india"),
                "title": "Junior AI Engineer",
                "summary": "Junior role. Remote. Python and PyTorch.",
                "location": "Remote",
                "remote": True,
            }
            self.assertEqual(
                process_job(unknown_india_job, "Remotive", set(), path),
                (True, False),
            )

            unknown_experience_job = {
                **build_job("Remotive", "https://example.com/unknown-experience"),
                "title": "AI Engineer",
                "summary": "Remote worldwide. Python and PyTorch.",
                "location": "Worldwide",
                "remote": True,
            }
            self.assertEqual(
                process_job(unknown_experience_job, "Remotive", set(), path),
                (True, False),
            )

            experienced_job = {
                **build_job("Remotive", "https://example.com/experienced"),
                "title": "ML Engineer",
                "summary": "3+ years experience. Remote worldwide. Python and PyTorch.",
                "location": "Worldwide",
                "remote": True,
            }
            self.assertEqual(
                process_job(experienced_job, "Remotive", set(), path),
                (True, False),
            )

            restricted_job = {
                **build_job("Remotive", "https://example.com/us-only"),
                "title": "Junior ML Engineer",
                "summary": "0-2 years experience. Remote role. US only. Python and PyTorch.",
                "location": "Remote, US only",
                "remote": True,
            }
            self.assertEqual(
                process_job(restricted_job, "Remotive", set(), path),
                (True, False),
            )
            self.assertEqual(send_message.call_count, 0)
            self.assertEqual(_application_link.call_count, 0)
            connection = sqlite3.connect(path)
            try:
                statuses = {
                    row[0]
                    for row in connection.execute(
                        "SELECT india_eligibility FROM jobs"
                    ).fetchall()
                }
            finally:
                connection.close()
            self.assertIn(UNKNOWN_ELIGIBILITY, statuses)
            self.assertIn(INELIGIBLE_INDIA, statuses)

    @patch("jobs.load_sent_jobs", return_value=set())
    @patch("jobs.fetch_source_jobs", side_effect=[RuntimeError("source unavailable"), []])
    @patch(
        "jobs.SOURCE_SPECS",
        (
            ("Failed source", "fake", "https://example.com/fail"),
            ("Available source", "fake", "https://example.com/ok"),
        ),
    )
    def test_job_source_failure_does_not_stop_other_sources(
        self, _fetch_source, _load_sent_jobs
    ):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            result = run_global_job_engine(path)
            connection = sqlite3.connect(path)
            try:
                statuses = connection.execute(
                    "SELECT source, success FROM collection_runs ORDER BY source"
                ).fetchall()
            finally:
                connection.close()

        self.assertEqual(result["sources_checked"], 1)
        self.assertEqual(len(result["issues"]), 1)
        self.assertEqual(statuses, [("Available source", 1), ("Failed source", 0)])

    @patch("jobs.load_sent_jobs", return_value=set())
    @patch(
        "jobs.fetch_source_jobs",
        return_value=[
            {
                "title": "Graduate AI Engineer",
                "company": "Example AI",
                "summary": "Graduate role. Remote worldwide. Python and PyTorch.",
                "link": "https://example.com/graduate-ai",
                "application_link": "",
                "location": "Worldwide",
                "salary": "",
                "remote": True,
            }
        ],
    )
    @patch("jobs.get_application_link", return_value="https://example.com/apply")
    @patch("jobs.send_telegram_message", side_effect=RuntimeError("Telegram unavailable"))
    @patch(
        "jobs.SOURCE_SPECS",
        (("Test source", "fake", "https://example.com/jobs"),),
    )
    def test_job_alert_delivery_failure_is_reported(
        self,
        _send_message,
        _application_link,
        _fetch_source,
        _load_sent_jobs,
    ):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "career.db")
            result = run_global_job_engine(path)
            connection = sqlite3.connect(path)
            try:
                status = connection.execute(
                    "SELECT success, error FROM collection_runs WHERE engine = 'jobs'"
                ).fetchone()
            finally:
                connection.close()

        self.assertEqual(result["sources_checked"], 1)
        self.assertTrue(any("Telegram unavailable" in issue for issue in result["issues"]))
        self.assertEqual(status[0], 0)
        self.assertIn("Telegram unavailable", status[1])


if __name__ == "__main__":
    unittest.main()
