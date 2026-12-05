import json
import re
import sys
from io import BytesIO

from bs4 import BeautifulSoup, Comment
from pypdf import PdfReader
from soupsieve import SelectorSyntaxError


HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*(?:0+(?:\.0*)?|\.0+))\s*(?:!\s*important)?\s*(?:;|$)",
    re.I,
)
BOILERPLATE = (
    "script, style, template, noscript, meta, nav, menu, aside, footer, iframe, svg, "
    "form, [hidden], [aria-hidden='true'], [role='navigation'], .ad, .ads, "
    ".advertisement, .advertisements, .ad-banner, .sidebar, .cookie-banner"
)


def html_content(data: bytes):
    soup = BeautifulSoup(data, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    removed = [str(node) for node in soup.find_all(string=lambda node: isinstance(node, Comment))]
    for node in soup.find_all(string=lambda node: isinstance(node, Comment)):
        node.extract()
    hidden = list(soup.select(BOILERPLATE))
    hidden.extend(node for node in soup.select("[style]") if HIDDEN_STYLE.search(node["style"]))
    for style in soup.find_all("style"):
        css = re.sub(r"/\*.*?\*/", "", style.get_text(), flags=re.S)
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
        if node.name == "meta":
            removed.append(str(node.get("content", "")))
        node.decompose()
    main = soup.select_one("main, [role='main'], article") or soup.body or soup
    return title, main.get_text(" ", strip=True), " ".join(removed)


def pdf_content(data: bytes):
    if not data.startswith(b"%PDF-"):
        raise ValueError("invalid PDF")
    reader = PdfReader(BytesIO(data))
    metadata = reader.metadata
    title = str(metadata.title or "") if metadata else ""
    text = "\n".join(page.extract_text() or "" for page in reader.pages[:20])
    return title, text, ""


if __name__ == "__main__":
    kind = sys.argv[1]
    data = sys.stdin.buffer.read()
    parse = pdf_content if kind == "application/pdf" or data.startswith(b"%PDF-") else html_content
    if kind == "application/octet-stream" and parse is html_content:
        raise ValueError("unsupported binary content")
    sys.stdout.buffer.write(json.dumps(parse(data)).encode("ascii"))
