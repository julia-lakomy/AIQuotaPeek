import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from usage_parser import parse_usage


NOW = datetime(2026, 10, 25, 18, 0, tzinfo=ZoneInfo("Europe/Warsaw"))


class UsageParserTests(unittest.TestCase):
    def test_claude_reset_with_month_and_day_across_new_year(self):
        page = "Your usage\nFresh week. 9% of your weekly limit used.\nThis week\nResets Jan 2, 6:00 PM\n"
        now = datetime(2026, 12, 26, 19, 0, tzinfo=ZoneInfo("Europe/Warsaw"))
        result = parse_usage("claude", page, now)
        self.assertEqual(result["weekly"], {"remaining": 91, "reset": "sobota 18:00"})

    def test_claude_reset_with_month_and_day_in_current_year(self):
        page = "Your usage\n9% of your weekly limit used.\nThis week\nResets January 2, 6:00 PM\n"
        now = datetime(2027, 1, 1, 19, 0, tzinfo=ZoneInfo("Europe/Warsaw"))
        result = parse_usage("claude", page, now)
        self.assertEqual(result["weekly"]["reset"], "sobota 18:00")

    def test_claude_reset_invalid_calendar_date_is_not_guessed(self):
        page = "Your usage\n9% of your weekly limit used.\nThis week\nResets Feb 30, 6:00 PM\n"
        result = parse_usage("claude", page, NOW)
        self.assertIsNone(result["weekly"]["reset"])

    def test_claude_weekly_summary_with_unlabelled_chart_percent(self):
        page = """Your usage
Usage overview
35% of your weekly limit used.
This week
Monday to Sunday
Resets at 7:00 PM
45% of some other limit
"""
        result = parse_usage("claude", page, NOW)
        self.assertEqual(result["weekly"]["remaining"], 65)
        self.assertIsNotNone(result["weekly"]["reset"])
        self.assertNotIn("session", result)

    def test_claude_weekly_summary_requires_usage_heading(self):
        result = parse_usage("claude", "35% of your weekly limit used.\nThis week\n", NOW)
        self.assertIsNone(result["weekly"]["remaining"])

    def test_claude_weekly_summary_with_prefix_on_same_line(self):
        page = """Your usage
Usage overview
Last week. 42% of your weekly limit used.
This week
Resets Sunday, 7:00 PM
99%
"""
        result = parse_usage("claude", page, NOW)
        self.assertEqual(result["weekly"]["remaining"], 58)
        self.assertEqual(result["weekly"]["reset"], "niedziela 19:00")
        self.assertNotIn("session", result)

    def test_claude_weekly_summary_rejects_out_of_range_percent(self):
        for value in ("101", "1234"):
            with self.subTest(value=value):
                page = f"Your usage\nThis week. {value}% of your weekly limit used.\nThis week\n"
                result = parse_usage("claude", page, NOW)
                self.assertIsNone(result["weekly"]["remaining"])

    def test_claude_pace_warning_uses_weekly_chart_percent(self):
        page = """Your usage
Plan
Heads up. At this pace you’ll run out tomorrow evening, before Saturday’s reset.
Buy usage credits
This week
2x
Resets Saturday 6:00 PM
2x usage until Jan 3
Now: day 4 of 7
74%
Usage we’re covering for you
Holiday usage
Ends Jan 3
Limit resets
"""
        result = parse_usage("claude", page, NOW)
        self.assertEqual(result["weekly"], {"remaining": 26, "reset": "sobota 18:00"})

    def test_claude_chart_percent_is_rejected_when_ambiguous(self):
        pages = {
            "no reset": "This week\n74%\nLimit resets\n",
            "two values": "This week\nResets Saturday 6:00 PM\n74%\n10%\nLimit resets\n",
            "other section": "This week\nResets Saturday 6:00 PM\nHoliday usage\n74%\n",
            "out of range": "This week\nResets Saturday 6:00 PM\n101%\nLimit resets\n",
        }
        for name, page in pages.items():
            with self.subTest(name=name):
                result = parse_usage("claude", "Your usage\n" + page, NOW)
                self.assertIsNone(result["weekly"]["remaining"])

    def test_claude_used_becomes_remaining_and_resets_are_local(self):
        page = """Settings
Usage
Current session
Resets at 10:30 PM
88% used
Weekly limits
Resets Saturday 6:00 PM
58% used
Extra usage
99% used
"""
        result = parse_usage("claude", page, NOW)
        self.assertNotIn("session", result)
        self.assertEqual(result["weekly"], {"remaining": 42, "reset": "sobota 18:00"})

    def test_chatgpt_weekly_limit_in_polish(self):
        page = """Użycie
Limit tygodniowy
Reset za 6 dni i 23 godz.
Pozostało 100%
"""
        result = parse_usage("chatgpt", page, NOW)
        self.assertNotIn("session", result)
        self.assertEqual(result["weekly"]["remaining"], 100)
        self.assertTrue(result["weekly"]["reset"].startswith("~niedziela"))

    def test_unrelated_percent_is_not_mistaken_for_a_limit(self):
        page = """Extra usage
92% used
Current session
Resets at 10:30 PM
0% used
Weekly limits
0% used
"""
        result = parse_usage("claude", page, NOW)
        self.assertNotIn("session", result)
        self.assertEqual(result["weekly"]["remaining"], 100)

    def test_missing_headings_yield_no_values(self):
        result = parse_usage("chatgpt", "Sign in\n42% remaining", NOW)
        self.assertNotIn("session", result)
        self.assertIsNone(result["weekly"]["remaining"])

    def test_concatenated_claude_labels_from_rendered_page(self):
        page = "Current sessionResets at 10:30 PM0% used\nWeekly limitsResets Saturday 6:00 PM0% used"
        result = parse_usage("claude", page, NOW)
        self.assertNotIn("session", result)
        self.assertEqual(result["weekly"]["remaining"], 100)

    def test_chatgpt_live_english_weekly_remaining(self):
        page = "Weekly limit\nResets in 6d 23h\n96% left\n"
        result = parse_usage("chatgpt", page, NOW)
        self.assertEqual(result["weekly"]["remaining"], 96)

    def test_claude_does_not_infer_weekly_from_session_block(self):
        page = """Usage
You have 100% of your weekly limit remaining
Current session
Resets at 10:30 PM
0% used
This week
-
Resets Saturday 6:00 PM
0% used
"""
        result = parse_usage("claude", page, NOW)
        self.assertNotIn("session", result)
        self.assertEqual(result["weekly"], {"remaining": None, "reset": None})

    def test_claude_weekly_usage_without_session_metric(self):
        page = """This week
92% used
Your usage
No usage yet. 100% of your weekly limit is available.
This week
Resets Saturday 6:00 PM
0% used
Limit resets
No resets right now
Extra usage
"""
        result = parse_usage("claude", page, NOW)
        self.assertNotIn("session", result)
        self.assertEqual(result["weekly"], {"remaining": 100, "reset": "sobota 18:00"})

    def test_session_only_is_not_reported_as_weekly(self):
        for service in ("chatgpt", "claude"):
            with self.subTest(service=service):
                result = parse_usage(service, "Current session\nResets at 10:30 PM\n42% used\n", NOW)
                self.assertEqual(result, {"weekly": {"remaining": None, "reset": None}})


if __name__ == "__main__":
    unittest.main()
