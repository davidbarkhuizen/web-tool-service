import random
import unicodedata

import pytest

from web_tool_service.find import (
    AROUND,
    BLOCK,
    FAR,
    OTHERS,
    PLACES,
    REACH,
    SHORT_LINE,
    Finder,
    fold,
)


def find(text, *phrases, size=None, whole=True):
    """The result, if the text arrives in parts of this size."""
    finder = Finder(list(phrases))
    size = size or len(text) or 1
    for begin in range(0, len(text), size):
        finder.feed(text[begin : begin + size])
    finder.feed("", last=True)
    return finder.result(whole)


def without(*phrases, where=""):
    names = ", ".join(f'"{phrase}"' for phrase in phrases)
    return f"No line{where} has all words of: {names}. {OTHERS}\n"


def test_a_line_must_have_all_words():
    text = "Annual report\nreport of the year\r\nThe REPORT, annual.\nannual\nreport\n"
    assert find(text, "annual report") == (
        '"annual report": 2 places\nline 1: Annual report\nline 3: The REPORT, annual.\n'
    )
    # At the very beginning and end, and as a part of a word.
    assert find("xaby", "AB") == '"AB": 1 place\nline 1: xaby\n'
    # A line counts once, also the last one.
    assert find("a a\na a", "a") == '"a": 2 places\nline 1: a a\nline 2: a a\n'
    # A mark at the end of a word is no part of it.
    assert "line 1: a lee, ann" in find("a lee, ann", '"Ann Lee."')
    assert "line 1: c++ & x" in find("c++ & x", "C++ &")


def test_words_far_apart_in_a_long_line_are_not_said_to_be_absent():
    line = "alpha " + "x " * REACH + "omega"
    for size in (None, 100):
        found = find(f"a\n{line}\nb\n", "alpha omega", size=size)
        assert "has all words" not in found and FAR in found
        # Nothing is unclear about a single word, or if all lines are short.
        assert find(line, "beta", size=size) == without("beta")
        assert find("alpha\nomega\n" * REACH, "alpha omega", size=size) == without("alpha omega")


def test_what_was_not_found_comes_first():
    text = "one\nNo line has one\n"
    assert find(text, "two", "one", "three") == (
        without("two", "three") + '\n"one": 2 places\nline 1: one\nline 2: No line has one\n'
    )
    part = " in the part that was searched"
    assert find(text, "two", whole=False) == without("two", where=part)
    assert find("", "two") == without("two")


def apart(text):
    """With each accent as a character of its own, behind its letter."""
    return unicodedata.normalize("NFD", text)


@pytest.mark.parametrize(
    ("line", "phrase"),
    [
        ("MUÑOZ, José", "Jose Munoz"),
        ("MUNOZ, Jose", "José Muñoz"),
        ("MÜLLER", "muller"),
        ("Nguyễn Thị Ánh", "nguyen anh thi"),
        ("Søren Łukasz Đorđe", "soren lukasz dorde"),
        ("Straße, STRASSE", "strasse"),
        ("STRASSE", "Straße"),
        ("Æsir, Œuvre, Þór, Guðrún", "aesir oeuvre thor gudrun"),
        ("İzmir ILICA ılıca", "izmir ilica"),
        ("ΟΔΟΣ Άννα", "οδος αννα"),
        ("東京都の人口", "人口 東京"),
        ("각하", "각하"),
    ],
)
def test_case_and_accents_do_not_matter(line, phrase):
    for text in (line, apart(line)):
        for wanted in (phrase, apart(phrase)):
            # However it is split, the line is shown as it is in the source.
            for size in (1, 2, 3, len(text)):
                found = find("ä\n" + text + "\né", wanted, size=size)
                assert found.endswith(f": 1 place\nline 2: {text}\n")


def test_other_letters_stay_others():
    for line, phrase in [("Mueller", "Müller"), ("か", "が"), ("Юрий", "Yuri"), ("कि", "की")]:
        assert find(line, phrase) == without(phrase)
    for number in [*range(0x3400), *range(0xA000, 0x20000)]:
        letter = chr(number)
        # How a letter is written makes no difference, and no line begins or ends by it.
        assert fold(letter) == fold(apart(letter)), hex(number)
        assert letter == "\n" or "\n" not in fold(letter)


def test_accents_in_a_long_line_do_not_move_what_is_shown():
    line = apart("é" * 9_000 + "ß" * 700 + " José " + "Ñandú " * 9_000)
    for size in (999, BLOCK, len(line)):
        found = find("é\n" + line, "jose", size=size).splitlines()[1]
        assert found.startswith("line 2: … ß") and found.endswith(" …")
        assert apart("ß José Ñandú") in found
        assert len(fold(found)) < 2 * AROUND + 30


@pytest.mark.parametrize("before", range(6))
def test_an_accent_in_the_next_part_belongs_to_its_letter(before):
    finder = Finder(["jose munoz"])
    text = "x\n" + apart("MUÑOZ, José") + "\n" + "y" * 9_000
    split = 2 + 2 + before
    finder.feed(text[:split])
    finder.feed(text[split:])
    finder.feed("", last=True)
    assert f"line 2: {apart('MUÑOZ, José')}\n" in finder.result(True)


def test_only_some_places_are_shown():
    exactly = "word\n" * PLACES
    assert f'"word": {PLACES} places\n' in find(exactly, "word")
    found = find(exactly * 2, "word", "other")
    assert f'"word": the first {PLACES} places. There are more\n' in found
    assert found.count("\nline ") == PLACES
    finder = Finder(["word"])
    finder.feed(exactly * 1000)
    assert finder.enough
    finder = Finder(["word", "other"])
    finder.feed(exactly * 1000)
    assert not finder.enough


def test_a_long_line_is_shown_in_part():
    line = "a" * 9_000 + " <name>Ann</name> " + "b" * 1_000 + " <name>Lee</name> " + "c" * 9_000
    found = find("first\n" + line, "ann lee").splitlines()[1]
    assert found.startswith("line 2: … aaa") and found.endswith("ccc …")
    assert "<name>Ann</name>" in found and "b … b" in found and "<name>Lee</name>" in found
    assert len(found) < 4 * AROUND + 100
    # The words of a line that is not that long belong together, wherever they are.
    line = "ann" + "x" * (REACH - 10) + "lee"
    assert find(line, "ann lee").startswith('"ann lee": 1 place')
    # In a longer one, they must be near.
    assert find("ann" + "x" * (REACH + 1) + "lee", "ann lee").startswith("No line was found with")
    assert find("y" * SHORT_LINE + "\nann", "ann").endswith("line 2: ann\n")


def test_places_in_one_line_are_told_apart():
    line = ("<a>word</a>" + "x" * 1_000) * 3
    found = find(line, "word").splitlines()
    assert found[0] == '"word": 3 places'
    assert all(place.count("word") == 1 for place in found[1:])
    # Those that are next to each other are shown once.
    assert find("z" * 1_000 + " word word", "word").startswith('"word": 1 place\n')


@pytest.mark.parametrize("size", [1, 7, 1_000, REACH, 5_000])
def test_the_parts_of_a_text_make_no_difference(size):
    chance = random.Random(size)
    words = [
        "ann",
        "lee",
        "é",
        "e\u0301",
        "ß",
        "x" * 300,
        "\n",
        "\n",
        "\r\n",
        "東京",
        "y" * 2_500,
        ".",
    ]
    text = " ".join(chance.choices(words, k=30 if size == 1 else 400))
    phrases = ["ann lee", "lee é 東京", "é", "nothing", "xxx ann"]
    assert find(text, *phrases, size=size) == find(text, *phrases)


def test_little_is_kept():
    finder = Finder(["word", "lee ann"])
    for _ in range(200):
        finder.feed("ann" * 10_000)
        assert len(finder._text) == len(finder._folded) < 3 * REACH + BLOCK
