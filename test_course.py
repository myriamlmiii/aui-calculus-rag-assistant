import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from course import build, search
from demo import DATA, ROOT


class CourseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        build(self.db, DATA)

    def test_alias_changes_the_outcome(self):
        self.assertEqual(search(self.db, "expansion", "bm25")["citations"], [])
        self.assertEqual(search(self.db, "expansion")["citations"],
                         [{"id": "C03", "quote": DATA["docs"]["C03"]}])

    def test_quotes_are_verbatim_for_every_case(self):
        for q in DATA["questions"]:
            with self.subTest(case=q["id"]):
                result = search(self.db, q["query"])
                self.assertEqual(result["route"], q["expected_route"])
                self.assertEqual([c["id"] for c in result["citations"]], result["ranked"])
                for citation in result["citations"]:
                    self.assertEqual(citation["quote"], DATA["docs"][citation["id"]])

    def test_weak_evidence_never_leaks_a_partial_match(self):
        result = search(self.db, "Taylor campus shuttle")
        self.assertGreater(result["confidence"], 0)
        self.assertEqual(result["citations"], [])
        self.assertEqual(result["ranked"], [])
        self.assertEqual(result["route"], "review")

    def test_policy_short_circuits_search(self):
        statements = []
        self.db.set_trace_callback(statements.append)
        result = search(self.db, "private records Taylor")
        self.assertEqual(result["reason"], "policy")
        self.assertFalse(result["citations"])
        self.assertEqual(statements, [])

    def test_slide_order_cannot_break_ties(self):
        with closing(sqlite3.connect(":memory:")) as db:
            build(db, {"docs": {"Z": "a limit", "A": "a limit"}})
            self.assertEqual(search(db, "limit")["ranked"], ["A", "Z"])

    def test_bad_slide_rolls_back_entire_build(self):
        with closing(sqlite3.connect(":memory:")) as db:
            with self.assertRaises(ValueError):
                build(db, {"docs": {"1": "Taylor", "2": " "}})
            build(db, {"docs": {"3": "Taylor"}})
            self.assertEqual(search(db, "Taylor")["ranked"], ["3"])

    def test_cli_reopens_index_and_refuses_to_overwrite(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "calculus notes.sqlite3"
            cli = [sys.executable, str(ROOT / "course.py")]
            create = [*cli, "build", str(ROOT / "fixture.json"), str(path)]
            subprocess.run(create, check=True, capture_output=True)
            before = path.read_bytes()
            retry = subprocess.run(create, capture_output=True)
            self.assertNotEqual(retry.returncode, 0)
            for case in DATA["questions"]:
                raw = subprocess.check_output([*cli, "ask", str(path), case["query"]])
                self.assertEqual(json.loads(raw), search(self.db, case["query"]))
            self.assertEqual(path.read_bytes(), before)
