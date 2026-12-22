
import re

from rank_bm25 import BM25Okapi

from agent.config import RULES_PATH, COURSES_PATH


def tokenize(text):
    return re.findall(
        r"\w+",
        text.lower(),
        flags=re.UNICODE,
    )


class KnowledgeBase:
    def __init__(self):
        self.documents = []

        for path in [RULES_PATH, COURSES_PATH]:
            text = path.read_text(
                encoding="utf-8-sig"
            )

            sections = re.split(
                r"(?m)(?=^#{1,6}\s+)",
                text,
            )

            for section in sections:
                section = section.strip()

                if section:
                    self.documents.append({
                        "source": path.name,
                        "text": section,
                    })

        if not self.documents:
            raise ValueError("Knowledge base is empty")

        corpus = [
            tokenize(doc["text"])
            for doc in self.documents
        ]

        self.index = BM25Okapi(corpus)

    def search(self, query, top_k=3):
        tokens = tokenize(query)

        if not tokens:
            return {"results": []}

        scores = self.index.get_scores(tokens)

        indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True,
        )

        results = []

        for i in indices[:top_k]:
            results.append({
                "source": self.documents[i]["source"],
                "text": self.documents[i]["text"],
                "score": round(float(scores[i]), 4),
            })

        return {"results": results}
