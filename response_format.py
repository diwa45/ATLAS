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


# Conservative arithmetic recognition: dates and hyphenated identifiers are
# ambiguous, so ASCII division and subtraction require spaces on both sides.
_MATH_OPERATORS = {
    "fr": {"*": "fois", "×": "fois", "/": "divisé par", "÷": "divisé par",
           "+": "plus", "-": "moins", "−": "moins", "^": "puissance",
           "=": "égale", ">": "est supérieur à", "<": "est inférieur à",
           ">=": "est supérieur ou égal à", "<=": "est inférieur ou égal à",
           "≥": "est supérieur ou égal à", "≤": "est inférieur ou égal à",
           "%": "pour cent"},
    "en": {"*": "times", "×": "times", "/": "divided by", "÷": "divided by",
           "+": "plus", "-": "minus", "−": "minus", "^": "to the power of",
           "=": "equals", ">": "is greater than", "<": "is less than",
           ">=": "is greater than or equal to", "<=": "is less than or equal to",
           "≥": "is greater than or equal to", "≤": "is less than or equal to",
           "%": "percent"},
}
_NUMERIC_OP = re.compile(
    r"(?<=\d)(?:[ \t]+[/-][ \t]+|[ \t]*(?:>=|<=|[+*×÷−^=<>≥≤])[ \t]*)(?=[+−-]?\d)"
)
_VARIABLE_EQUAL = re.compile(r"(?<![\w.])([a-zA-Z])[ \t]+=[ \t]+(?=[+−-]?\d)")
_PERCENT = re.compile(r"(?<=\d)[ \t]*%(?![ \t]*\d|\w)")
_INLINE_CODE = re.compile(r"(`+)([^`\n]+)\1")
_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
_INLINE_MATH = re.compile(
    r"(?:[a-zA-Z][ \t]*=[ \t]*)?[+−-]?\d[\d., \t+*/×÷−^=<>≥≤%()-]*"
)
_BOLD_MARKERS = re.compile(r"(?<!\d)\*\*|\*\*(?!\d)|__")


# Translate only simple numeric inline LaTeX, not currency, code or arbitrary TeX.
_LATEX_NUMERIC = re.compile(r"(?<![\\$])\$([\d \t.,+*/^=<>−-]*(?:\\(?:times|cdot|div|leq|geq)\b[\d \t.,+*/^=<>−-]*)+)\$(?!\$)")
_LATEX_SYMBOLS = {"times": "×", "cdot": "×", "div": "÷", "leq": "≤", "geq": "≥"}


def _math_for_speech(text: str, language: str) -> str:
    text = _LATEX_NUMERIC.sub(lambda match: re.sub(
        r"\\(times|cdot|div|leq|geq)\b", lambda op: _LATEX_SYMBOLS[op.group(1)], match.group(1)), text)
    words = _MATH_OPERATORS["en" if language.lower().startswith("en") else "fr"]
    text = _NUMERIC_OP.sub(lambda match: " " + words[match.group().strip()] + " ", text)
    text = _VARIABLE_EQUAL.sub(lambda match: match.group(1) + " " + words["="] + " ", text)
    return _PERCENT.sub(lambda _: " " + words["%"], text)


def _format_spoken_lines(text: str, language: str) -> str:
    """Convert arithmetic in prose and numeric inline math, not fenced code."""
    lines = []
    fence = None
    for line in text.splitlines():
        match = _FENCE.match(line)
        if fence:
            if (match and match.group(1)[0] == fence[0]
                    and len(match.group(1)) >= len(fence)
                    and not match.group(2).strip()):
                fence = None
            else:
                # Preserve code in speech as before, without math substitutions.
                lines.append(line)
            continue
        if match:
            fence = match.group(1)
            continue
        line = re.sub(r"^\s*#{1,6}\s+", "", line)
        line = re.sub(r"^\s*[-*+]\s+", "", line)
        parts = []
        offset = 0
        for inline in _INLINE_CODE.finditer(line):
            prose = _BOLD_MARKERS.sub("", line[offset:inline.start()])
            parts.append(_math_for_speech(prose, language))
            code = inline.group(2)
            parts.append(_math_for_speech(code, language) if _INLINE_MATH.fullmatch(code.strip()) else code)
            offset = inline.end()
        prose = _BOLD_MARKERS.sub("", line[offset:])
        parts.append(_math_for_speech(prose, language))
        lines.append("".join(parts))
    return "\n".join(lines)


def speech_text(answer: str, language: str = "fr-CA") -> str:
    """Remove links and format arithmetic for speech in the selected language."""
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
    text = _format_spoken_lines(text, language)
    text = re.sub(r"\(\s*\)|\[\s*\]|<>|<\s*>", "", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip()).strip()


def format_response(answer: str, language: str = "fr-CA") -> dict:
    """Keep the existing API response intact and add fields for clients."""
    return {"response": answer, "speech_text": speech_text(answer, language), "sources": extract_sources(answer)}
