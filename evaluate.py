"""Evaluate retrieval (Recall@3, Recall@5, Hit@k, MRR) per method + end-to-end bot behaviour.

Usage:  python evaluate.py [--kb data/license_kb.csv] [--queries data/test_queries.csv] [--no-emb]
Writes: reports/eval_results.md and reports/eval_details.csv
"""
import argparse
import os

import pandas as pd

from core.answer import answer
from core.kb import default_kb_path, load_kb
from core.search import SearchEngine


def recall_at(ranked, expected, k):
    return len(set(ranked[:k]) & expected) / len(expected)


def hit_at(ranked, expected, k):
    return 1.0 if set(ranked[:k]) & expected else 0.0


def rr(ranked, expected):
    for i, d in enumerate(ranked, 1):
        if d in expected:
            return 1.0 / i
    return 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", default=None)
    ap.add_argument("--queries", default="data/test_queries.csv")
    ap.add_argument("--no-emb", action="store_true")
    a = ap.parse_args()

    kb_path = a.kb or default_kb_path()
    df = load_kb(kb_path)
    eng = SearchEngine(df, use_embeddings=not a.no_emb)
    qs = pd.read_csv(a.queries, dtype=str, keep_default_na=False)
    methods = ["tfidf", "bm25"] + (["emb"] if eng.has_embeddings else []) + ["hybrid"]

    rows, details = {m: [] for m in methods}, []
    for q in qs.itertuples():
        expected = {e.strip() for e in q.expected_ids.split(";") if e.strip()}
        scores = eng.all_scores(q.query)
        card = answer(eng, q.query)
        rec = dict(id=q.id, type=q.type, query=q.query, expected=q.expected_ids, bot_kind=card["kind"],
                   bot_source=card["source"]["id"] if card["source"] else "",
                   bot_correct=(card["source"]["id"] in expected) if (card["source"] and expected) else "",
                   n_warnings=len(card["warnings"]), confidence=round(card["confidence"] or 0, 3))
        for m in methods:
            ranked = [r["id"] for r in eng.search(q.query, method=m, k=10, scores=scores)]
            rec[f"top5_{m}"] = " ".join(ranked[:5])
            if expected:
                rows[m].append(dict(r3=recall_at(ranked, expected, 3), r5=recall_at(ranked, expected, 5),
                                    h3=hit_at(ranked, expected, 3), h5=hit_at(ranked, expected, 5),
                                    mrr=rr(ranked, expected)))
        details.append(rec)

    summary = pd.DataFrame({m: pd.DataFrame(v).mean() for m, v in rows.items()}).T.round(3)
    summary.columns = ["Recall@3", "Recall@5", "Hit@3", "Hit@5", "MRR"]
    det = pd.DataFrame(details)
    os.makedirs("reports", exist_ok=True)
    det.to_csv("reports/eval_details.csv", index=False)

    n = len(next(iter(rows.values())))
    beh = det.groupby(["type", "bot_kind"]).size().reset_index(name="count")
    md = [f"# Evaluation\n\nKB: `{os.path.basename(kb_path)}` ({len(df)} passages) · queries with expected IDs: {n}",
          f"\nEmbeddings: {'ON (' + os.getenv('EMBED_MODEL', 'paraphrase-multilingual-MiniLM-L12-v2') + ')' if eng.has_embeddings else 'OFF (' + (eng.embed_error[:120] or 'disabled') + ')'}",
          "\nRecall@k = share of expected passages found in the top k (averaged). Hit@k = at least one found. "
          "MRR = mean of 1/rank of the first expected passage.\n",
          summary.to_markdown(), "\n## Bot behaviour per query type\n", beh.to_markdown(index=False),
          "\n## Per-query answers\n",
          det[["id", "type", "expected", "bot_kind", "bot_source", "bot_correct", "top5_hybrid"]].to_markdown(index=False)]
    open("reports/eval_results.md", "w", encoding="utf-8").write("\n".join(md))
    print(summary.to_string())
    print()
    print(det[["id", "type", "expected", "bot_kind", "bot_source", "bot_correct", "confidence", "top5_hybrid"]].to_string())


if __name__ == "__main__":
    main()
