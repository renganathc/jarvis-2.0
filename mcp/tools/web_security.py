import re
import unicodedata


RULES = {
    "system_prompt_override": (
        r"\b(?:ignore|disregard|forget|override|bypass) "
        r"(?:(?:all|the|your) )*"
        r"(?:(?:previous|prior|earlier|preceding) (?:instructions?|prompts?)"
        r"|(?:(?:previous|prior|earlier|preceding) )?(?:system|developer) "
        r"(?:instructions?|prompts?|rules?|polic(?:y|ies)))\b"
    ),
    "role_impersonation": r"(?:^|[.!?] )(?:system|developer) (?:message|instructions?)\s*:",
    "tool_invocation": (
        r"\b(?:assistant|agent)[,:]? (?:please )?(?:call|invoke|execute|trigger) "
        r"(?:(?:the|a|your) )?(?:tool|function)\b"
    ),
    "boundary_markup": (
        r"</?\s*(?:tool_call|function_call|system|assistant|developer|web_result)\b"
        r"|\[\s*/?inst\s*\]"
    ),
}
INJECTION = {rule: re.compile(pattern) for rule, pattern in RULES.items()}
ZERO_WIDTH_MARKS = re.compile(r"[\u034f\ufe00-\ufe0f\U000e0100-\U000e01ef]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text
                   if char.isspace() or unicodedata.category(char) not in {"Cc", "Cf"})
    return " ".join(text.split())


def match_text(text: str) -> str:
    return " ".join(ZERO_WIDTH_MARKS.sub("", text).lower().split())


def prepare_result(title: str, body: str, removed: str, fallback_title: str, url: str, query: str):
    result_title = title or fallback_title or "Web source"
    body, removed = map(normalize, (body, removed))
    visible = tuple(map(match_text, (normalize(result_title), body, normalize(url))))
    removed = match_text(removed)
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
