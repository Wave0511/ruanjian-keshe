"""Lexical features reused from D:/relinkagent, for hybrid reranking."""
import math
import re
from collections import Counter

def _tokens(text: str) -> set[str]:
    lowered = (text or "").lower()
    words = re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]{1,4}", lowered)
    return {word for word in words if word.strip()}


def _vector_features(text: str) -> Counter[str]:
    """Build a deterministic local vector from words and Chinese character n-grams."""

    lowered = re.sub(r"\s+", "", (text or "").lower())
    features: Counter[str] = Counter({f"tok:{token}": 2.0 for token in _tokens(text)})
    chinese = "".join(re.findall(r"[\u4e00-\u9fff]", lowered))
    for width in (2, 3):
        for idx in range(max(len(chinese) - width + 1, 0)):
            features[f"zh{width}:{chinese[idx:idx + width]}"] += 1.0
    return features


def _cosine(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(key, 0.0) for key, value in left.items())
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)

