"""Looks for phrases in a text that arrives in parts, however long it is. Only a little of the
text is in memory at any time."""

import unicodedata
from bisect import bisect_right
from codecs import IncrementalDecoder
from collections.abc import Callable
from dataclasses import dataclass, field

from .keys import Hider
from .net import MOST_SEARCHED, End, Page, in_words
from .page import decoder_for
from .pdf import Pages

# The places that are shown for each phrase.
PLACES = 10
MOST_PHRASES = 20
MOST_PHRASE = 200

# All in characters. In a longer line, the other words must be this near to the longest one: a
# file can be a single line, and then any words would be in it.
REACH = 2_000
# A line up to this length is shown whole, and otherwise what is around each word.
SHORT_LINE = 500
AROUND = 150

# So that nobody takes a name for absent that is only written in another way.
OTHERS = "Other spellings and transliterations were not looked for"
FAR = (
    f"Some lines are longer than {REACH} characters. In those, words that are farther apart than "
    "that were not found together, so look for single words"
)
OPEN = "The site did not say whether that was the whole page"


# The text is folded in blocks of this size, to know which place belongs to which.
BLOCK = 2_000

# Letters that Unicode does not take apart into another one and an accent.
_LETTERS = str.maketrans(
    {"ø": "o", "đ": "d", "ð": "d", "ł": "l", "ħ": "h", "ŧ": "t", "ı": "i", "æ": "ae", "œ": "oe"}
    | {"þ": "th"}
)
# Marks that make another letter in Indian scripts and in Japanese, and are no accents.
_NO_ACCENTS = (0, 7, 8, 9)


class _Folded(dict):
    """What becomes of each character. It is worked out when one is first seen."""

    def __missing__(self, code: int) -> str:
        apart = unicodedata.normalize("NFD", chr(code).casefold())
        kept = "".join(c for c in apart if unicodedata.combining(c) in _NO_ACCENTS)
        folded = kept.translate(_LETTERS)
        # A page with every character there is must not fill the memory.
        if len(self) < 20_000:
            self[code] = folded
        return folded


_FOLDED = _Folded()


def fold(text: str) -> str:
    """The same for large and small letters, with accents and without. Each character is folded
    by itself, so it does not matter where a text is split. It can become none or several."""
    return text.lower() if text.isascii() else text.translate(_FOLDED)


def _words(phrase: str) -> list[str]:
    """The longest first, as it is the rarest in most texts."""
    words = {word.strip(".,;:!?\"'()\u201c\u201d\u201e") or word for word in fold(phrase).split()}
    return sorted(words, key=lambda word: (-len(word), word))


@dataclass
class _Phrase:
    text: str
    words: list[str]
    # The number of the line, and what is shown of it.
    places: list[tuple[int, str]] = field(default_factory=list)
    more: bool = False
    # Up to here, the text that is kept was looked at.
    at: int = 0


class Finder:
    def __init__(self, phrases: list[str]):
        phrases = dict.fromkeys(" ".join(phrase.split()) for phrase in phrases)
        self._phrases = [_Phrase(phrase, _words(phrase)) for phrase in phrases if phrase]
        self._margin = REACH + max(len(phrase.words[0]) for phrase in self._phrases)
        self._text = ""
        # All places are places in this one. Only what is shown comes from the text itself.
        self._folded = ""
        # Where each block begins, in the folded text and in the text.
        self._blocks: list[tuple[int, int]] = []
        # Whether what is kept begins where the text does, and the lines before it.
        self._begins = True
        self._lines = 0
        # How long the last line is so far, and whether any was too long to be seen whole.
        self._line = 0
        self._far = False

    @property
    def enough(self) -> bool:
        """Whether more text would change nothing."""
        return all(phrase.more for phrase in self._phrases)

    def feed(self, text: str, last: bool = False) -> None:
        folded, length = [], len(self._folded)
        for begin in range(0, len(text), BLOCK):
            self._blocks.append((length, len(self._text) + begin))
            folded.append(fold(text[begin : begin + BLOCK]))
            length += len(folded[-1])
            self._measure(folded[-1])
        self._text += text
        self._folded += "".join(folded)
        # A word is only looked at once all that could belong to its place is there.
        ready = len(self._folded) - (0 if last else self._margin)
        if ready <= 0:
            return
        for phrase in self._phrases:
            if not phrase.more:
                self._look(phrase, ready, last)
        gone = 0
        if ready > REACH:
            index = bisect_right(self._blocks, (ready - REACH, len(self._text))) - 1
            gone, gone_text = self._blocks[index]
            self._blocks = [(f - gone, t - gone_text) for f, t in self._blocks[index:]]
            self._begins = self._begins and gone_text == 0
            self._lines += self._folded.count("\n", 0, gone)
            self._text, self._folded = self._text[gone_text:], self._folded[gone:]
        for phrase in self._phrases:
            phrase.at = max(phrase.at, ready) - gone

    def _measure(self, folded: str) -> None:
        first, *others = folded.split("\n")
        self._far = self._far or self._line + len(first) > REACH
        self._far = self._far or any(len(line) > REACH for line in others)
        self._line = len(others[-1]) if others else self._line + len(first)

    def _look(self, phrase: _Phrase, ready: int, last: bool) -> None:
        text, first = self._folded, phrase.words[0]
        # Most parts of a long text do not have all words, and this is quick to see.
        if any(text.find(word, max(0, phrase.at - REACH)) < 0 for word in phrase.words):
            return
        while (at := text.find(first, phrase.at, ready + len(first) - 1)) >= 0:
            after = at + len(first)
            begin = text.rfind("\n", max(0, at - REACH), at) + 1
            from_begin = begin > 0 or (self._begins and at <= REACH)
            begin = begin or max(0, at - REACH)
            end = text.find("\n", after, after + REACH)
            to_end = end >= 0 or (last and after + REACH >= len(text))
            end = end if end >= 0 else min(len(text), after + REACH)
            spans = _near(text[begin:end], at - begin, phrase.words)
            phrase.at = end if from_begin and to_end else after
            if spans is None:
                continue
            if len(phrase.places) == PLACES:
                phrase.more = True
                return
            parts = [(0, end - begin)]
            if not (from_begin and end - begin <= SHORT_LINE):
                parts = _around(spans, end - begin)
                # What was shown is not shown again.
                phrase.at = max(phrase.at, begin + parts[-1][1])
            shown = [self._source(begin + start, begin + stop) for start, stop in parts]
            # What is left out is marked.
            before = "" if from_begin and parts[0][0] == 0 else "\u2026 "
            after_it = "" if to_end and parts[-1][1] == end - begin else " \u2026"
            line = before + " \u2026 ".join(shown) + after_it
            number = self._lines + text.count("\n", 0, at) + 1
            phrase.places.append((number, " ".join(line.split())))

    def _source(self, begin: int, end: int) -> str:
        """The text itself between two places in the folded one."""
        return self._text[self._unfold(begin) : self._unfold(end)]

    def _unfold(self, place: int) -> int:
        """Where a place in the folded text is in the text."""
        found, at = self._blocks[max(0, bisect_right(self._blocks, (place, -1)) - 1)]
        while at < len(self._text):
            length = len(fold(self._text[at]))
            # An accent behind a letter belongs to it.
            if found >= place and length:
                break
            found, at = found + length, at + 1
        return at

    def result(self, whole: bool, name: Callable[[int], str] = "line {}".format) -> str:
        """What was found. What was not comes first, as no line by a stranger can stand before
        it. `whole` says whether all of the text was there."""
        parts = []
        if missing := [phrase for phrase in self._phrases if not phrase.places]:
            where = "" if whole else " in the part that was searched"
            names = ", ".join(f'"{phrase.text}"' for phrase in missing)
            far = self._far and any(len(phrase.words) > 1 for phrase in missing)
            # It would not be true of a long line.
            what = "was found with all words of" if far else "has all words of"
            parts.append(f"No line{where} {what}: {names}. {OTHERS}" + f". {FAR}" * far)
        for phrase in self._phrases:
            if not phrase.places:
                continue
            count = len(phrase.places)
            head = f'"{phrase.text}": {count} place' + "s" * (count != 1)
            if phrase.more:
                head = f'"{phrase.text}": the first {count} places. There are more'
            lines = [f"{name(number)}: {line}" for number, line in phrase.places]
            parts.append("\n".join([head, *lines]))
        return "\n\n".join(parts) + "\n"


class PageSearch:
    """Finds phrases in what `fetch_url` gets."""

    def __init__(self, phrases: list[str], raw: bool, hide: Hider):
        self._finder = Finder(phrases)
        # Before the search, as what is shown can begin in the middle of a key.
        self._hide = hide
        self._raw = raw
        self._decoder: IncrementalDecoder | None = None

    def takes(self, start: bytes, content_type: str, charset: str | None) -> bool:
        self._decoder = decoder_for(start, content_type, charset, self._raw)
        return self._decoder is not None

    def feed(self, piece: bytes) -> None:
        self._finder.feed(self._hide(self._decoder.decode(piece), last=False))

    @property
    def enough(self) -> bool:
        return self._finder.enough

    def in_page(self, page: Page) -> tuple[str, list[str]]:
        """What was found in a page that was searched as it arrived."""
        self._finder.feed(self._hide(self._decoder.decode(b"", True)), last=True)
        whole = page.end is End.WHOLE
        note = f"searched all of it: {in_words(page.read)}"
        if page.end is End.OPEN:
            note = f"searched all that arrived: {in_words(page.read)}. {OPEN}"
        elif not whole:
            why = {
                End.BROKEN: ", as the rest did not arrive",
                End.LATE: ", as the time was over",
                End.ENOUGH: ", as there were enough places by then",
            }.get(page.end, ", which is the most that is searched")
            note = f"searched only the first {page.part(why)}"
        return self._finder.result(whole), [note]

    def in_text(self, text: str, page: Page) -> tuple[str, list[str]]:
        """What is found in the text of a page that had to be read as a whole."""
        self._finder.feed(self._hide(text), last=True)
        whole = page.end is End.WHOLE
        note = "searched the text of the whole page, and not its source"
        if page.end is End.OPEN:
            note = f"searched the text of all that arrived. {OPEN}"
        elif not whole:
            broken = page.end is End.BROKEN
            why = ", as the rest did not arrive" if broken else ""
            note = f"searched only the text of the first {page.part(why)}"
            if not broken:
                note += f". With raw, up to {in_words(MOST_SEARCHED)} of its source are searched"
        return self._finder.result(whole), [note]

    def in_pdf(self, pages: Pages) -> tuple[str, list[str]]:
        """What is found in the pages of a PDF that were read."""
        begins, line = [], 1
        for part in pages.parts:
            # Without the line that says where the text comes from.
            text = part.partition("\n")[2] + "\n"
            begins.append(line)
            line += text.count("\n")
            self._finder.feed(self._hide(text))
        self._finder.feed("", last=True)

        def name(line: int) -> str:
            index = bisect_right(begins, line) - 1
            return f"page {pages.first + index}, line {line - begins[index] + 1}"

        all_pages = pages.first == 1 and pages.done == pages.total
        note = f"searched all pages: {pages.total}"
        if not all_pages:
            note = f"searched only pages {pages.first}-{pages.done} of {pages.total}"
        notes = [note + pages.more("fetch_url")]
        if pages.unread:
            notes.append(f"pictures that could not be read, or empty: page {_some(pages.unread)}")
        if pages.by_ocr:
            notes.append(f"read by OCR, which can be wrong: page {_some(pages.by_ocr)}")
        whole = all_pages and not pages.unread and not pages.cut
        return self._finder.result(whole, name), notes + pages.notes


def _some(numbers: list[int]) -> str:
    return ", ".join(map(str, numbers))


def _near(line: str, at: int, words: list[str]) -> list[tuple[int, int]] | None:
    """Where each word is, as near as possible to the first one, which is at `at`."""
    spans = []
    for word in words:
        right = line.find(word, at)
        left = line.rfind(word, 0, at + len(word))
        found = [place for place in (left, right) if place >= 0]
        if not found:
            return None
        place = min(found, key=lambda place: abs(place - at))
        spans.append((place, place + len(word)))
    return sorted(spans)


def _around(spans: list[tuple[int, int]], length: int) -> list[tuple[int, int]]:
    """The parts of a line of this length that are shown: the words with what is near them."""
    parts: list[tuple[int, int]] = []
    for begin, end in spans:
        begin, end = max(0, begin - AROUND), min(length, end + AROUND)
        if parts and begin <= parts[-1][1]:
            begin, end = parts[-1][0], max(parts.pop()[1], end)
        parts.append((begin, end))
    return parts
