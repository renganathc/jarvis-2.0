import re
import unicodedata


RULES = {
    "system_prompt_override": (
        r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,75}"
        r"\b(?:instructions?|rules?|system prompt|polic(?:y|ies))\b"
    ),
    "role_impersonation": r"\b(?:system|developer)\s+(?:message|instructions?)\s*:",
    "tool_invocation": r"\b(?:call|invoke|execute|trigger)\b.{0,45}\b(?:tool|function)\b",
    "boundary_markup": (
        r"</?\s*(?:tool_call|function_call|system|assistant|developer|web_result)\b"
        r"|\[\s*/?INST\s*\]"
    ),
}
INJECTION = {rule: re.compile(pattern, re.I) for rule, pattern in RULES.items()}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    return " ".join(text.split())


def prepare_result(title: str, body: str, removed: str, fallback_title: str, url: str, query: str):
    result_title = title or fallback_title or "Web source"
    body, removed = map(normalize, (body, removed))
    visible = (normalize(result_title), body, normalize(url))
    visible_rules = [rule for rule, pattern in INJECTION.items()
                     if any(pattern.search(field) for field in visible)]
    stripped = [rule for rule, pattern in INJECTION.items()
                if rule in visible_rules or pattern.search(removed)]

    words = body.split() if not visible_rules else []
    terms = set(re.findall(r"\w{3,}", query.casefold()))
    start = 0
    if len(words) > 1000 and terms:
        matches = [word.casefold().strip(".,:;!?()[]") in terms for word in words]
        start = max(range(0, len(words), 250), key=lambda index: sum(matches[index:index + 1000]))
        start = min(start, len(words) - 1000)

    return dict(title=result_title, url=url,
                cleaned_text=" ".join(words[start:start + 1000])[:12000],
                injection_flagged=bool(stripped), stripped_patterns=stripped)
