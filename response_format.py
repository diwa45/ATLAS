"""Derive spoken text and visible links without changing the model answer."""

import re
from urllib.parse import urlsplit

# Match common HTTP(S) links without consuming Markdown delimiters.
_URL_BODY = r"(?:[^\s<>\[\]{}()\"'`*]+|\([^\s<>\[\]{}()\"'`*]*\))+"
_URL = re.compile(r"https?://" + _URL_BODY, re.IGNORECASE)
_MARKDOWN_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://" + _URL_BODY + r")\)", re.IGNORECASE)
_SOURCE_LABEL = r"(?:sources?|références?|references?|citations?|bibliographie|bibliography)"
_SOURCE_LINE = re.compile(
    rf"^\s*(?:#{{1,6}}\s*)?(?:[-*]\s+)?(?:\*\*|__)?{_SOURCE_LABEL}(?:\*\*|__)?\s*(?::\s*(?:\*\*|__)?|$)",
    re.IGNORECASE,
)
_HEADING = re.compile(r"^\s*#{1,6}\s+\S")
_INLINE_SOURCE = re.compile(rf"\(\s*{_SOURCE_LABEL}\s*:[^\n)]*\)", re.IGNORECASE)
_SOURCE_TAIL = re.compile(rf"(?<=[.!?;])\s+(?:\*\*)?{_SOURCE_LABEL}(?:\*\*)?\s*:[^\n]*", re.IGNORECASE)
_BARE_DOMAIN = re.compile(r"(?<![\w@])(?:www\.[\w.-]+|(?:[a-z0-9-]+\.)+(?:com|org|net|edu|gov|io|ca|fr|dev|ai))\b(?:/[^\s<>\[\]{}()\"'`*]*)?", re.IGNORECASE)


def _safe_url(value: str) -> str | None:
    url = value.rstrip(".,;:!?")
    try:
        parsed = urlsplit(url)
        if (parsed.scheme.lower() in {"http", "https"} and parsed.hostname
                and not parsed.username and not parsed.password
                and not any(c in url for c in "\\\r\n\t")):
            return url
    except ValueError:
        pass
    return None


def extract_sources(answer: str) -> list[dict[str, str]]:
    """Return deduplicated HTTP(S) links mentioned by the model, not verified citations."""
    titles = {}
    for label, url in _MARKDOWN_LINK.findall(answer):
        safe = _safe_url(url)
        if safe:
            titles[safe] = label.strip()[:200]
    sources = []
    seen = set()
    for match in _URL.finditer(answer):
        url = _safe_url(match.group())
        if url and url not in seen:
            sources.append({"url": url, "title": titles.get(url) or urlsplit(url).hostname or url})
            seen.add(url)
    return sources


def speech_text(answer: str) -> str:
    """Omit source sections, links and citation markers from speech only."""
    lines = []
    in_sources = False
    for line in answer.splitlines():
        if _SOURCE_LINE.match(line):
            in_sources = True
            continue
        if in_sources and _HEADING.match(line):
            in_sources = False
        if not in_sources:
            lines.append(line)
    text = "\n".join(lines)
    # Convert inline Markdown links into readable labels before removing URLs.
    text = _MARKDOWN_LINK.sub(r"\1", text)
    text = _INLINE_SOURCE.sub("", text)
    text = _SOURCE_TAIL.sub("", text)
    text = _URL.sub("", text)
    text = _BARE_DOMAIN.sub("", text)
    if extract_sources(answer) or in_sources:
        text = re.sub(r"\[\d+(?:\s*[,–-]\s*\d+)*\]", "", text)
    text = re.sub(r"(?m)^\s*```[^\n]*$", "", text)
    text = re.sub(r"(?m)^\s*#{1,6}\s+", "", text)
    text = re.sub(r"(?m)^\s*[-*+]\s+", "", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = re.sub(r"\(\s*\)|\[\s*\]|<>|<\s*>", "", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip()).strip()


def format_response(answer: str) -> dict:
    """Keep the existing API response intact and add fields for clients."""
    return {"response": answer, "speech_text": speech_text(answer), "sources": extract_sources(answer)}
