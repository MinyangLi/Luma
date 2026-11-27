import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

from .provider import ProviderError
from .storage import encode

KNOWLEDGE = json.loads(Path(__file__).with_name("knowledge.json").read_text())


def tokens(value):
    result = re.findall(r"[a-z0-9_]+", value.lower())
    for run in re.findall(r"[\u4e00-\u9fff]+", value):
        result.extend(run)
        result.extend(run[i:i + 2] for i in range(len(run) - 1))
    return result


def scope_matches(candidate, scope):
    return all(candidate.get(key) in ("*", value) for key, value in scope.items())


def bm25(query, documents):
    terms = [Counter(tokens(doc)) for doc in documents]
    avg_length = sum(sum(t.values()) for t in terms) / max(1, len(terms)) or 1
    scores = [0.0] * len(terms)
    for word in set(tokens(query)):
        frequency = sum(word in term for term in terms)
        inverse = math.log(1 + (len(terms) - frequency + .5) / (frequency + .5))
        for i, term in enumerate(terms):
            count = term[word]
            norm = 1.2 * (.25 + .75 * sum(term.values()) / avg_length)
            scores[i] += inverse * count * 2.2 / (count + norm)
    return scores


def cosine(a, b):
    if len(a) != len(b):
        raise ProviderError("Embedding 维度不一致")
    denominator = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    return sum(x*y for x, y in zip(a, b)) / denominator if denominator else 0


class Retriever:
    def __init__(self, store, provider):
        self.store = store
        self.provider = provider

    def vectors(self, user_id, texts):
        c = self.provider.config
        keys, cached, missing = [], {}, {}
        for text in texts:
            key = hashlib.sha256(encode([user_id, c.embedding_url, c.embedding_model, text]).encode()).hexdigest()
            keys.append(key)
            row = self.store.db.execute("SELECT data FROM vectors WHERE id=?", (key,)).fetchone()
            if row:
                cached[key] = json.loads(row[0])
            else:
                missing[key] = text
        pending = list(missing.items())
        for offset in range(0, len(pending), 64):
            batch = pending[offset:offset + 64]
            vectors = self.provider.embeddings([text for _, text in batch])
            for (key, _), vector in zip(batch, vectors):
                cached[key] = vector
                self.store.db.execute("INSERT OR REPLACE INTO vectors VALUES (?,?)", (key, encode(vector)))
        return [cached[key] for key in keys]

    def retrieve(self, request):
        user = request["user_id"]
        scope = request["scope"]
        # Ownership filtering happens before lexical or semantic search.
        docs = self.store.documents(user)
        preferences = [d for d in docs if d["kind"] == "preference" and d["status"] in ("active", "conflicted") and scope_matches(d["scope"], scope)]
        episodes = [d for d in docs if d["kind"] == "episode"][:100]
        corpus = preferences + episodes + KNOWLEDGE
        query = encode({"scope": scope, "emotion": request["perception"]["emotion"], "instruction": request["instruction"]})
        texts = [encode({"text": d["text"], "scope": d.get("scope", {}), "goal": d.get("goal")}) for d in corpus]
        scores = bm25(query, texts)
        peak = max(scores, default=1) or 1
        scores = [s / peak for s in scores]
        mode, warning = "bm25", None
        if self.provider.config.embedding_enabled:
            try:
                vectors = self.vectors(user, [query] + texts)
                similarities = [max(0, cosine(vectors[0], vector)) for vector in vectors[1:]]
                scores = [s + similarity for s, similarity in zip(scores, similarities)]
                mode = "hybrid"
            except ProviderError as error:
                mode, warning = "bm25_fallback", str(error)
        for i, doc in enumerate(corpus):
            doc_scope = doc.get("scope", {})
            if doc.get("goal", doc_scope.get("goal")) == scope["goal"]:
                scores[i] += 2
            if scope_matches(doc_scope, scope):
                scores[i] += 2
            if doc.get("evidence_level") == "explicit":
                scores[i] += 3
        ranked = sorted(zip(corpus, scores), key=lambda pair: pair[1], reverse=True)
        retrieved = []
        # Include both successful and negative/unknown episodes in candidate evidence.
        for kind, limit in [("knowledge", 2), ("preference", 5), ("episode", 5)]:
            retrieved.extend([{**doc, "retrieval_score": round(score, 3)} for doc, score in ranked if doc["kind"] == kind][:limit])
        return {"mode": mode, "warning": warning, "items": retrieved, "preferences": preferences}
