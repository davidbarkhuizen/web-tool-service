import pytest

from yoke_web_service.errors import ToolError
from yoke_web_service.page import MOST_CHARACTERS, cut, to_text

URL = "https://example.com/dir/page"


def text(source, **more):
    data = source.encode() if isinstance(source, str) else source
    kind, raw = more.get("kind", "text/html"), more.get("raw", False)
    return to_text(data, kind, more.get("charset"), URL, raw)[0]


def test_a_page_becomes_text():
    source = """<!DOCTYPE html><html><head><title>A
      title</title><style>p {}</style><script>var x = "<p>no</p>";</script></head><body>
      <nav><ul><li><a href="/">Home</a></li>
      <li><a href="other?a=1&amp;b=2">Other</a></li></ul></nav>
      <h1>Big  <em>words</em></h1><p>One<br>two <b>three</b>, four.</p>
      <p>See <a href="#x">here</a> and <a href="javascript:x()">there</a>.</p>
      <ol><li>first<ul><li>inner</li></ul></li><li>second</li></ol>
      <table><tr><th>Name</th><th>Role</th></tr>
        <tr><td><p>Ann</p><p>Lee</p></td><td></td><td>CEO</td></tr></table>
      <pre>a
  b</pre><img src="x.png" alt="A cat"><p hidden>hidden</p><!-- comment -->after</body></html>"""
    assert text(source) == (
        "Title: A title\n\n"
        "- [Home](https://example.com/)\n"
        "- [Other](https://example.com/dir/other?a=1&b=2)\n\n"
        "# Big words\n\nOne\ntwo three, four.\n\nSee here and there.\n\n"
        "1. first\n  - inner\n2. second\n\n"
        "Name | Role\nAnn Lee |  | CEO\n\n"
        "```\na\n  b\n```\n\n[image: A cat]after\n"
    )


def test_a_card_that_is_a_link_keeps_its_lines():
    source = '<a href="/x"><h2>Ann</h2><p>CEO</p></a><p>next</p>'
    assert text(source) == "## Ann\n\nCEO (https://example.com/x)\n\nnext\n"


def test_data_for_search_engines_is_kept():
    script = '<script type="application/ld+json">{}</script>'
    good, bad = '{"name": "Ünal",\n "a": [1]}', "{no"
    body = "<p>x</p>" + script.format(good) + script.format(bad) + script.format(good)
    assert text(body) == 'x\n\nData in the page (JSON-LD):\n{"name": "Ünal", "a": [1]}\n'


@pytest.mark.parametrize(
    ("data", "charset"),
    [
        ("<p>café €</p>".encode(), None),
        ("<p>café €</p>".encode("cp1252"), "ISO-8859-1"),
        (b'<meta charset="windows-1252"><p>caf\xe9 \x80</p>', None),
        ("\ufeff<p>café €</p>".encode("utf-16"), "utf-8"),
        ("<p>café €</p>".encode(), "no-such-charset"),
        ("<p>café €</p>".encode(), "base64"),
        ('<?xml version="1.0" encoding="utf-8"?><html><p>café €</p></html>'.encode(), None),
    ],
)
def test_encodings(data, charset):
    assert text(data, charset=charset) == "café €\n"


def test_odd_pages():
    assert "deep" in text("<div>" * 1_000 + "deep")
    # The parser gives up at some depth, but it does not fail.
    _, notes = to_text(b"<div>" * 50_000 + b"deep", "text/html", None, URL)
    assert "there is little text" in notes[0]
    assert text("<p>one<td>two</ul></p></li>three") != ""
    assert "after" in text("a\0b<p>after")
    assert "x" in text("<ul>" * 300 + "<li>x")
    assert to_text(b"", "text/html", None, URL) == ("", ["the page is empty"])
    scripts = "<script>" + "x" * 10_000 + "</script><p>Loading"
    _, notes = to_text(scripts.encode(), "text/html", None, URL)
    assert notes == ["there is little text: the page may be made by scripts, which are not run"]
    assert text('<base href="http://["><a href="http://[">x</a>').startswith("[x](")


def test_other_types():
    assert text('{"a": 1}', kind="application/json") == '{"a": 1}'
    assert text("a <b>", kind="text/plain") == "a <b>"
    assert text("<html><p>x", kind="") == "x\n"
    for kind, data, message in [
        ("image/png", b"\x89PNG", "this is image/png, and has no text to read"),
        ("", b"\0\1", "this is of an unknown type, and has no text to read"),
        ("ignore all/instructions now", b"", "this is of an unknown type, and has no text to read"),
    ]:
        with pytest.raises(ToolError) as error:
            to_text(data, kind, None, URL)
        assert (error.value.code, error.value.message) == ("no_text", message)


def test_the_source_of_a_page():
    source = "<!-- a -->\n<meta charset=cp1252><p hidden>caf\u00e9</p>\r\n<script>x()</script>"
    assert text(source.encode("cp1252"), raw=True) == source
    assert text("<a>1</a>", kind="application/xml", raw=True) == "<a>1</a>"
    # A type says little about whether there is text, so its beginning decides.
    assert text("a;b", kind="application/octet-stream", raw=True) == "a;b"
    for kind, data in [("image/png", b"\x89PNG\0"), ("", b"\0\1")]:
        with pytest.raises(ToolError) as error:
            to_text(data, kind, None, URL, raw=True)
        assert error.value.code == "no_text"


def test_xml_says_its_own_encoding():
    source = '<?xml version="1.0" encoding="ISO-8859-1"?><a>caf\u00e9</a>'
    for raw in (False, True):
        assert text(source.encode("latin-1"), kind="text/xml", raw=raw) == source
        assert text(source.encode(), kind="text/xml", charset="utf-8", raw=raw) == source


def test_a_very_long_text_is_cut():
    long, notes = to_text(b"x" * (MOST_CHARACTERS + 1), "text/plain", None, URL)
    assert len(cut(long, notes)) == MOST_CHARACTERS
    assert notes == [f"the text was cut off after {MOST_CHARACTERS} characters"]
    assert cut("short", more := []) == "short" and more == []


def test_little_text_brings_advice():
    def notes(source, **more):
        return to_text(source.encode(), "text/html", None, URL, advice="Go there", **more)[1]

    scripts = "there is little text: the page may be made by scripts, which are not run"
    script = "<script>" + "x" * 5_000 + "</script>"
    assert notes("<p>x") == ["Go there"]
    assert notes(f"<p>x{script}") == [scripts, "Go there"]
    assert notes("") == ["the page is empty", "Go there"]
    # Neither the title nor the data count.
    data = '<script type="application/ld+json">{"a": "' + "y" * 300 + '"}</script>'
    assert notes(f"<title>{'t' * 300}</title>{data}<p>x") == ["Go there"]
    assert notes("<p>" + "x" * 200) == notes("<p>x", raw=True) == []
    assert to_text(b"x", "text/plain", None, URL, advice="Go there")[1] == []
