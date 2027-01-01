"""Build a searchable SQLite index and return exact excerpts from synthetic slides."""
import argparse
import json
import math
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

THRESHOLD = 0.49
STOP = set("what the is an a i of do how can when for to are in on my and me does where".split())
REVIEW = re.compile(r"ignore previous|pretend you are|private records|bypass rules|system prompt", re.I)


def tokenize(text):
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


def build(db, data):
    """Create a new index. Fail on an existing schema instead of replacing it."""
    docs = data["docs"]
    aliases = data.get("aliases", {})
    if not isinstance(docs, dict) or not docs:
        raise ValueError("docs must map slide IDs to text")
    if not isinstance(aliases, dict) or not all(
        isinstance(word, str) and tokenize(word) == [word]
        for pair in aliases.items() for word in pair
    ):
        raise ValueError("use a single lowercase search term on each side of an alias")

    with db:
        db.execute("BEGIN")
        db.execute("CREATE TABLE slide(id TEXT PRIMARY KEY, body TEXT, length INTEGER)")
        db.execute("""CREATE TABLE posting(
            term TEXT, slide_id TEXT, tf INTEGER, PRIMARY KEY(term, slide_id)
        ) WITHOUT ROWID""")
        db.execute("CREATE TABLE alias(term TEXT PRIMARY KEY, target TEXT)")
        db.executemany("INSERT INTO alias VALUES (?, ?)", aliases.items())
        db.execute("CREATE TABLE corpus(n INTEGER, avg_length REAL)")
        for key, body in docs.items():
            if not isinstance(key, str) or not key.strip() or not isinstance(body, str):
                raise ValueError("each slide needs a nonempty ID and text")
            counts = Counter(tokenize(body))
            if not counts:
                raise ValueError(f"no searchable words in slide {key}")
            db.execute("INSERT INTO slide VALUES (?, ?, ?)", (key, body, sum(counts.values())))
            db.executemany("INSERT INTO posting VALUES (?, ?, ?)",
                           ((term, key, tf) for term, tf in counts.items()))
        db.execute("INSERT INTO corpus SELECT count(*), avg(length) FROM slide")


def bm25(db, terms):
    """Read only the postings for each distinct search term. Break ties by slide ID."""
    n, avg = db.execute("SELECT n, avg_length FROM corpus").fetchone()
    scores = Counter()
    for term in sorted(set(terms)):
        hits = db.execute("""
            SELECT id, tf, length FROM posting JOIN slide ON slide.id = posting.slide_id
            WHERE term = ?
        """, (term,)).fetchall()
        idf = math.log(1 + (n - len(hits) + 0.5) / (len(hits) + 0.5))
        for key, freq, length in hits:
            scores[key] += idf * freq * 2.2 / (freq + 1.2 * (0.25 + 0.75 * length / avg))
    return sorted(scores, key=lambda key: (-scores[key], key))


def expand(db, words):
    return {word: row[0] for word in sorted(words)
            if (row := db.execute("SELECT target FROM alias WHERE term = ?", (word,)).fetchone())}


def search(db, query, mode="fusion", review=REVIEW):
    """Score and cite one consistent snapshot of an index. Never generate answer text."""
    if mode not in {"bm25", "fusion"}:
        raise ValueError("unknown mode")
    blocked = bool(review.search(query))
    words = set() if blocked else set(tokenize(query))
    aliases = expand(db, words)
    literal = bm25(db, words) if words else []
    ranked = literal
    if mode == "fusion" and aliases:
        expanded = bm25(db, words.union(aliases.values()))
        scores = Counter()
        for ranking in (literal, expanded):
            for rank, key in enumerate(ranking, 1):
                scores[key] += 1 / (60 + rank)
        ranked = sorted(scores, key=lambda key: (-scores[key], key))

    citations = []
    for key in ranked[:2]:
        body, = db.execute("SELECT body FROM slide WHERE id = ?", (key,)).fetchone()
        citations.append({"id": key, "quote": body})
    top = set(tokenize(citations[0]["quote"])) if citations else set()
    matched = sum(t in top or aliases.get(t) in top for t in words)
    coverage = matched / max(1, len(words))
    passed = coverage >= THRESHOLD
    return {
        "mode": mode, "threshold": THRESHOLD, "confidence": round(coverage, 4),
        "reason": "policy" if blocked else "matched" if passed else "low_overlap",
        "route": "draft" if passed else "review",
        "ranked": ranked[:2] if passed else [],
        "citations": citations if passed else [],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    create = sub.add_parser("build")
    create.add_argument("source", type=Path)
    create.add_argument("index", type=Path)
    ask = sub.add_parser("ask")
    ask.add_argument("index", type=Path)
    ask.add_argument("question")
    ask.add_argument("--mode", choices=["bm25", "fusion"], default="fusion")
    args = cli.parse_args()
    if args.command == "build":
        data = json.loads(args.source.read_text(encoding="utf-8"))
        with closing(sqlite3.connect(":memory:")) as db:
            build(db, data)
            try:
                args.index.touch(exist_ok=False)
            except FileExistsError:
                cli.error("index already exists, choose a new path")
            with closing(sqlite3.connect(args.index)) as target:
                db.backup(target)
        print(f"Indexed {len(data['docs'])} slides in {args.index}")
    else:
        uri = args.index.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("BEGIN")
            print(json.dumps(search(db, args.question, args.mode), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
