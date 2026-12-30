# Calculus II · A tutor that cites the slide

**Designed for 600 students** at Al Akhawayn University. Students can check each answer against its source in the lecture notes.

[Case study](https://www.meriemlmoubariki.pro/work/calculus-tutor) · [Try sample notes](https://myriamlmiii.github.io/myriamlmiii/#tutor) · [Evaluation](#evaluation)

## Application architecture

```mermaid
flowchart TD
  A["Student"] --> B["HTTPS · Nginx and fail2ban"]
  B --> C["FastAPI · Oracle Cloud"]
  C <--> D["Entra ID · OIDC and PKCE"]
  D --> E["Microsoft Graph · OneNote"]
  E --> F["Course passages"]
  C --> G["Query and optional HyDE expansion"]
  F --> H["FAISS and BM25"]
  G --> H
  H --> I["RRF and BGE reranking"]
  I --> J["Cited explanation or abstention"]
```

The university deployment used Docker and a private suite of **325 automated tests**. The public version reproduces the retrieval decision on synthetic notes. It excludes course material, authentication settings and student data.

## Evaluation

In the original October 2026 run, the assistant ranked the correct page first on 24 of 24 answerable questions and abstained on all three unmatched questions. That gives MRR 1.000 and, with one relevant page per question, Recall@12 and nDCG@12 of 1.000. These last two values follow directly from the first-place ranks. The tuning process used the same fixture. A separate course evaluation scored **47/50** answers correct.

The smaller public check covers ten answerable questions and two unmatched queries. Try `q8` to see why “expansion” finds a slide on Taylor polynomials.

| Public run | Recall@2 | MRR@2 | nDCG@2 | Context precision | Context recall | Abstentions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.80 | 0.80 | 0.80 | 0.70 | 0.80 | 2/2 |
| BM25 + expansion + RRF | 1.00 | 1.00 | 1.00 | 0.90 | 1.00 | 2/2 |

## Reproduce the public evaluation

```sh
python3 demo.py
python3 inspect_case.py q8
python3 -m unittest discover -v
```

[Golden questions](fixture.json) · [Machine-readable results](results.json) · [Scorer](evaluate.py)

The offline demo uses six invented passages. It compares BM25 against reciprocal rank fusion of BM25 and a second BM25 search expanded with a small alias dictionary. For each ranked list a document receives 1 / (60 + rank). The trace prints document IDs, decision, elapsed time and the threshold. It omits the message text.

Confidence here means the fraction of query terms matched by the top passage after alias expansion. It is a heuristic. A score below 0.49 sends the case to review. Context precision divides unique relevant hits by returned passages. Context recall counts gold passage IDs covered, so it equals Recall@2 here. No generation quality is inferred from those scores.

The questions and the aliases were written together. These are regression tests, not an independent benchmark. The public implementation runs locally with Python 3.10+ and no accounts or network calls.


## Run in Docker

```sh
docker compose run --rm evaluate
docker compose run --rm evaluate python -m unittest discover -v
```

[GitHub Actions](https://github.com/myriamlmiii/aui-calculus-rag-assistant/actions) runs the public tests and Docker smoke check on each push. The first build downloads the Python base image.
