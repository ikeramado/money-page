"""Structure of the step 0 documents: the decision page and the criteria."""

import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"

DECISION_SECTIONS = [
    "Problem",
    "Evidence",
    "Decisions taken here",
    "Appetite",
    "Rabbit holes",
    "No-gos",
    "Decision",
]


def sections(text):
    """Map each '## ' heading to the text under it, up to the next heading."""
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts), 2)}


class DecisionPageTest(unittest.TestCase):
    def setUp(self):
        self.sections = sections((DOCS / "decision-page.md").read_text())

    def test_has_every_section_in_order(self):
        self.assertEqual(list(self.sections), DECISION_SECTIONS)

    def test_every_section_has_content(self):
        self.assertEqual(len(self.sections), len(DECISION_SECTIONS))
        for name, body in self.sections.items():
            self.assertTrue(body.strip(), f"section {name!r} is empty")

    def test_decision_says_go_no_go_or_later(self):
        decision = self.sections["Decision"]
        self.assertRegex(decision, r"\*\*(Go|No-go|Later)\*\*")


class CriteriaTest(unittest.TestCase):
    def setUp(self):
        text = (DOCS / "criteria.md").read_text()
        self.goals = re.search(r"^Goals: (.+)$", text, flags=re.MULTILINE)
        self.non_goals = re.search(r"^Non-goals: (.+)$", text, flags=re.MULTILINE)
        self.rows = re.findall(
            r"^\| (C\d+) \| (.*?) \| (.*?) \|$", text, flags=re.MULTILINE
        )

    def test_goals_and_non_goals_are_stated(self):
        self.assertIsNotNone(self.goals)
        self.assertIsNotNone(self.non_goals)

    def test_criteria_are_numbered_without_gaps(self):
        self.assertGreater(len(self.rows), 0)
        ids = [row[0] for row in self.rows]
        self.assertEqual(ids, [f"C{i}" for i in range(1, len(ids) + 1)])

    def test_every_criterion_names_what_checks_it(self):
        self.assertGreater(len(self.rows), 0)
        for cid, condition, checked_by in self.rows:
            self.assertTrue(condition.strip(), f"{cid} has no condition")
            self.assertTrue(checked_by.strip(), f"{cid} names no check")


if __name__ == "__main__":
    unittest.main()
