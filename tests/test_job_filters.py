import unittest

from career_engine import (
    ELIGIBLE_INDIA,
    INELIGIBLE_INDIA,
    UNKNOWN_ELIGIBILITY,
    india_eligibility_status,
    is_fresher_experience,
    is_fully_remote,
)
from jobs import remote_status_for, work_classification


class JobFilterTests(unittest.TestCase):
    def test_only_confirmed_entry_level_experience_is_eligible(self):
        self.assertTrue(is_fresher_experience("Graduate Software Engineer (AI)"))
        self.assertTrue(is_fresher_experience("Junior ML Engineer"))
        self.assertTrue(is_fresher_experience("AI Engineer", "0-2 years experience"))
        self.assertFalse(is_fresher_experience("AI Engineer", "Experience not specified"))
        self.assertFalse(is_fresher_experience("AI Engineer", "3+ years experience"))
        self.assertFalse(
            is_fresher_experience("Junior AI Engineer", "More than 2 years required")
        )
        self.assertFalse(
            is_fresher_experience("Junior AI Engineer", "Three years required")
        )
        self.assertTrue(
            is_fresher_experience("Junior AI Engineer", "Joined three years ago")
        )

    def test_requires_fully_remote_status(self):
        self.assertTrue(is_fully_remote("AI Engineer", remote=True))
        self.assertFalse(is_fully_remote("AI Engineer"))
        self.assertFalse(is_fully_remote("Remote AI Engineer", "Hybrid schedule"))

    def test_india_eligibility_is_tristate(self):
        self.assertEqual(india_eligibility_status(location="Worldwide"), ELIGIBLE_INDIA)
        self.assertEqual(india_eligibility_status("You can work from anywhere"), ELIGIBLE_INDIA)
        self.assertEqual(india_eligibility_status(location="US only"), INELIGIBLE_INDIA)
        self.assertEqual(
            india_eligibility_status(location="Remote", location_restrictions="US"),
            INELIGIBLE_INDIA,
        )
        self.assertEqual(india_eligibility_status("Remote, US only"), INELIGIBLE_INDIA)
        self.assertEqual(india_eligibility_status(), UNKNOWN_ELIGIBILITY)
        self.assertEqual(
            india_eligibility_status("Applicants are not eligible in India"),
            INELIGIBLE_INDIA,
        )
        self.assertEqual(
            india_eligibility_status(location="Remote - Global"),
            ELIGIBLE_INDIA,
        )
        self.assertEqual(
            india_eligibility_status(location="Remote - Asia, India"),
            ELIGIBLE_INDIA,
        )
        self.assertEqual(
            india_eligibility_status("Requires US work authorization"),
            INELIGIBLE_INDIA,
        )

    def test_remote_classification_keeps_worldwide_and_india_eligibility_separate(self):
        self.assertEqual(
            work_classification(
                {"location": "Worldwide"}, "fully_remote", UNKNOWN_ELIGIBILITY
            ),
            "Fully Remote — Worldwide (India eligibility unknown)",
        )
        self.assertEqual(
            work_classification({"location": "India"}, "fully_remote", ELIGIBLE_INDIA),
            "Fully Remote — India Eligible",
        )
        self.assertEqual(
            work_classification(
                {"location": "US only"}, "fully_remote", INELIGIBLE_INDIA
            ),
            "Fully Remote — Restricted Countries",
        )

    def test_description_mention_alone_is_not_remote_evidence(self):
        self.assertFalse(is_fully_remote("AI Engineer", "Our team works with remote offices."))

    def test_structured_workplace_type_overrides_ambiguous_remote_flag(self):
        self.assertEqual(
            remote_status_for(
                {
                    "title": "AI Engineer",
                    "summary": "The team occasionally meets on-site.",
                    "location": "Remote",
                    "remote": True,
                    "workplace_type": "Hybrid",
                }
            ),
            "hybrid",
        )
        self.assertEqual(
            remote_status_for(
                {
                    "title": "AI Engineer",
                    "summary": "",
                    "location": "Remote",
                    "remote": False,
                    "workplace_type": "Remote",
                }
            ),
            "fully_remote",
        )


if __name__ == "__main__":
    unittest.main()
