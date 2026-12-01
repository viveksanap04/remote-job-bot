import unittest
from unittest.mock import Mock

from jobs import parse_ashby, parse_greenhouse, parse_lever


class GreenhouseSourceTests(unittest.TestCase):
    def test_parses_public_job_board_fields_and_html_content(self):
        response = Mock()
        response.json.return_value = {
            "jobs": [
                {
                    "title": "Remote AI Engineer",
                    "content": "&lt;p&gt;Build machine learning systems.&lt;/p&gt;",
                    "absolute_url": "https://boards.greenhouse.io/example/jobs/123",
                    "company_name": "Example AI",
                    "location": {"name": "Remote - Canada"},
                    "first_published": "2026-11-12T10:00:00Z",
                    "application_deadline": "2026-12-01",
                },
                {"title": "Incomplete listing"},
                None,
            ]
        }

        jobs = parse_greenhouse(response, "Example AI")

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["title"], "Remote AI Engineer")
        self.assertEqual(jobs[0]["summary"], "Build machine learning systems.")
        self.assertEqual(jobs[0]["company"], "Example AI")
        self.assertEqual(jobs[0]["location"], "Remote - Canada")
        self.assertEqual(jobs[0]["link"], "https://boards.greenhouse.io/example/jobs/123")
        self.assertEqual(jobs[0]["published"], "2026-11-12T10:00:00Z")
        self.assertEqual(jobs[0]["closing"], "2026-12-01")

    def test_rejects_unexpected_greenhouse_response_shape(self):
        response = Mock()
        response.json.return_value = {"positions": []}

        with self.assertRaisesRegex(ValueError, "unexpected Greenhouse response"):
            parse_greenhouse(response, "Example AI")

    def test_extracts_greenhouse_salary_only_when_the_period_is_explicit(self):
        response = Mock()
        response.json.return_value = {
            "jobs": [
                {
                    "title": "AI Engineer",
                    "absolute_url": "https://boards.greenhouse.io/example/jobs/123",
                    "pay_input_ranges": [
                        {
                            "title": "Base salary range",
                            "blurb": "The annual base salary range is listed below.",
                            "currency_type": "USD",
                            "min_cents": 12000000,
                            "max_cents": 18000000,
                        },
                        {
                            "title": "Bonus",
                            "blurb": "Annual bonus",
                            "currency_type": "USD",
                            "min_cents": 1000000,
                            "max_cents": 2000000,
                        },
                    ],
                    "metadata": [{"name": "Employment Type", "value": "Full-time"}],
                },
                {
                    "title": "ML Engineer",
                    "absolute_url": "https://boards.greenhouse.io/example/jobs/456",
                    "pay_input_ranges": [
                        {
                            "title": "Pay range",
                            "currency_type": "USD",
                            "min_cents": 10000000,
                            "max_cents": 20000000,
                        }
                    ],
                },
            ]
        }

        jobs = parse_greenhouse(response, "Example AI")

        self.assertEqual(jobs[0]["salary"], "USD 120,000-180,000 per year")
        self.assertEqual(jobs[0]["employment_type"], "Full-time")
        self.assertEqual(jobs[1]["salary"], "")


class AshbySourceTests(unittest.TestCase):
    def test_parses_public_postings_and_structured_compensation(self):
        response = Mock()
        response.json.return_value = {
            "jobs": [
                {
                    "id": "job-1",
                    "title": "Research Engineer",
                    "descriptionHtml": "<p>Build machine learning systems.</p>",
                    "jobUrl": "https://jobs.ashbyhq.com/openai/job-1",
                    "location": "Remote - US",
                    "locationRestrictions": ["United States"],
                    "isRemote": True,
                    "workplaceType": "Remote",
                    "employmentType": "FullTime",
                    "publishedAt": "2026-11-30T10:00:00Z",
                    "compensation": {
                        "compensationTiers": [
                            {
                                "components": [
                                    {
                                        "compensationType": "EquityCashValue",
                                        "interval": "1 YEAR",
                                        "currencyCode": "USD",
                                        "minValue": 10,
                                        "maxValue": 20,
                                    },
                                    {
                                        "compensationType": "Salary",
                                        "interval": "1 YEAR",
                                        "currencyCode": "USD",
                                        "minValue": 200000,
                                        "maxValue": 300000,
                                    },
                                ]
                            }
                        ]
                    },
                },
                None,
            ]
        }

        jobs = parse_ashby(response, "OpenAI")

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["summary"], "Build machine learning systems.")
        self.assertEqual(jobs[0]["salary"], "USD 200,000-300,000 per year")
        self.assertEqual(jobs[0]["employment_type"], "FullTime")
        self.assertEqual(jobs[0]["workplace_type"], "Remote")
        self.assertEqual(jobs[0]["location_restrictions"], "United States")

    def test_rejects_unexpected_ashby_response_shape(self):
        response = Mock()
        response.json.return_value = {"postings": []}

        with self.assertRaisesRegex(ValueError, "unexpected response"):
            parse_ashby(response, "OpenAI")


class LeverSourceTests(unittest.TestCase):
    def test_parses_public_postings_with_description_salary_and_work_mode(self):
        response = Mock()
        response.json.return_value = [
            {
                "id": "job-2",
                "text": "ML Engineer",
                "hostedUrl": "https://jobs.lever.co/spotify/job-2",
                "createdAt": 1796032800000,
                "workplaceType": "Hybrid",
                "categories": {"location": "Remote", "commitment": "Full-time"},
                "description": "<p>Train machine learning models.</p>",
                "lists": [{"text": "Requirements", "content": "<li>Python</li>"}],
                "additional": "<p>Apply today.</p>",
                "salaryRange": {
                    "min": 100000,
                    "max": 150000,
                    "currency": "USD",
                    "interval": "per-year-salary",
                },
            },
            None,
        ]

        jobs = parse_lever(response, "Spotify")

        self.assertEqual(len(jobs), 1)
        self.assertIn("Train machine learning models.", jobs[0]["summary"])
        self.assertIn("Requirements Python", jobs[0]["summary"])
        self.assertEqual(jobs[0]["salary"], "USD 100,000-150,000 per year")
        self.assertEqual(jobs[0]["workplace_type"], "Hybrid")
        self.assertEqual(jobs[0]["employment_type"], "Full-time")
        self.assertTrue(jobs[0]["published"].startswith("2026-11-30"))

    def test_rejects_unexpected_lever_response_shape(self):
        response = Mock()
        response.json.return_value = {"jobs": []}

        with self.assertRaisesRegex(ValueError, "Lever returned an unexpected response"):
            parse_lever(response, "Spotify")


if __name__ == "__main__":
    unittest.main()
