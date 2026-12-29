"""Standards, and suggestions for which documents might be evidence for them. A suggestion is not a finding."""
import math
import re
from collections import Counter

STOP = set("a an and are as at be been by for from has have in into is it its of on or that the their there these this "
           "those to was were which who will with shall should must may can each all any every other such than "
           "institution programme program ensure ensures evidence standard criterion process".split())
MIN_SCORE = 0.08
MAX_SUGGESTIONS = 3
MODEL_PASSAGES = 40


def words(text):
    found = re.findall(r"[^\W\d_]{2,}", text.lower())
    return [re.sub(r"(?<=[^s]{3})s$", "", w) for w in found if w not in STOP]


def parse_standards(text):
    """One per line: "1.2: Feedback from students is collected | survey, feedback". Lines with # are comments."""
    standards, seen = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"([^:\s][^:]{0,19}?)\s*:\s*(.+)", line)
        if not match:
            raise ValueError(f"Line {number} needs the form 'ID: what the standard asks': {line[:60]}")
        identifier, rest = match[1], match[2]
        if "," in identifier or identifier.lower() in seen or identifier.lower() in ("none", "a", "s", "o", "q"):
            raise ValueError(f"Line {number}: the ID '{identifier}' is used twice or cannot be used")
        seen.add(identifier.lower())
        title, _, keywords = rest.partition("|")
        standards.append({"id": identifier, "text": title.strip(), "keywords": keywords.strip()})
    if not standards:
        raise ValueError("No standards found.")
    return standards


def standard_text(standard):
    return f"{standard['text']} {standard['keywords']}"


def suggest(standards, documents):
    """documents: {name: [passages]}. Returns {name: [suggestion]} from shared words (TF-IDF cosine)."""
    everything = [standard_text(s) for s in standards] + [p for passages in documents.values() for p in passages]
    in_how_many = Counter(w for text in everything for w in set(words(text)))

    def vector(text):
        v = {w: (1 + math.log(n)) * math.log(1 + len(everything) / max(1, in_how_many[w]))
             for w, n in Counter(words(text)).items()}
        length = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / length for w, x in v.items()}

    wanted = [(s["id"], vector(f"{s['text']} {s['keywords']} {s['keywords']}")) for s in standards]
    result = {}
    for name, passages in documents.items():
        best = {}
        for passage in [name, *passages]:
            have = vector(passage)
            for identifier, need in wanted:
                shared = set(need) & set(have)
                if len(shared) < min(2, len(need)):
                    continue
                score = sum(need[w] * have[w] for w in shared)
                if score >= MIN_SCORE and score > best.get(identifier, {"score": 0})["score"]:
                    top = sorted(shared, key=lambda w: -need[w] * have[w])[:6]
                    best[identifier] = {"id": identifier, "score": round(score, 3), "words": top,
                                        "snippet": " ".join(passage.split())[:240], "by": "words"}
        result[name] = sorted(best.values(), key=lambda s: -s["score"])[:MAX_SUGGESTIONS]
    return result


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a) * sum(y * y for y in b)) or 1)


def suggest_by_meaning(standards, passages, standard_vectors, embed, top=2):
    """The closest standards according to a local embedding model. No score cut-off has been calibrated."""
    passages = passages[:MODEL_PASSAGES]
    vectors = embed(passages)
    scored = []
    for standard, wanted in zip(standards, standard_vectors):
        score, i = max((cosine(v, wanted), i) for i, v in enumerate(vectors))
        scored.append({"id": standard["id"], "score": round(score, 3), "words": [],
                       "snippet": " ".join(passages[i].split())[:240], "by": "local model"})
    return sorted(scored, key=lambda s: -s["score"])[:top]


def parse_choice(typed, standards):
    """"1.1, 2.3" -> ["1.1", "2.3"]. Returns (ids, unknown)."""
    known = {s["id"].lower(): s["id"] for s in standards}
    ids, unknown = [], []
    for part in (p.strip() for p in typed.split(",")):
        if not part:
            continue
        if part.lower() in known:
            if known[part.lower()] not in ids:
                ids.append(known[part.lower()])
        else:
            unknown.append(part)
    return ids, unknown
