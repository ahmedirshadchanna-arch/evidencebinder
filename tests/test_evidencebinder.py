import tempfile
import unittest
from pathlib import Path
from unittest import mock

import binder
import evidencebinder

HERE = Path(__file__).resolve().parent.parent / "example"


def quiet(function, *args, **kwargs):
    with mock.patch("builtins.print"):
        return function(*args, **kwargs)


class Standards(unittest.TestCase):
    def test_lines_are_parsed(self):
        found = binder.parse_standards("# note\n1.1: Outcomes are published | outcomes, syllabus\n")
        self.assertEqual(found, [{"id": "1.1", "text": "Outcomes are published", "keywords": "outcomes, syllabus"}])

    def test_bad_lines_are_refused(self):
        for bad in ("no id here", "1: a\n1: b", "none: x", ""):
            with self.assertRaises(ValueError):
                binder.parse_standards(bad)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.folder = self.root / "documents"
        self.folder.mkdir()
        for source in (HERE / "documents").iterdir():
            (self.folder / source.name).write_bytes(source.read_bytes())
        (self.folder / "photo.jpg").write_bytes(b"x")
        self.standards = binder.parse_standards((HERE / "standards.txt").read_text(encoding="utf-8"))
        self.store = evidencebinder.scan(self.folder, self.standards, {})

    def tearDown(self):
        self.temporary.cleanup()

    def first_suggestion(self, name):
        return self.store["documents"][name]["suggestions"][0]["id"]

    def review(self, *answers):
        replies = iter(answers)
        quiet(evidencebinder.review, self.store, ask=lambda _: next(replies), show=lambda _: None)

    def sort_all(self):
        # course survey, curriculum minutes, lab notice, photo, workshop
        self.review("a", "1.1", "bad id", "a", "none", "s")

    def test_suggestions_match_the_example(self):
        self.assertEqual(self.first_suggestion("course-survey-summary.txt"), "1.2")
        self.assertEqual(self.first_suggestion("curriculum-committee-minutes.txt"), "1.1")
        self.assertEqual(self.first_suggestion("lab-notice.txt"), "3.1")
        self.assertEqual(self.first_suggestion("staff-workshop-attendance.md"), "2.1")

    def test_suggestions_never_close_a_gap(self):
        text, by_standard = evidencebinder.report_text(self.store)
        self.assertIn("GAPS: 5 of 5", text)
        self.assertNotIn("compliant", text.lower())

    def test_confirmed_links_and_gaps(self):
        self.sort_all()
        text = evidencebinder.report(self.store, self.root / "out", copy=True)
        self.assertIn("GAPS: 2 of 5", text)
        self.assertIn("NOT SORTED YET", text)
        self.assertIn("photo.jpg: file type not supported", text)
        self.assertTrue((self.root / "out" / "binder" / "02 1.2" / "course-survey-summary.txt").is_file())
        self.assertIn("4.1,Graduate employment is tracked,", (self.root / "out" / "evidence.csv").read_text("utf-8-sig"))

    def test_a_changed_file_is_no_longer_counted(self):
        self.sort_all()
        (self.folder / "lab-notice.txt").write_text("Rewritten.", encoding="utf-8")
        self.assertIn("CHANGED OR MISSING", evidencebinder.report_text(self.store)[0])
        evidencebinder.scan(self.folder, self.standards, self.store)
        self.assertIsNone(self.store["documents"]["lab-notice.txt"]["decision"])
        self.assertEqual(self.store["documents"]["course-survey-summary.txt"]["decision"], ["1.2"])

    def test_output_cannot_go_inside_the_documents(self):
        with self.assertRaises(ValueError):
            evidencebinder.report(self.store, self.folder / "out")

    def test_model_suggestions_are_labelled(self):
        def embed(model, texts):
            return [[float("employment" in t.lower() or "lab" in t.lower()), 1.0] for t in texts]
        store = evidencebinder.scan(self.folder, self.standards, {}, model="m", embed=embed)
        by = {s["by"] for s in store["documents"]["lab-notice.txt"]["suggestions"]}
        self.assertEqual(by, {"words", "local model"})


if __name__ == "__main__":
    unittest.main()
