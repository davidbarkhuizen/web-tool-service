"""From the bytes of a page to text for a model. Knows nothing of the network."""

import codecs
import json
import re
from urllib.parse import urljoin

from lxml import etree, html

from .errors import ToolError

MOST_CHARACTERS = 1_000_000

HTML = ("text/html", "application/xhtml+xml")

# A page this large with so little text is probably made by scripts.
LARGE, LITTLE = 5_000, 200

_LEFT_OUT = {
    "script", "style", "template", "svg", "math", "head", "iframe", "object",
    "canvas", "audio", "video", "select", "datalist",
}  # fmt: skip
_BLOCKS = {
    "address", "article", "aside", "blockquote", "body", "dd", "details", "dialog", "div",
    "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "header", "legend",
    "main", "nav", "ol", "p", "section", "summary", "table", "ul", "caption",
}  # fmt: skip
# Python has them, but they are not for pages, and fail or are slow.
_NO_ENCODINGS = {"idna", "punycode", "raw-unicode-escape", "undefined", "unicode-escape", "utf-32"}
_HEADINGS = {f"h{n}": "#" * n + " " for n in range(1, 7)}


def cut(text: str, notes: list[str]) -> str:
    """As much of a text as is given, which the notes then say."""
    if len(text) > MOST_CHARACTERS:
        notes.append(f"the text was cut off after {MOST_CHARACTERS} characters")
    return text[:MOST_CHARACTERS]


def to_text(
    body: bytes,
    content_type: str,
    charset: str | None,
    url: str,
    raw: bool = False,
    advice: str = "",
    on_full_pages: bool = False,
) -> tuple[str, list[str]]:
    """The text, or with `raw` the source, and what the model has to know about it. It can be
    longer than what is given. `advice` is for a page with little text, or with
    `on_full_pages` for any."""
    kind = content_type or _guess(body)
    if decoder := decoder_for(body, content_type, charset, raw):
        return decoder.decode(body, True), []
    if kind in HTML:
        source = body.decode(_encoding(body, charset, meta=True), "replace")
        text, notes = _from_html(source, url, advice, on_full_pages)
    else:
        # The type is by a stranger, so it is only named if it looks like one.
        known = re.fullmatch(r"[a-z]+/[a-z0-9.+-]{1,60}", kind)
        what = kind if known else "of an unknown type"
        raise ToolError(422, "no_text", f"this is {what}, and has no text to read")
    return text, notes


def decoder_for(
    start: bytes, content_type: str, charset: str | None, raw: bool
) -> codecs.IncrementalDecoder | None:
    """For a page whose bytes are its text, by how it starts. None for others, such as HTML
    without `raw`, which can only be read as a whole."""
    kind = content_type or _guess(start)
    if not (raw if kind in HTML else _is_text(kind) or (raw and _guess(start))):
        return None
    name = _encoding(start, charset, meta=kind in HTML)
    return codecs.getincrementaldecoder(name)("replace")


def _guess(body: bytes) -> str:
    if b"\0" in body[:8192]:
        return ""
    start = body[:1024].lstrip().lower()
    return "text/html" if start.startswith((b"<!doctype html", b"<html")) else "text/plain"


def is_text(body: bytes) -> bool:
    """Whether a file whose type nobody has said can be read as text."""
    return body.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\0" not in body[:8192]


def _is_text(kind: str) -> bool:
    return (
        kind.startswith("text/")
        or kind.endswith(("+json", "+xml"))
        or kind in ("application/json", "application/xml", "application/javascript")
    )


def _encoding(body: bytes, charset: str | None, meta: bool) -> str:
    """By the start of a page. Always one that can decode anything, if errors are replaced."""
    names = [charset]
    for mark, name in (
        (codecs.BOM_UTF8, "utf-8-sig"),
        (b"\xff\xfe", "utf-16"),
        (b"\xfe\xff", "utf-16"),
    ):  # noqa: E501
        if body.startswith(mark):
            names.insert(0, name)
    if meta and (
        found := re.search(rb"<meta[^>]+charset\s*=\s*[\"']?([\w.:-]+)", body[:4096], re.I)
    ):  # noqa: E501
        names.append(found[1].decode("ascii"))
    if found := re.match(rb"<\?xml[^>]+encoding\s*=\s*[\"']([\w.:-]+)", body[:200]):
        names.append(found[1].decode("ascii"))
    for name in names:
        try:
            known = codecs.lookup(name or "")
        except (LookupError, UnicodeError, ValueError):
            continue
        # On the web, latin-1 has always meant this.
        name = "cp1252" if known.name in ("iso8859-1", "ascii") else known.name
        if name == "utf-16" and not body.startswith((b"\xff\xfe", b"\xfe\xff")):
            name = "utf-16-le"
        if known._is_text_encoding and name not in _NO_ENCODINGS:
            return name
    return "utf-8"


def _from_html(source: str, url: str, advice: str, on_full_pages: bool) -> tuple[str, list[str]]:
    # Zero bytes would end the page for the parser.
    data = source.replace("\0", "\ufffd").encode("utf-8", "replace")
    parser = html.HTMLParser(
        encoding="utf-8", huge_tree=True, remove_comments=True, remove_pis=True
    )
    try:
        root = html.document_fromstring(data, parser=parser) if data.strip() else None
    except (etree.ParserError, etree.XMLSyntaxError):
        root = None
    if root is None:
        return "", ["the page is empty"] + [advice] * bool(advice)
    base = root.find(".//base[@href]")
    if base is not None:
        url = _join(url, base.get("href"))
    title = " ".join((root.findtext(".//title") or "").split())
    text = _Writer(url).write(root)
    notes = []
    little = len(text) < LITTLE
    if little and len(data) > LARGE:
        notes.append("there is little text: the page may be made by scripts, which are not run")
    if advice and (little or on_full_pages):
        notes.append(advice)
    if title and title not in text[:1000]:
        text = f"Title: {title}\n\n{text}"
    if found := _data(root):
        text += "\n\nData in the page (JSON-LD):\n" + "\n".join(found)
    return text.strip() + "\n", notes


def _join(base: str, href: str) -> str:
    try:
        return urljoin(base, href.strip())
    except ValueError:
        return base


def _data(root) -> list[str]:
    found = []
    for script in root.iter("script"):
        if (script.get("type") or "").strip().lower() == "application/ld+json":
            try:
                value = json.loads(script.text or "", strict=False)
                found.append(json.dumps(value, ensure_ascii=False))
            except (ValueError, RecursionError):
                continue
    return list(dict.fromkeys(found))


class _Writer:
    """Writes the text of a tree. It does not call itself, as a page can be nested deeply."""

    def __init__(self, url: str):
        self.url = url
        self.out: list[str] = []
        # Line ends that are due before the next text, and whether a space is.
        self.breaks = 0
        self.space = False
        self.lists: list[int | None] = []
        self.pre = 0
        self.cells: list[int] = []
        # Where the text of each open link begins.
        self.links: list[tuple[int, str] | None] = []
        self.quiet = 0

    def write(self, root) -> str:
        for event, node in etree.iterwalk(root, events=("start", "end")):
            tag = node.tag if isinstance(node.tag, str) else ""
            tag = tag.rpartition("}")[2].lower()
            if event == "start":
                if tag in _LEFT_OUT or _is_hidden(node):
                    self.quiet += 1
                if not self.quiet:
                    self.start(tag, node)
                    self.text(node.text)
            else:
                if tag in _LEFT_OUT or _is_hidden(node):
                    self.quiet -= 1
                elif not self.quiet:
                    self.end(tag)
                if not self.quiet and node is not root:
                    self.text(node.tail)
        return re.sub(r"[ \t]+\n", "\n", "".join(self.out)).strip()

    def start(self, tag: str, node) -> None:
        if tag in _HEADINGS:
            self.block(2)
            self.put(_HEADINGS[tag])
        elif tag == "br":
            self.breaks = max(self.breaks, 1)
        elif tag == "hr":
            self.block(2)
        elif tag == "pre":
            self.block(2)
            self.put("```\n")
            self.pre += 1
        elif tag in ("ul", "ol"):
            self.block(1 if self.lists else 2)
            self.lists.append(0 if tag == "ol" else None)
        elif tag == "li":
            self.block(1)
            mark = "- "
            if self.lists and self.lists[-1] is not None:
                self.lists[-1] += 1
                mark = f"{self.lists[-1]}. "
            self.put("  " * min(max(len(self.lists) - 1, 0), 8) + mark)
        elif tag == "tr":
            self.block(1)
            self.cells.append(0)
        elif tag in ("td", "th"):
            if self.cells and self.cells[-1]:
                self.breaks, self.space = 0, False
                self.out.append(" | ")
            if self.cells:
                self.cells[-1] += 1
        elif tag == "a":
            href = (node.get("href") or "").strip()
            wanted = href and not href.lower().startswith(("#", "javascript:", "data:"))
            self.links.append((len(self.out), _join(self.url, href)) if wanted else None)
        elif tag == "img":
            if alt := " ".join((node.get("alt") or "").split()):
                self.text(f"[image: {alt}]")
        elif tag in _BLOCKS:
            self.part(tag)

    def end(self, tag: str) -> None:
        if tag in _HEADINGS:
            self.block(2)
        elif tag == "pre":
            self.pre -= 1
            self.breaks = 0
            self.out.append("\n```")
            self.block(2)
        elif tag in ("ul", "ol") and self.lists:
            self.lists.pop()
            self.block(1 if self.lists else 2)
        elif tag == "tr" and self.cells:
            self.cells.pop()
            self.block(1)
        elif tag == "a" and self.links:
            self.link(self.links.pop())
        elif tag in _BLOCKS:
            self.part(tag)

    def link(self, link: tuple[int, str] | None) -> None:
        if link is None:
            return
        begin, url = link
        inside = "".join(self.out[begin:])
        words = inside.strip()
        # One with only a picture and no words says nothing.
        if not words or words == url:
            return
        if "\n" in words:
            # A whole card can be a link. Its parts keep their lines.
            self.out.append(f" ({url})")
            return
        before = inside[: len(inside) - len(inside.lstrip())]
        self.out[begin:] = [f"{before}[{words}]({url})"]

    def part(self, tag: str) -> None:
        if self.cells:
            # A row stays on one line.
            self.space = True
        else:
            self.block(2 if tag in ("p", "table", "blockquote") else 1)

    def block(self, breaks: int) -> None:
        self.breaks = max(self.breaks, breaks)
        self.space = False

    def put(self, text: str) -> None:
        if self.breaks and self.out:
            self.out.append("\n" * self.breaks)
        elif self.space and self.out and not self.out[-1].endswith((" ", "\n")):
            self.out.append(" ")
        self.breaks, self.space = 0, False
        self.out.append(text)

    def text(self, text: str | None) -> None:
        if not text:
            return
        if self.pre:
            self.put(text)
            return
        words = " ".join(text.split())
        if not words:
            self.space = True
            return
        if text[0].isspace():
            self.space = True
        self.put(words)
        self.space = text[-1].isspace()


def _is_hidden(node) -> bool:
    return node.get("hidden") is not None or node.get("aria-hidden") == "true"
