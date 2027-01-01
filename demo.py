"""Run the evaluation with the same SQLite retriever as the command line."""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from time import perf_counter

from course import THRESHOLD, bm25, build, expand, search, tokenize
from evaluate import aggregate

ROOT = Path(__file__).parent
DATA = json.loads((ROOT / "fixture.json").read_text(encoding="utf8"))
DOCS = DATA["docs"]
REVIEW = re.compile(DATA["review_pattern"], re.I)


def index():
    db = sqlite3.connect(":memory:")
    build(db, DATA)
    return db


def retrieve(query, expanded=False):
    words = set(tokenize(query))
    with closing(index()) as db:
        if expanded:
            words.update(expand(db, words).values())
        return bm25(db, words)


def trace(db, query, mode):
    start = perf_counter()
    result = search(db, query, mode, REVIEW)
    result.pop("citations")
    result["elapsed_ms"] = round(1000 * (perf_counter() - start), 3)
    return result


def run(query, mode="fusion"):
    with closing(index()) as db:
        return trace(db, query, mode)


def report(mode):
    with closing(index()) as db:
        cases = [{**q, **trace(db, q["query"], mode)} for q in DATA["questions"]]
    return aggregate(cases, 2)


if __name__ == "__main__":
    print(json.dumps({kind: report(kind) for kind in ["bm25", "fusion"]}, indent=2))
