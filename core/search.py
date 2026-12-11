"""Retrieval: TF-IDF, BM25, multilingual embeddings, and a hybrid (BM25 + embeddings)."""
import os

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer

from .nlp import CATEGORY_WORDS, tokenize

EMBED_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
HYBRID_ALPHA = float(os.getenv("HYBRID_ALPHA", "0.5"))  # weight of BM25 in the hybrid score


def _identity(x):
    return x


def _minmax(x: np.ndarray) -> np.ndarray:
    lo, hi = float(np.min(x)), float(np.max(x))
    return np.zeros_like(x) if hi - lo < 1e-9 else (x - lo) / (hi - lo)


class SearchEngine:
    def __init__(self, df, use_embeddings: bool = True):
        self.df = df.reset_index(drop=True)
        docs = (self.df["title"] + " . " + self.df["text"]).tolist()
        self.doc_tokens = [tokenize(d) for d in docs]
        self.vocab = {t for toks in self.doc_tokens for t in toks}
        # vehicle/service categories named in each title (used to demote off-category passages)
        self.title_cats = [set(tokenize(t)) & CATEGORY_WORDS for t in self.df["title"]]

        self.bm25 = BM25Okapi(self.doc_tokens)
        self.tfidf = TfidfVectorizer(analyzer=_identity, sublinear_tf=True)
        self.tfidf_matrix = self.tfidf.fit_transform(self.doc_tokens)

        self.embedder, self.doc_emb, self.embed_error = None, None, ""
        if use_embeddings:
            try:
                from fastembed import TextEmbedding  # small ONNX model, no torch needed
                self.embedder = TextEmbedding(EMBED_MODEL)
                self.doc_emb = self._embed(docs)
            except Exception as e:  # no internet / model missing -> lexical only, app still works
                self.embedder, self.embed_error = None, f"{type(e).__name__}: {e}"

    @property
    def has_embeddings(self) -> bool:
        return self.doc_emb is not None

    def _embed(self, texts):
        v = np.array(list(self.embedder.embed(texts)), dtype=np.float32)
        return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)

    def query_tokens(self, query: str):
        return tokenize(query, vocab=self.vocab)

    def all_scores(self, query: str) -> dict:
        """Score every passage with every method."""
        qt = self.query_tokens(query)
        bm25 = np.array(self.bm25.get_scores(qt)) if qt else np.zeros(len(self.df))
        tfidf = (self.tfidf_matrix @ self.tfidf.transform([qt]).T).toarray().ravel() if qt else np.zeros(len(self.df))
        out = {"bm25": bm25, "tfidf": tfidf, "tokens": qt}
        if self.has_embeddings:
            emb = self.doc_emb @ self._embed([query])[0]
            out["emb"] = emb
            out["hybrid"] = HYBRID_ALPHA * _minmax(bm25) + (1 - HYBRID_ALPHA) * _minmax(emb)
        else:  # lexical hybrid fallback
            out["hybrid"] = HYBRID_ALPHA * _minmax(bm25) + (1 - HYBRID_ALPHA) * _minmax(tfidf)
        # rerank: a passage whose title is about a category the user did not ask about
        # (e.g. "Rickshaw" or "Duplicate" for a general question) is demoted by 20% per extra category
        qcats = set(qt) & CATEGORY_WORDS
        penalty = np.array([0.8 ** len(c - qcats) for c in self.title_cats])
        out["hybrid"] = out["hybrid"] * penalty
        return out

    def search(self, query: str, method: str = "hybrid", k: int = 10, scores: dict = None) -> list:
        s = scores or self.all_scores(query)
        if method not in s:
            method = "hybrid"
        order = np.argsort(-s[method])[:k]
        results = []
        for i in order:
            row = self.df.iloc[int(i)].to_dict()
            row.update(score=float(s[method][i]), bm25=float(s["bm25"][i]), tfidf=float(s["tfidf"][i]),
                       emb=float(s["emb"][i]) if "emb" in s else None, idx=int(i))
            results.append(row)
        return results
