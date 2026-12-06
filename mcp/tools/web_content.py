import json
import re
import sys
from io import BytesIO

MAX_OUTPUT_CHARS = 512 * 1024
# ASCII JSON can expand an astral character into two six-byte escapes.
MAX_OUTPUT_BYTES = MAX_OUTPUT_CHARS * 12 + 16
HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*(?:0+(?:\.0*)?|\.0+))\s*(?:!\s*important)?\s*(?:;|$)",
    re.I,
)
CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
BOILERPLATE = (
    "script, style, template, noscript, meta, nav, menu, aside, footer, iframe, svg, "
    "form, [hidden], [aria-hidden='true'], [role='navigation'], .ad, .ads, "
    ".advertisement, .advertisements, .ad-banner, .sidebar, .cookie-banner"
)


def html_content(data: bytes, charset: str | None = None):
    from bs4 import BeautifulSoup, Comment
    from soupsieve import SelectorSyntaxError

    try:
        markup = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        soup = BeautifulSoup(data, "html.parser", from_encoding=charset)
    else:
        soup = BeautifulSoup(markup, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    removed = [str(node["content"]) for node in soup.select("meta[content]")]
    for node in soup.find_all(string=lambda node: isinstance(node, Comment)):
        removed.append(str(node))
        node.extract()
    hidden = list(soup.select(BOILERPLATE))
    hidden.extend(node for node in soup.select("[style]")
                  if HIDDEN_STYLE.search(CSS_COMMENT.sub(" ", node["style"])))
    for style in soup.find_all("style"):
        css = CSS_COMMENT.sub(" ", style.get_text())
        for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if len(selector) > 300 or "@" in selector or not HIDDEN_STYLE.search(declarations):
                continue
            try:
                hidden.extend(soup.select(selector.strip()))
            except (SelectorSyntaxError, NotImplementedError):
                continue
    for node in hidden:
        if node.parent is None:
            continue
        removed.append(node.get_text(" ", strip=True))
        node.decompose()
    main = soup.select_one("main, [role='main'], article") or soup.body or soup
    return title, main.get_text(" ", strip=True), " ".join(removed)


def pdf_content(data: bytes):
    from pypdf import PdfReader

    if not data.startswith(b"%PDF-"):
        raise ValueError("invalid PDF")
    reader = PdfReader(BytesIO(data))
    metadata = reader.metadata
    title = str(metadata.title or "") if metadata else ""
    text = "\n".join(page.extract_text() or "" for page in reader.pages[:20])
    return title, text, ""


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource

        # Bound parser allocations in the Linux container independently of the download size.
        memory_limit = 256 * 1024 * 1024
        soft_limit, hard_limit = resource.getrlimit(resource.RLIMIT_AS)
        if soft_limit != resource.RLIM_INFINITY:
            memory_limit = min(memory_limit, soft_limit)
        resource.setrlimit(resource.RLIMIT_AS, (memory_limit, hard_limit))
    kind = sys.argv[1]
    data = sys.stdin.buffer.read()
    is_pdf = kind == "application/pdf" or data.startswith(b"%PDF-")
    if kind == "application/octet-stream" and not is_pdf:
        raise ValueError("unsupported binary content")
    charset = sys.argv[2] if len(sys.argv) > 2 else ""
    result = pdf_content(data) if is_pdf else html_content(data, charset or None)
    # Reject oversize output before serialization so screening sees every returned field in full.
    if sum(map(len, result)) > MAX_OUTPUT_CHARS:
        raise ValueError("extraction output too large")
    sys.stdout.buffer.write(json.dumps(result).encode("ascii"))
