"""The text of PDF files, page by page. All of the work is done by programs in the sandbox."""

import asyncio
import math
import re
from dataclasses import dataclass, field

from .errors import ToolError
from .page import MOST_CHARACTERS
from .sandbox import Failed, Sandbox, TooMuch, missing

MOST_BYTES = 50_000_000
SECONDS = 200

PROGRAM_SECONDS = 10
OCR_SECONDS = 30
OCR_PAGES = 5

# Fewer characters than this are no text, but a stamp or a page number on a picture.
LITTLE = 20

DPI, LEAST_DPI = 300, 60
PIXELS = 40_000_000

LANGUAGES = "eng"


@dataclass
class Pages:
    """The pages from `first` to `done`, of those up to `last` that were wanted."""

    total: int
    first: int
    last: int
    done: int
    # Each begins with a line that says where its text comes from.
    parts: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    by_ocr: list[int] = field(default_factory=list)
    unread: list[int] = field(default_factory=list)
    cut: bool = False

    def more(self, tool: str) -> str:
        """How to get the others, if there are some."""
        if self.done >= self.last:
            return ""
        return f". Call {tool} again with first_page {self.done + 1} for more"


class Reader:
    def __init__(self, sandbox: Sandbox | None = None, languages: str = LANGUAGES):
        self._sandbox = sandbox or Sandbox()
        self._languages = languages
        self._few = asyncio.Semaphore(2)

    @staticmethod
    def problems() -> list[str]:
        problems = []
        if missing("bwrap", "prlimit"):
            problems.append("PDF files cannot be read: Bubblewrap (bwrap) is not installed")
        if missing("pdfinfo", "pdftotext", "pdftoppm"):
            problems.append("PDF files cannot be read: Poppler (poppler-utils) is not installed")
        if missing("tesseract"):
            problems.append("scanned PDF files cannot be read: tesseract-ocr is not installed")
        return problems

    async def read(
        self,
        tool: str,
        name: str,
        body: bytes,
        first_page: int = 1,
        page_count: int | None = None,
        ocr: bool = False,
    ) -> tuple[str, list[str]]:
        """The text of some pages, and what the model has to know about it. `tool` is what it
        calls for the others."""
        pages = await self.pages(name, body, first_page, page_count, ocr)
        if more := pages.more(tool):
            pages.notes.insert(0, f"pages {pages.first}-{pages.done} of {pages.total}{more}")
        return "\n".join(pages.parts), pages.notes

    async def pages(
        self,
        name: str,
        body: bytes,
        first_page: int = 1,
        page_count: int | None = None,
        ocr: bool = False,
    ) -> Pages:
        if b"%PDF-" not in body[:1024]:
            raise ToolError(422, "bad_pdf", f"{name} is not a PDF")
        if missing("pdfinfo", "pdftotext", "pdftoppm"):
            message = "PDF files cannot be read now. Go on without them"
            raise ToolError(424, "missing", message, "Poppler (poppler-utils) is not installed")
        try:
            async with asyncio.timeout(SECONDS), self._few:
                return await self._read(name, body, first_page, page_count, ocr)
        except TimeoutError:
            message = f"{name} takes too long to read. Try fewer pages"
            raise ToolError(504, "timeout", message) from None

    async def _run(self, *command: str, given: bytes, most: int, seconds=PROGRAM_SECONDS) -> bytes:
        return await self._sandbox.run(*command, given=given, most=most, seconds=seconds)

    async def _read(self, name, body, first, count, ocr) -> Pages:
        damaged = ToolError(422, "bad_pdf", f"{name} is damaged")
        try:
            about = await self._run("pdfinfo", "-", given=body, most=100_000)
        except Failed as failed:
            if "password" in str(failed):
                raise ToolError(422, "bad_pdf", f"{name} needs a password") from None
            raise damaged from None
        counted = re.search(rb"^Pages: +([0-9]+)", about, re.MULTILINE)
        total = int(counted[1]) if counted else 0
        if not total:
            raise damaged
        if first > total:
            has = f"{total} page" + "s" * (total != 1)
            raise ToolError(422, "bad_pdf", f"{name} has only {has}")
        last = total if count is None else min(total, first + count - 1)
        texts = await self._texts(body, first, last)
        if not texts:
            raise damaged
        pages, length = Pages(total, first, last, first - 1), 0
        for number, text in enumerate(texts, first):
            little = len("".join(text.split())) < LITTLE
            origin = "text of the file"
            if ocr or little:
                if len(pages.by_ocr) + len(pages.unread) == OCR_PAGES:
                    break
                read, why = await self._by_ocr(body, number)
                (pages.by_ocr if read is not None else pages.unread).append(number)
                if read is None:
                    origin = f"a picture, or empty. It cannot be read: {why}" if little else origin
                else:
                    origin = "read by OCR from a picture. Names and numbers may be wrong"
                    text = read
            part = f"[page {number} of {total}: {origin}]\n{text.strip(chr(10))}\n"
            if length + len(part) > MOST_CHARACTERS:
                if pages.parts:
                    break
                part = part[:MOST_CHARACTERS]
                pages.cut = True
                pages.notes.append(f"page {number} was cut off after {MOST_CHARACTERS} characters")
            pages.parts.append(part)
            length += len(part)
            pages.done = number
        return pages

    async def _texts(self, body: bytes, first: int, last: int) -> list[str]:
        """The text of each page, or of the first ones if that is too much."""
        while True:
            command = ("pdftotext", "-layout", "-enc", "UTF-8", "-f", str(first), "-l", str(last))
            try:
                text = await self._run(*command, "-", "-", given=body, most=4 * MOST_CHARACTERS)
            except Failed:
                return []
            except (TooMuch, TimeoutError):
                # Fewer pages may do.
                if last == first:
                    return [""]
                last = first + (last - first) // 4
                continue
            pages = text.decode(errors="replace").split("\f")[:-1]
            # Pages that Poppler cannot read are left out at the end.
            return pages + [""] * (last - first + 1 - len(pages))

    async def _by_ocr(self, body: bytes, page: int) -> tuple[str | None, str]:
        """The text, or why there is none."""
        if missing("tesseract"):
            return None, "OCR is not installed"
        only = ("-f", str(page), "-l", str(page))
        try:
            about = await self._run("pdfinfo", *only, "-", given=body, most=100_000)
            size = re.search(
                rb"^Page +[0-9]+ size: +([0-9.]+) x ([0-9.]+) pts", about, re.MULTILINE
            )
            if not size:
                return None, "its size is not known"
            area = float(size[1]) * float(size[2]) / 72 / 72
            dpi = min(DPI, int(math.sqrt(PIXELS / area))) if area else 0
            if dpi < LEAST_DPI:
                return None, "it is too large"
            picture = await self._run(
                "pdftoppm", "-r", str(dpi), "-gray", *only, "-", given=body, most=PIXELS + 1_000_000
            )
            text = await self._run(
                "tesseract", "stdin", "stdout", "-l", self._languages, "--dpi", str(dpi),
                given=picture, most=4 * MOST_CHARACTERS, seconds=OCR_SECONDS,
            )  # fmt: skip
        except Failed as failed:
            if "language" in str(failed):
                return None, f"the language {self._languages} for OCR is not installed"
            return None, "a program failed"
        except TooMuch:
            return None, "it is too large"
        except TimeoutError:
            return None, "it takes too long"
        return text.decode(errors="replace").replace("\f", ""), ""
