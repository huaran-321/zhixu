import re

_CJK = re.compile(r"[\u4e00-\u9fff]")
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    return _WS.sub(" ", (text or "").lower()).strip()


def bigrams(text: str) -> set[str]:
    """中英文通用的字符二元组，用于无第三方依赖的轻量词法打分。"""
    text = normalize(text)
    grams: set[str] = set()
    for token in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]+", text):
        if len(token) == 1:
            grams.add(token)
        else:
            for i in range(len(token) - 1):
                grams.add(token[i : i + 2])
    return grams


def lexical_score(query: str, chunk: str) -> float:
    """0~1 之间的词法重合度，用来给向量检索结果做一次轻量重排。"""
    q, c = bigrams(query), bigrams(chunk)
    if not q or not c:
        return 0.0
    overlap = len(q & c)
    return overlap / (len(q) ** 0.5 * len(c) ** 0.5 + 1e-6)


def truncate(text: str, limit: int = 800) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


def guess_heading(chunk: str) -> str:
    for line in chunk.splitlines():
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip()[:80]
        if 0 < len(line) <= 40 and _CJK.search(line) and not line.endswith("。"):
            return line
    return ""
